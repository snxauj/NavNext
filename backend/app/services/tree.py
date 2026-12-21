"""Generic tree builder for flat category lists."""
from __future__ import annotations

from typing import TypeVar

T = TypeVar("T")


def build_tree(nodes: list[dict]) -> list[dict]:
    """Turn a flat list of category dicts (with parent_id) into nested dicts.

    Each node gets a ``children`` list. Orphans (parent_id missing from the set)
    are treated as roots so no data is ever silently dropped.
    """
    by_id: dict[int, dict] = {n["id"]: n for n in nodes}
    for n in nodes:
        n.setdefault("children", [])

    roots: list[dict] = []
    for n in nodes:
        parent = by_id.get(n.get("parent_id"))
        if parent is None:
            roots.append(n)
        else:
            parent["children"].append(n)

    def sort_recursive(items: list[dict]) -> None:
        items.sort(key=lambda x: (x.get("sort_order", 0), x["id"]))
        for item in items:
            sort_recursive(item["children"])

    sort_recursive(roots)
    return roots
