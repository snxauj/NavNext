"""Seed a small starter set of real bookmarks so the fresh install is usable.

Idempotent: skips if these starter categories already exist by their real names.
This writes real rows through the ORM (no mock data); everything is editable
or deletable from the admin UI.

Usage:  python seed_starter.py
"""
from __future__ import annotations

from sqlalchemy import select

from app.database import SessionLocal
from app.models.bookmark import Bookmark
from app.models.category import Category

STARTER = [
    ("常用工具", [
        ("GitHub", "https://github.com", "代码托管与协作平台", "https://github.com/favicon.ico"),
        ("Google", "https://www.google.com", "搜索引擎", "https://www.google.com/favicon.ico"),
        ("Docker Hub", "https://hub.docker.com", "容器镜像仓库", "https://hub.docker.com/favicon.ico"),
    ]),
    ("AI", [
        ("ChatGPT", "https://chatgpt.com", "OpenAI 对话助手", "https://chatgpt.com/favicon.ico"),
        ("DeepSeek", "https://www.deepseek.com", "深度求索 AI 助手", "https://www.deepseek.com/favicon.ico"),
        ("Claude", "https://claude.ai", "Anthropic AI 助手", "https://claude.ai/favicon.ico"),
    ]),
    ("开发", [
        ("MDN Web Docs", "https://developer.mozilla.org/zh-CN/", "Web 开发文档", "https://developer.mozilla.org/favicon.ico"),
        ("Stack Overflow", "https://stackoverflow.com", "编程问答社区", "https://stackoverflow.com/favicon.ico"),
        ("Python 官网", "https://www.python.org", "Python 编程语言", "https://www.python.org/static/favicon.ico"),
    ]),
    ("生活", [
        ("哔哩哔哩", "https://www.bilibili.com", "视频社区", "https://www.bilibili.com/favicon.ico"),
        ("知乎", "https://www.zhihu.com", "知识问答社区", "https://www.zhihu.com/favicon.ico"),
        ("豆瓣", "https://www.douban.com", "读书、电影、音乐", "https://www.douban.com/favicon.ico"),
    ]),
]


def main() -> None:
    db = SessionLocal()
    try:
        starter_names = [name for name, _ in STARTER]
        existing = set(
            db.execute(select(Category.name).where(Category.name.in_(starter_names))).scalars().all()
        )
        if existing:
            print("已存在初始数据，跳过。")
            return
        for idx, (name, links) in enumerate(STARTER):
            cat = Category(name=name, description="", sort_order=idx, is_public=True)
            db.add(cat)
            db.flush()
            for order, (title, url, desc, icon_url) in enumerate(links):
                db.add(Bookmark(
                    title=title, url=url, public_description=desc,
                    icon_url=icon_url,
                    category_id=cat.id, sort_order=order, is_private=False,
                ))
        db.commit()
        print(f"已写入 {len(STARTER)} 个分类、{sum(len(x[1]) for x in STARTER)} 个书签。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
