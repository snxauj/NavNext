"""AI services via any OpenAI-compatible Chat Completions API.

Multiple AI profiles and per-feature selections are stored in the ``settings``
table (keys ``ai_configs`` and ``feature_configs``). YAML/env defaults from the
``ai`` section are used as the initial single profile when nothing is saved yet.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import AIConfig, DEFAULT_AI_PROMPT, DEFAULT_AUTO_TAG_PROMPT, settings
from app.models.setting import Setting

logger = logging.getLogger("navnext.ai")

LEGACY_SETTINGS_KEY = "ai_config"
AI_CONFIGS_KEY = "ai_configs"
FEATURE_CONFIGS_KEY = "feature_configs"
AUTO_TAG_CONFIG_KEY = "auto_tag_config"

FEATURE_PUBLIC_DESCRIPTION = "public_description"
FEATURE_AUTO_TAG = "auto_tag"

AUTO_TAG_MODE_EXISTING = "existing_only"
AUTO_TAG_MODE_CREATE = "auto_create"
AUTO_TAG_MODES = {AUTO_TAG_MODE_EXISTING, AUTO_TAG_MODE_CREATE}
DEFAULT_AUTO_TAG_MODE = AUTO_TAG_MODE_EXISTING

FEATURE_DEFINITIONS: list[dict[str, Any]] = [
    {
        "key": FEATURE_PUBLIC_DESCRIPTION,
        "name": "公开描述总结",
        "description": (
            "识别书签时，将网页标题、描述和正文节选发送到所选 AI，生成简短的公开描述；"
            "关闭或调用失败时，使用清洗后的网页描述或正文摘要（过滤网页代码）。"
        ),
        "supports_prompt": True,
        "default_prompt": DEFAULT_AI_PROMPT,
    },
    {
        "key": FEATURE_AUTO_TAG,
        "name": "自动打标签",
        "description": (
            "识别书签时，让所选 AI 根据网页内容推荐 2~5 个标签；可选择仅使用「标签管理」中的已有标签，"
            "或自动创建新标签并加入「标签管理」；只追加标签，不会删除书签已有的标签。"
        ),
        "supports_prompt": True,
        "default_prompt": DEFAULT_AUTO_TAG_PROMPT,
    },
]


class AIError(RuntimeError):
    pass


@dataclass
class AIProfile:
    """One configured AI endpoint (API key is stored but never returned raw)."""

    id: str
    name: str
    base_url: str
    api_key: str = ""
    model: str = "gpt-4o-mini"
    timeout: float = 20.0


@dataclass
class FeatureState:
    enabled: bool = False
    ai_id: str = ""
    prompt: str = ""


def _clamp_timeout(value: Any) -> float:
    try:
        timeout = float(value)
    except (TypeError, ValueError):
        timeout = 20.0
    return max(3.0, min(120.0, timeout))


def _mask_key(key: str) -> str:
    key = (key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:3]}****{key[-4:]}"


def _parse_json(value: str | None) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _setting_row(db: Session, key: str) -> Setting | None:
    return db.query(Setting).filter(Setting.key == key).first()


def _profile_from_dict(data: Any) -> AIProfile | None:
    if not isinstance(data, dict):
        return None
    pid = str(data.get("id") or "").strip() or f"ai_{uuid.uuid4().hex[:12]}"
    return AIProfile(
        id=pid[:64],
        name=str(data.get("name") or "AI").strip()[:100] or "AI",
        base_url=str(data.get("base_url") or settings.ai.base_url).strip(),
        api_key=str(data.get("api_key") or ""),
        model=str(data.get("model") or settings.ai.model).strip(),
        timeout=_clamp_timeout(data.get("timeout", settings.ai.timeout)),
    )


def _feature_state_from_dict(data: Any, default_prompt: str) -> FeatureState:
    if not isinstance(data, dict):
        return FeatureState(prompt=default_prompt)
    return FeatureState(
        enabled=bool(data.get("enabled", False)),
        ai_id=str(data.get("ai_id") or "").strip()[:64],
        prompt=str(data.get("prompt") or default_prompt),
    )


def load_system_state(db: Session | None = None) -> tuple[list[AIProfile], dict[str, FeatureState]]:
    """Load configured AI profiles and feature settings, migrating legacy data."""
    profiles: list[AIProfile] | None = None
    features: dict[str, FeatureState] | None = None
    legacy: dict[str, Any] | None = None

    if db is not None:
        ai_row = _setting_row(db, AI_CONFIGS_KEY)
        raw_ai = _parse_json(ai_row.value) if ai_row is not None else None
        if isinstance(raw_ai, list):
            loaded: list[AIProfile] = []
            seen: set[str] = set()
            for entry in raw_ai:
                profile = _profile_from_dict(entry)
                if profile is None:
                    continue
                if profile.id in seen:
                    profile.id = f"ai_{uuid.uuid4().hex[:12]}"
                seen.add(profile.id)
                loaded.append(profile)
            profiles = loaded

        feature_row = _setting_row(db, FEATURE_CONFIGS_KEY)
        raw_features = _parse_json(feature_row.value) if feature_row is not None else None
        if isinstance(raw_features, dict):
            features = {}
            for definition in FEATURE_DEFINITIONS:
                key = definition["key"]
                if key in raw_features:
                    features[key] = _feature_state_from_dict(
                        raw_features.get(key), definition["default_prompt"]
                    )

        if profiles is None or features is None:
            legacy_row = _setting_row(db, LEGACY_SETTINGS_KEY)
            legacy_data = _parse_json(legacy_row.value) if legacy_row is not None else None
            if isinstance(legacy_data, dict):
                legacy = legacy_data

    legacy_used = False
    if profiles is None:
        if legacy is not None:
            profiles = [
                AIProfile(
                    id="default",
                    name="默认 AI",
                    base_url=str(legacy.get("base_url") or settings.ai.base_url).strip(),
                    api_key=str(legacy.get("api_key") or ""),
                    model=str(legacy.get("model") or settings.ai.model).strip(),
                    timeout=_clamp_timeout(legacy.get("timeout", settings.ai.timeout)),
                )
            ]
            legacy_used = True
        else:
            profiles = [
                AIProfile(
                    id="default",
                    name="默认 AI",
                    base_url=settings.ai.base_url,
                    api_key=settings.ai.api_key,
                    model=settings.ai.model,
                    timeout=_clamp_timeout(settings.ai.timeout),
                )
            ]

    if features is None:
        features = {}
        if legacy_used and legacy is not None:
            default_prompt = str(legacy.get("prompt") or DEFAULT_AI_PROMPT)
            features[FEATURE_PUBLIC_DESCRIPTION] = FeatureState(
                enabled=bool(legacy.get("enabled", settings.ai.enabled)),
                ai_id=profiles[0].id if profiles else "",
                prompt=default_prompt,
            )
        else:
            features[FEATURE_PUBLIC_DESCRIPTION] = FeatureState(
                enabled=bool(settings.ai.enabled and profiles),
                ai_id=profiles[0].id if profiles else "",
                prompt=settings.ai.prompt or DEFAULT_AI_PROMPT,
            )

    for definition in FEATURE_DEFINITIONS:
        key = definition["key"]
        state = features.get(key)
        if state is None:
            state = FeatureState(prompt=definition["default_prompt"])
        if definition.get("supports_prompt") and not state.prompt.strip():
            state.prompt = definition["default_prompt"]
        features[key] = state
    return profiles, features


def _upsert_setting(db: Session, key: str, value: str, description: str) -> None:
    row = _setting_row(db, key)
    if row is None:
        row = Setting(key=key, description=description)
        db.add(row)
    row.value = value


def save_system_state(
    db: Session,
    profiles: list[AIProfile],
    features: dict[str, FeatureState],
) -> None:
    ai_payload = [
        {
            "id": profile.id,
            "name": profile.name,
            "base_url": profile.base_url,
            "api_key": profile.api_key,
            "model": profile.model,
            "timeout": _clamp_timeout(profile.timeout),
        }
        for profile in profiles
    ]
    feature_payload = {
        definition["key"]: {
            "enabled": bool(features.get(definition["key"], FeatureState()).enabled),
            "ai_id": features.get(definition["key"], FeatureState()).ai_id,
            "prompt": features.get(definition["key"], FeatureState()).prompt,
        }
        for definition in FEATURE_DEFINITIONS
    }
    _upsert_setting(
        db,
        AI_CONFIGS_KEY,
        json.dumps(ai_payload, ensure_ascii=False),
        "AI 服务配置列表",
    )
    _upsert_setting(
        db,
        FEATURE_CONFIGS_KEY,
        json.dumps(feature_payload, ensure_ascii=False),
        "功能配置",
    )
    legacy_row = _setting_row(db, LEGACY_SETTINGS_KEY)
    if legacy_row is not None:
        db.delete(legacy_row)
    db.commit()


def public_ai(profile: AIProfile) -> dict[str, Any]:
    """Serialize one AI profile without exposing the raw API key."""
    return {
        "id": profile.id,
        "name": profile.name,
        "base_url": profile.base_url,
        "model": profile.model,
        "timeout": _clamp_timeout(profile.timeout),
        "has_api_key": bool(profile.api_key),
        "api_key_masked": _mask_key(profile.api_key),
    }


def load_auto_tag_mode(db: Session | None = None) -> str:
    """Return the auto-tag mode: existing_only (default) or auto_create."""
    if db is None:
        return DEFAULT_AUTO_TAG_MODE
    row = _setting_row(db, AUTO_TAG_CONFIG_KEY)
    data = _parse_json(row.value) if row is not None else None
    mode = data.get("mode") if isinstance(data, dict) else None
    return mode if mode in AUTO_TAG_MODES else DEFAULT_AUTO_TAG_MODE


def save_auto_tag_mode(db: Session, mode: str) -> str:
    """Persist the auto-tag mode (validated by caller)."""
    if mode not in AUTO_TAG_MODES:
        mode = DEFAULT_AUTO_TAG_MODE
    _upsert_setting(
        db,
        AUTO_TAG_CONFIG_KEY,
        json.dumps({"mode": mode}, ensure_ascii=False),
        "自动打标签设置",
    )
    db.commit()
    return mode


def public_system_settings(db: Session | None = None) -> dict[str, Any]:
    profiles, features = load_system_state(db)
    public_features = []
    for definition in FEATURE_DEFINITIONS:
        key = definition["key"]
        state = features.get(key, FeatureState())
        prompt = state.prompt if definition.get("supports_prompt") else ""
        if definition.get("supports_prompt") and not prompt.strip():
            prompt = definition["default_prompt"]
        public_features.append({
            "key": key,
            "name": definition["name"],
            "description": definition["description"],
            "supports_prompt": bool(definition.get("supports_prompt")),
            "enabled": bool(state.enabled),
            "ai_id": state.ai_id,
            "prompt": prompt,
            "default_prompt": definition["default_prompt"],
        })
    return {
        "ais": [public_ai(profile) for profile in profiles],
        "features": public_features,
        "auto_tag_mode": load_auto_tag_mode(db),
    }


def load_feature_ai_config(
    db: Session | None = None,
    feature_key: str = FEATURE_PUBLIC_DESCRIPTION,
) -> AIConfig:
    """Build the effective AI config for a feature (disabled if not usable)."""
    profiles, features = load_system_state(db)
    state = features.get(feature_key)
    definition = next(
        (d for d in FEATURE_DEFINITIONS if d["key"] == feature_key),
        FEATURE_DEFINITIONS[0],
    )
    default_prompt = definition.get("default_prompt") or DEFAULT_AI_PROMPT
    default_config = AIConfig(
        enabled=False,
        base_url=settings.ai.base_url,
        api_key="",
        model=settings.ai.model,
        prompt=default_prompt,
        timeout=_clamp_timeout(settings.ai.timeout),
    )
    if state is None or not state.enabled:
        return default_config
    profile = next((p for p in profiles if p.id == state.ai_id), None)
    if profile is None:
        return default_config
    return AIConfig(
        enabled=True,
        base_url=profile.base_url,
        api_key=profile.api_key,
        model=profile.model,
        prompt=(state.prompt or "").strip() or default_prompt,
        timeout=_clamp_timeout(profile.timeout),
    )


def _chat_endpoint(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not re.match(r"^https?://", url, re.IGNORECASE):
        raise AIError("AI 接口地址需以 http:// 或 https:// 开头")
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def chat_completion(
    config: AIConfig,
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 300,
    temperature: float = 0.4,
) -> str:
    """Call the configured OpenAI-compatible Chat Completions endpoint."""
    model = (config.model or "").strip()
    if not model:
        raise AIError("未配置 AI 模型名称")
    endpoint = _chat_endpoint(config.base_url)

    headers = {"Content-Type": "application/json", "User-Agent": "NavNext/1.0"}
    api_key = (config.api_key or "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    timeout = _clamp_timeout(config.timeout)
    limits = httpx.Timeout(
        connect=min(8.0, timeout),
        read=timeout,
        write=min(10.0, timeout),
        pool=5.0,
    )
    try:
        with httpx.Client(timeout=limits) as client:
            response = client.post(endpoint, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise AIError("AI 接口请求超时") from exc
    except httpx.HTTPError as exc:
        raise AIError(f"无法连接 AI 接口：{exc}") from exc

    if response.status_code >= 400:
        detail = ""
        try:
            body = response.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict):
                    detail = str(err.get("message") or "")
                elif isinstance(err, str):
                    detail = err
                if not detail:
                    detail = str(body.get("message") or "")
        except ValueError:
            detail = response.text.strip()
        detail = re.sub(r"\s+", " ", detail)[:200]
        raise AIError(
            f"AI 接口返回 HTTP {response.status_code}" + (f"：{detail}" if detail else "")
        )

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise AIError("AI 接口返回格式不符合 OpenAI Chat Completions 规范") from exc

    if isinstance(content, list):
        content = "".join(
            str(part.get("text", "")) for part in content if isinstance(part, dict)
        )
    return str(content or "").strip()


def clean_ai_output(text: str) -> str:
    """Trim common wrappers (code fences, labels, quotes) from model output."""
    s = (text or "").strip()
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = s.strip()
    s = re.sub(r"^(?:公开)?(?:描述|简介|总结|摘要|summary|description)\s*[:：]\s*", "", s, flags=re.IGNORECASE)
    s = s.strip().strip("\"'“”‘’「」")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def summarize_description(
    config: AIConfig,
    *,
    title: str,
    url: str,
    meta_description: str = "",
    page_text: str = "",
) -> str:
    """Ask the model for a short public description; raises AIError on failure."""
    if not config.enabled:
        return ""
    prompt = (config.prompt or DEFAULT_AI_PROMPT).strip() or DEFAULT_AI_PROMPT
    lines = [f"标题：{title or '（无）'}", f"网址：{url}"]
    if meta_description:
        lines.append(f"网页描述：{meta_description}")
    if page_text:
        lines.append(f"网页正文节选：\n{page_text[:1800]}")
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "\n".join(lines)},
    ]
    raw = chat_completion(config, messages, max_tokens=260, temperature=0.4)
    return clean_ai_output(raw)


def _split_tag_text(text: str) -> list[str]:
    s = (text or "").strip()
    s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
    s = re.sub(r"\s*```$", "", s)
    s = re.sub(r"^(?:AI\s*)?(?:推荐)?标签(?:建议)?\s*[:：]\s*", "", s, flags=re.IGNORECASE)
    s = s.strip()
    if not s:
        return []
    parts = re.split(r"[,，、;；\n\r|]+", s)
    if len(parts) == 1 and " " in s:
        # Some models separate tags with spaces when no comma is used.
        parts = re.split(r"\s+", s)
    return parts


def clean_tag_names(text: str, limit: int = 5) -> list[str]:
    """Turn model tag output into a clean, deduplicated list of short tag names."""
    result: list[str] = []
    seen: set[str] = set()
    for raw in _split_tag_text(text):
        name = raw.strip()
        name = re.sub(r"^(?:[-*•·]\s*|#\s*|\d{1,2}\s*[.、)）:：]\s*)", "", name)
        name = name.strip().strip("\"'“”‘’「」『』[]【】()（）《》")
        name = re.sub(r"[。.!！?？:：,，;；]+$", "", name).strip()
        name = re.sub(r"\s+", " ", name)
        if not name or len(name) > 24:
            continue
        if len(name) == 1 and not ("\u4e00" <= name <= "\u9fff"):
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(name)
        if len(result) >= limit:
            break
    return result


def suggest_tags(
    config: AIConfig,
    *,
    title: str,
    url: str,
    meta_description: str = "",
    page_text: str = "",
    description: str = "",
) -> list[str]:
    """Ask the model for a few short tags; raises AIError on failure."""
    if not config.enabled:
        return []
    prompt = (config.prompt or DEFAULT_AUTO_TAG_PROMPT).strip() or DEFAULT_AUTO_TAG_PROMPT
    lines = [f"标题：{title or '（无）'}", f"网址：{url}"]
    if description:
        lines.append(f"网站简介：{description}")
    elif meta_description:
        lines.append(f"网页描述：{meta_description}")
    if page_text:
        lines.append(f"网页正文节选：\n{page_text[:1500]}")
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "\n".join(lines)},
    ]
    raw = chat_completion(config, messages, max_tokens=120, temperature=0.2)
    return clean_tag_names(raw)


def test_connection(config: AIConfig) -> dict[str, Any]:
    """Send a tiny prompt to verify the endpoint/key/model work."""
    if not (config.base_url or "").strip():
        raise AIError("请先填写 AI 接口地址")
    if not (config.model or "").strip():
        raise AIError("请先填写模型名称")
    start = time.perf_counter()
    reply = chat_completion(
        config,
        [{"role": "user", "content": "请只回复：OK"}],
        max_tokens=16,
        temperature=0.0,
    )
    latency_ms = int((time.perf_counter() - start) * 1000)
    return {"reply": reply[:100], "latency_ms": latency_ms}
