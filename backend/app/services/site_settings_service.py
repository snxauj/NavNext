"""Site display settings stored in the ``settings`` key/value table.

Controls which bookmark fields are visible on the public front page:
tags, public description and private description. Private description is
additionally gated by login state on both API and UI level. ``smart_description``
switches description display between a smart mode (private-first, pick one,
never fall back to the URL) and the legacy per-field switches.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.setting import Setting

DISPLAY_CONFIG_KEY = "display_config"

DEFAULT_DISPLAY_SETTINGS: dict[str, bool] = {
    "show_tags": True,
    "show_public_description": True,
    "show_private_description": True,
    # 智能显示：开启后私有描述（登录时）优先、二选一、永不回退显示网址，
    # 且忽略 show_public_description / show_private_description 两个开关；
    # 关闭时回到由这两个开关分别控制的模式。
    "smart_description": True,
    "collapse_categories_by_default": True,
}


def load_display_settings(db: Session) -> dict[str, bool]:
    row = db.query(Setting).filter(Setting.key == DISPLAY_CONFIG_KEY).first()
    data: Any = None
    if row is not None and row.value:
        try:
            data = json.loads(row.value)
        except (TypeError, ValueError):
            data = None
    if not isinstance(data, dict):
        data = {}
    return {
        key: bool(data.get(key, default))
        for key, default in DEFAULT_DISPLAY_SETTINGS.items()
    }


def save_display_settings(db: Session, values: dict[str, Any]) -> dict[str, bool]:
    current = load_display_settings(db)
    payload = {
        key: bool(values[key]) if key in values and values[key] is not None else current[key]
        for key in DEFAULT_DISPLAY_SETTINGS
    }
    row = db.query(Setting).filter(Setting.key == DISPLAY_CONFIG_KEY).first()
    if row is None:
        row = Setting(key=DISPLAY_CONFIG_KEY, description="前台显示内容设置")
        db.add(row)
    row.value = json.dumps(payload, ensure_ascii=False)
    db.commit()
    return payload
