"""Admin system settings endpoints.

Two parts:
- AI 设置: manage multiple OpenAI-compatible AI profiles (API keys are never
  returned raw; leaving ``api_key`` blank keeps the stored key).
- 功能: bind each feature (e.g. 公开描述总结) to one of the AI profiles.
"""
from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.config import AIConfig, DEFAULT_AI_PROMPT
from app.database import get_db
from app.schemas.response import ok
from app.services import ai_service, site_settings_service

router = APIRouter(prefix="/admin/settings", tags=["admin-settings"])


class AIProfileUpdate(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=100)
    base_url: str | None = None
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False
    model: str | None = Field(default=None, max_length=200)
    timeout: float | None = Field(default=None, ge=3, le=120)


class FeatureUpdate(BaseModel):
    key: str = Field(..., max_length=64)
    enabled: bool = False
    ai_id: str | None = Field(default=None, max_length=64)
    prompt: str | None = Field(default=None, max_length=4000)


class SystemSettingsUpdate(BaseModel):
    ais: list[AIProfileUpdate] | None = None
    features: list[FeatureUpdate] | None = None
    auto_tag_mode: str | None = None


class DisplaySettingsUpdate(BaseModel):
    show_tags: bool | None = None
    show_public_description: bool | None = None
    show_private_description: bool | None = None
    smart_description: bool | None = None
    collapse_categories_by_default: bool | None = None


class AITestRequest(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    base_url: str | None = None
    api_key: str | None = Field(default=None, max_length=512)
    model: str | None = Field(default=None, max_length=200)
    timeout: float | None = Field(default=None, ge=3, le=120)


def _validate_base_url(value: str | None) -> str:
    base_url = (value or "").strip().rstrip("/")
    if not base_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="AI 接口地址不能为空")
    if not re.match(r"^https?://", base_url, re.IGNORECASE):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AI 接口地址需以 http:// 或 https:// 开头",
        )
    return base_url


def _validate_model(value: str | None) -> str:
    model = (value or "").strip()
    if not model:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="模型名称不能为空")
    return model


def _clamp_timeout(value: float | None, default: float = 20.0) -> float:
    try:
        timeout = float(value) if value is not None else float(default)
    except (TypeError, ValueError):
        timeout = default
    return max(3.0, min(120.0, timeout))


def _build_profile(
    current: ai_service.AIProfile,
    item: AIProfileUpdate,
    profile_id: str,
) -> ai_service.AIProfile:
    """Merge submitted fields into a profile; blank API key keeps the stored one."""
    name = current.name if item.name is None else item.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="AI 名称不能为空")
    base_url = _validate_base_url(current.base_url if item.base_url is None else item.base_url)
    model = _validate_model(current.model if item.model is None else item.model)
    if item.api_key is not None and item.api_key.strip():
        api_key = item.api_key.strip()
    elif item.clear_api_key:
        api_key = ""
    else:
        api_key = current.api_key
    timeout = _clamp_timeout(
        item.timeout if item.timeout is not None else current.timeout,
        current.timeout,
    )
    return ai_service.AIProfile(
        id=profile_id,
        name=name,
        base_url=base_url,
        api_key=api_key,
        model=model,
        timeout=timeout,
    )


@router.get("/display")
def get_display_settings(
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    return ok(site_settings_service.load_display_settings(db))


@router.put("/display", dependencies=[Depends(verify_csrf)])
def update_display_settings(
    payload: DisplaySettingsUpdate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    values = payload.model_dump(exclude_none=True)
    saved = site_settings_service.save_display_settings(db, values)
    return ok(saved, "已保存")


@router.get("/ai")
def get_system_settings(
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    return ok(ai_service.public_system_settings(db))


@router.put("/ai", dependencies=[Depends(verify_csrf)])
def update_system_settings(
    payload: SystemSettingsUpdate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    auto_tag_mode: str | None = None
    if payload.auto_tag_mode is not None:
        auto_tag_mode = payload.auto_tag_mode.strip()
        if auto_tag_mode not in ai_service.AUTO_TAG_MODES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="自动打标签方式无效")

    profiles, features = ai_service.load_system_state(db)
    existing = {profile.id: profile for profile in profiles}

    if payload.ais is not None:
        next_profiles: list[ai_service.AIProfile] = []
        seen: set[str] = set()
        for item in payload.ais:
            pid = (item.id or "").strip()
            current = existing.get(pid) if pid else None
            if current is not None:
                if pid in seen:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="AI 配置 ID 重复")
                profile_id = pid
            else:
                profile_id = f"ai_{uuid.uuid4().hex[:12]}"
                current = ai_service.AIProfile(
                    id="", name="", base_url="", api_key="", model="", timeout=20.0
                )
            seen.add(profile_id)
            next_profiles.append(_build_profile(current, item, profile_id))
        profiles = next_profiles

        valid_ids = {profile.id for profile in profiles}
        for state in features.values():
            if state.ai_id and state.ai_id not in valid_ids:
                state.ai_id = ""
                state.enabled = False

    if payload.features is not None:
        definitions = {d["key"]: d for d in ai_service.FEATURE_DEFINITIONS}
        valid_ai_ids = {profile.id for profile in profiles}
        seen_features: set[str] = set()
        for item in payload.features:
            key = item.key.strip()
            definition = definitions.get(key)
            if definition is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=f"未知功能：{key}"
                )
            if key in seen_features:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="功能配置重复")
            seen_features.add(key)
            previous = features.get(key) or ai_service.FeatureState(
                prompt=definition["default_prompt"]
            )
            ai_id = previous.ai_id if item.ai_id is None else item.ai_id.strip()
            if ai_id and ai_id not in valid_ai_ids:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail="所选 AI 不存在，请重新选择"
                )
            if definition.get("supports_prompt"):
                prompt = previous.prompt if item.prompt is None else item.prompt.strip()
                prompt = prompt or definition["default_prompt"]
            else:
                prompt = ""
            if item.enabled and not ai_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"启用「{definition['name']}」前请先选择一个 AI",
                )
            features[key] = ai_service.FeatureState(
                enabled=bool(item.enabled),
                ai_id=ai_id,
                prompt=prompt,
            )

    ai_service.save_system_state(db, profiles, features)
    if auto_tag_mode is not None:
        ai_service.save_auto_tag_mode(db, auto_tag_mode)
    return ok(ai_service.public_system_settings(db), "已保存")


@router.post("/ai/test", dependencies=[Depends(verify_csrf)])
def test_ai_profile(
    payload: AITestRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Test connectivity; blank API key falls back to the stored key for that AI id."""
    profiles, _features = ai_service.load_system_state(db)
    current = next((p for p in profiles if p.id == (payload.id or "").strip()), None)
    fallback = current or ai_service.AIProfile(
        id="", name="", base_url="", api_key="", model="", timeout=20.0
    )
    base_url = _validate_base_url(
        fallback.base_url if payload.base_url is None else payload.base_url
    )
    model = _validate_model(fallback.model if payload.model is None else payload.model)
    api_key = (payload.api_key or "").strip() or fallback.api_key
    timeout = _clamp_timeout(
        payload.timeout if payload.timeout is not None else fallback.timeout,
        fallback.timeout,
    )
    cfg = AIConfig(
        enabled=True,
        base_url=base_url,
        api_key=api_key,
        model=model,
        prompt=DEFAULT_AI_PROMPT,
        timeout=timeout,
    )
    try:
        result = ai_service.test_connection(cfg)
    except ai_service.AIError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return ok(result, "连接成功")
