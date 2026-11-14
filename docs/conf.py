"""Конфигурация Sphinx для документации сервиса «3D-печать ННГУ».

Сборка:
    pip install -r requirements.txt
    sphinx-build -b html . _build/html

Тема — Shibuya (https://sphinx-themes.org/sample-sites/shibuya/).
"""

from __future__ import annotations

import os
import sys

project = "3D-печать ННГУ"
copyright = "2026, Радиофизический факультет ННГУ"
author = "Команда сервиса 3D-печати"
release = "0.2.0"
version = "0.2"

language = "ru"
root_doc = "index"

extensions = [
    "sphinx.ext.todo",
]

todo_include_todos = True
todo_emit_warnings = False

source_suffix = {".rst": "restructuredtext"}
exclude_patterns = [
    "_build",
    ".theme",
    "requirements.txt",
    "build.ps1",
    "Makefile",
    "Thumbs.db",
    ".DS_Store",
]

# Если тема установлена не в текущее окружение, а в docs/.theme (локальный
# офлайн-кэш), её всё равно можно использовать при сборке.
_local_theme = os.path.join(os.path.dirname(__file__), ".theme")
if os.path.isdir(_local_theme):
    sys.path.insert(0, _local_theme)

html_theme = "shibuya"
html_title = "3D-печать ННГУ · документация"
html_short_title = "3D-печать ННГУ"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_last_updated_fmt = "%d.%m.%Y"
html_show_sourcelink = True
html_copy_source = True

html_theme_options = {
    "accent_color": "violet",
    "color_mode": "auto",
    "page_layout": "default",
    "show_ai_links": False,
    "toctree_collapse": True,
    "globaltoc_expand_depth": 1,
    "nav_links": [
        {"title": "Сервис", "url": "http://localhost:8080"},
        {"title": "API", "url": "http://localhost:8000/api/docs"},
    ],
}

html_context = {
    "github_user": "",
    "github_repo": "",
    "github_version": "main",
    "doc_path": "docs",
}

# Порог предупреждений не влияет на сборку, но помогает держать ссылки живыми.
nitpicky = False
