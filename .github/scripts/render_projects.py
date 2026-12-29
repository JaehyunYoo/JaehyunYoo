#!/usr/bin/env python3
"""Render Featured Projects grid in README.md from projects.json.

Edit projects.json to add, remove, reorder, or toggle ("enabled": true/false)
featured projects — then run this script (or push projects.json to let GitHub
Actions sync README.md automatically).
"""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS_PATH = ROOT / "projects.json"
README_PATH = ROOT / "README.md"

START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"


def badge_url(label: str, color: str, logo: str | None = None) -> str:
    encoded = urllib.parse.quote(label.replace("-", "--").replace("_", "__").replace(" ", "_"))
    url = f"https://img.shields.io/badge/{encoded}-{color.lstrip('#')}?style=flat-square"
    if logo:
        url += f"&logo={urllib.parse.quote(logo)}&logoColor=white"
    return url


def render_card(item: dict) -> str:
    icon = item.get("icon", "📦")
    name = html.escape(item["name"])
    url = (item.get("url") or "").strip()
    is_private = bool(item.get("private", False))
    desc = html.escape(item.get("description", ""))

    if url and not is_private:
        title_html = f'{icon} <a href="{html.escape(url)}">{name}</a>'
    else:
        title_html = f"{icon} {name}"

    badges = []
    for tag in item.get("tags", []):
        lbl = tag["label"]
        src = badge_url(lbl, tag.get("color", "10B981"), tag.get("logo"))
        badges.append(f'        <img src="{src}" alt="{html.escape(lbl)}" />')

    if is_private:
        src = badge_url("Private", "475569")
        badges.append(f'        <img src="{src}" alt="Private" />')

    badges_html = "\n".join(badges)
    return (
        '    <td width="50%" valign="top">\n'
        f"      <h4>{title_html}</h4>\n"
        f"      <p>{desc}</p>\n"
        "      <p>\n"
        f"{badges_html}\n"
        "      </p>\n"
        "    </td>"
    )


def render_table(projects: list[dict]) -> str:
    active = [p for p in projects if p.get("enabled", True)]
    if not active:
        return "_No featured projects enabled in `projects.json`._"

    rows = []
    for i in range(0, len(active), 2):
        left = render_card(active[i])
        if i + 1 < len(active):
            right = render_card(active[i + 1])
            rows.append(f"  <tr>\n{left}\n{right}\n  </tr>")
        else:
            # Odd item spans full width cleanly
            single = left.replace('width="50%"', 'colspan="2"')
            rows.append(f"  <tr>\n{single}\n  </tr>")

    return "<table>\n" + "\n".join(rows) + "\n</table>"


def main() -> None:
    projects = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
    readme = README_PATH.read_text(encoding="utf-8")

    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    if not pattern.search(readme):
        raise RuntimeError(f"Markers {START_MARKER} / {END_MARKER} not found in README.md")

    table_html = render_table(projects)
    replacement = f"{START_MARKER}\n{table_html}\n{END_MARKER}"
    updated = pattern.sub(replacement, readme, count=1)

    README_PATH.write_text(updated, encoding="utf-8")
    active_names = [p["name"] for p in projects if p.get("enabled", True)]
    print(f"Updated Featured Projects ({len(active_names)}): {', '.join(active_names)}")


if __name__ == "__main__":
    main()
