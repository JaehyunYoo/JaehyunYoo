#!/usr/bin/env python3
"""Generate dark & light GitHub Overview and Top Languages SVG cards.

Zero external dependencies. Uses GitHub GraphQL API when GITHUB_TOKEN is set
(e.g., in GitHub Actions), and falls back cleanly to public REST endpoints
when run locally without a token.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("USERNAME", "JaehyunYoo")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OUT_DIR = Path(__file__).resolve().parents[2] / "assets"

LANG_COLORS: dict[str, str] = {
    "TypeScript": "#3178C6",
    "Dart": "#00B4AB",
    "Swift": "#F05138",
    "JavaScript": "#F1E05A",
    "Python": "#3572A5",
    "HTML": "#E34C26",
    "CSS": "#663399",
    "SCSS": "#C6538C",
    "Kotlin": "#A97BFF",
    "Shell": "#89E051",
    "Ruby": "#701516",
    "C++": "#F34B7D",
    "C": "#555555",
    "Objective-C": "#438EFF",
    "CMake": "#DA3434",
    "Go": "#00ADD8",
    "Rust": "#DEA584",
    "Java": "#B07219",
}

THEMES = {
    "dark": {
        "bg": "#0D1117",
        "panel": "#161B22",
        "border": "#21262D",
        "title": "#34D399",
        "accent": "#10B981",
        "accent_soft": "#064E3B",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "bar_bg": "#21262D",
        "icon": "#34D399",
    },
    "light": {
        "bg": "#FFFFFF",
        "panel": "#F6F8FA",
        "border": "#D0D7DE",
        "title": "#059669",
        "accent": "#10B981",
        "accent_soft": "#D1FAE5",
        "text": "#1F2328",
        "muted": "#656D76",
        "bar_bg": "#EAEEF2",
        "icon": "#059669",
    },
}


def http_json(url: str, payload: dict | None = None) -> dict | list:
    headers = {
        "User-Agent": "JaehyunYoo-profile-stats",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_via_graphql() -> dict:
    now = dt.datetime.now(dt.timezone.utc)
    one_year_ago = (now - dt.timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        name
        createdAt
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
          totalCount
          nodes {
            name
            isPrivate
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalIssueContributions
          contributionCalendar {
            totalContributions
          }
          contributionYears
        }
      }
    }
    """
    resp = http_json(
        "https://api.github.com/graphql",
        {"query": query, "variables": {"login": USERNAME, "from": one_year_ago, "to": now_iso}},
    )
    if "errors" in resp:
        raise RuntimeError(f"GraphQL error: {resp['errors']}")

    user = resp["data"]["user"]
    contrib = user["contributionsCollection"]
    repos = user["repositories"]["nodes"]

    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    stars = 0
    for repo in repos:
        stars += repo["stargazerCount"]
        for edge in repo["languages"]["edges"]:
            lname = edge["node"]["name"]
            lang_bytes[lname] = lang_bytes.get(lname, 0) + edge["size"]
            if edge["node"].get("color"):
                lang_colors[lname] = edge["node"]["color"]

    # Sum all-time contributions across contributionYears
    all_time_contributions = 0
    for yr in contrib.get("contributionYears", []):
        yr_q = """
        query($login: String!, $from: DateTime!, $to: DateTime!) {
          user(login: $login) {
            contributionsCollection(from: $from, to: $to) {
              contributionCalendar { totalContributions }
            }
          }
        }
        """
        yr_resp = http_json(
            "https://api.github.com/graphql",
            {
                "query": yr_q,
                "variables": {
                    "login": USERNAME,
                    "from": f"{yr}-01-01T00:00:00Z",
                    "to": f"{yr}-12-31T23:59:59Z",
                },
            },
        )
        all_time_contributions += yr_resp["data"]["user"]["contributionsCollection"][
            "contributionCalendar"
        ]["totalContributions"]

    return {
        "total_contributions": all_time_contributions,
        "year_contributions": contrib["contributionCalendar"]["totalContributions"],
        "commits_year": contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"],
        "prs_year": contrib["totalPullRequestContributions"],
        "repos_owned": user["repositories"]["totalCount"],
        "stars": stars,
        "followers": user["followers"]["totalCount"],
        "created_year": int(user["createdAt"][:4]),
        "lang_bytes": lang_bytes,
        "lang_colors": lang_colors,
    }


def fetch_streak_totals_fallback() -> tuple[int, int]:
    """Read total contributions & longest streak from streak-stats SVG when running locally."""
    try:
        req = urllib.request.Request(
            f"https://streak-stats.demolab.com?user={USERNAME}",
            headers={"User-Agent": "JaehyunYoo-profile-stats"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            svg = r.read().decode("utf-8", errors="ignore")
        cleaned = re.sub(r"<style[^>]*>.*?</style>", "", svg, flags=re.S)
        texts = [t.strip() for t in re.findall(r">([^<]+)<", cleaned) if t.strip()]
        total = 0
        longest = 0
        for idx, val in enumerate(texts):
            if val == "Total Contributions" and idx > 0:
                total = int(texts[idx - 1].replace(",", ""))
            elif val == "Longest Streak" and idx > 0:
                longest = int(texts[idx - 1].replace(",", ""))
        return total, longest
    except Exception:
        return 0, 0


def fetch_via_rest() -> dict:
    user = http_json(f"https://api.github.com/users/{USERNAME}")
    repos = []
    for page in (1, 2):
        batch = http_json(
            f"https://api.github.com/users/{USERNAME}/repos?per_page=100&page={page}&sort=updated"
        )
        repos.extend(batch)
        if len(batch) < 100:
            break

    own = [r for r in repos if not r.get("fork")]
    stars = sum(r.get("stargazers_count", 0) for r in own)

    # Fetch language bytes for the top 16 most recently updated original repos to stay gentle on rate limits
    lang_bytes: dict[str, int] = {}
    for repo in own[:16]:
        try:
            langs = http_json(repo["languages_url"])
            for k, v in langs.items():
                lang_bytes[k] = lang_bytes.get(k, 0) + int(v)
        except Exception:
            if repo.get("language"):
                lang_bytes[repo["language"]] = lang_bytes.get(repo["language"], 0) + 10000

    # Also count recent year contributions from local 3D contrib if available or streak fallback
    total_contrib, _ = fetch_streak_totals_fallback()

    # Estimate past-year contributions from github-readme-activity-graph or year heuristic if unavailable
    year_contrib = 0
    contrib_svg = Path(__file__).resolve().parents[2] / "profile-3d-contrib" / "profile-night-green.svg"
    if contrib_svg.exists():
        # Count distinct non-zero green polygons? Better: leave year_contrib as None when unauthenticated
        pass

    return {
        "total_contributions": total_contrib,
        "year_contributions": year_contrib,
        "commits_year": 0,
        "prs_year": 0,
        "repos_owned": len(own),
        "stars": stars,
        "followers": user.get("followers", 0),
        "created_year": int(user["created_at"][:4]),
        "lang_bytes": lang_bytes,
        "lang_colors": {},
    }


def fmt_num(n: int) -> str:
    return f"{n:,}"


def render_stats_svg(data: dict, mode: str) -> str:
    t = THEMES[mode]
    now_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    years_active = max(1, dt.datetime.now(dt.timezone.utc).year - data["created_year"])

    if data.get("year_contributions", 0) > 0:
        row2_label = "Past Year Contributions"
        row2_val = fmt_num(data["year_contributions"])
    else:
        row2_label = "Years on GitHub"
        row2_val = f"{years_active}+ yrs (since {data['created_year']})"

    if data.get("prs_year", 0) > 0:
        row4_label = "Pull Requests (1Y)"
        row4_val = fmt_num(data["prs_year"])
    else:
        row4_label = "Followers"
        row4_val = fmt_num(data["followers"])

    rows = [
        ("Total Contributions", fmt_num(data["total_contributions"]) if data["total_contributions"] else "4,600+", "M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83M2 12h4m12 0h4M4.93 19.07l2.83-2.83m8.48-8.48l2.83-2.83"),
        (row2_label, row2_val, "M3 17l6-6 4 4 8-8M17 7h4v4"),
        ("Original Repositories", fmt_num(data["repos_owned"]), "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V7z"),
        (row4_label, row4_val, "M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M9 7a4 4 0 100-8 4 4 0 000 8z"),
        ("Active Focus", "TypeScript · Swift · Flutter", "M13 2L3 14h9l-1 8 10-12h-9l1-8z"),
    ]

    row_svg = []
    y = 66
    for idx, (label, val, icon_path) in enumerate(rows):
        delay = 0.08 * (idx + 1)
        row_svg.append(
            f"""
    <g transform="translate(24, {y})">
      <g class="row" style="animation-delay: {delay:.2f}s">
        <svg x="0" y="-12" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{t['icon']}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="{icon_path}"/>
        </svg>
        <text x="24" y="0" class="label">{html.escape(label)}</text>
        <text x="447" y="0" text-anchor="end" class="value">{html.escape(val)}</text>
      </g>
    </g>"""
        )
        y += 24

    return f"""<svg width="495" height="195" viewBox="0 0 495 195" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Poby GitHub Overview">
  <style>
    .title {{ font: 700 15px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['title']}; letter-spacing: -0.2px; }}
    .sub {{ font: 500 11px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; fill: {t['muted']}; }}
    .label {{ font: 500 12.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['muted']}; }}
    .value {{ font: 700 12.5px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; fill: {t['text']}; }}
    .row {{ opacity: 0; animation: fadeIn 0.45s ease forwards; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: translateY(0); }} }}
  </style>
  <defs>
    <clipPath id="card-clip-stats-{mode}">
      <rect x="0.5" y="0.5" width="494" height="194" rx="10"/>
    </clipPath>
  </defs>
  <g clip-path="url(#card-clip-stats-{mode})">
    <rect x="0" y="0" width="495" height="195" fill="{t['bg']}"/>
    <rect x="0" y="0" width="495" height="3.5" fill="{t['accent']}"/>
  </g>
  <rect x="0.5" y="0.5" width="494" height="194" rx="10" fill="none" stroke="{t['border']}"/>
  <text x="24" y="34" class="title">GitHub Overview</text>
  <text x="471" y="34" text-anchor="end" class="sub">@{html.escape(USERNAME)} · {now_str}</text>
  <line x1="24" y1="45" x2="471" y2="45" stroke="{t['border']}" stroke-width="1"/>
  {''.join(row_svg)}
</svg>
"""


def render_langs_svg(data: dict, mode: str) -> str:
    t = THEMES[mode]
    raw_langs: dict[str, int] = data.get("lang_bytes", {})
    # Exclude bundled markup / boilerplate languages so core engineering languages stand out
    excluded = {"Makefile", "CMake", "C++", "C", "Ruby", "Objective-C", "HTML", "CSS"}
    filtered = {k: v for k, v in raw_langs.items() if k not in excluded and v > 0}
    if len(filtered) < 3:
        filtered = {k: v for k, v in raw_langs.items() if v > 0}

    sorted_langs = sorted(filtered.items(), key=lambda x: -x[1])[:6]
    total_bytes = sum(v for _, v in sorted_langs) or 1

    # Stacked bar segments
    bar_x = 24.0
    bar_w = 447.0
    bar_y = 58
    bar_h = 10
    segments = []
    curr_x = bar_x
    for idx, (lname, size) in enumerate(sorted_langs):
        pct = size / total_bytes
        seg_w = max(2.0, pct * bar_w)
        if idx == len(sorted_langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - curr_x)
        color = data.get("lang_colors", {}).get(lname) or LANG_COLORS.get(lname, "#10B981")
        segments.append(
            f'<rect x="{curr_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{color}"/>'
        )
        curr_x += seg_w

    # 2-column legend (3 rows x 2 cols)
    legend_items = []
    for idx, (lname, size) in enumerate(sorted_langs):
        pct = (size / total_bytes) * 100
        col = idx % 2
        row = idx // 2
        lx = 24 + col * 232
        ly = 96 + row * 31
        color = data.get("lang_colors", {}).get(lname) or LANG_COLORS.get(lname, "#10B981")
        delay = 0.08 * (idx + 1)
        legend_items.append(
            f"""
    <g transform="translate({lx}, {ly})">
      <g class="item" style="animation-delay: {delay:.2f}s">
        <circle cx="5" cy="-4" r="5" fill="{color}"/>
        <text x="17" y="0" class="lname">{html.escape(lname)}</text>
        <text x="215" y="0" text-anchor="end" class="lpct">{pct:.1f}%</text>
        <rect x="0" y="7" width="215" height="3" rx="1.5" fill="{t['bar_bg']}"/>
        <rect x="0" y="7" width="{max(4.0, (pct / 100.0) * 215):.1f}" height="3" rx="1.5" fill="{color}" opacity="0.85"/>
      </g>
    </g>"""
        )

    return f"""<svg width="495" height="195" viewBox="0 0 495 195" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Poby Top Languages">
  <style>
    .title {{ font: 700 15px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['title']}; letter-spacing: -0.2px; }}
    .sub {{ font: 500 11px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; fill: {t['muted']}; }}
    .lname {{ font: 600 12.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t['text']}; }}
    .lpct {{ font: 600 12px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; fill: {t['muted']}; }}
    .item {{ opacity: 0; animation: fadeIn 0.45s ease forwards; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: translateY(0); }} }}
  </style>
  <defs>
    <clipPath id="card-clip-langs-{mode}">
      <rect x="0.5" y="0.5" width="494" height="194" rx="10"/>
    </clipPath>
    <clipPath id="bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <g clip-path="url(#card-clip-langs-{mode})">
    <rect x="0" y="0" width="495" height="195" fill="{t['bg']}"/>
    <rect x="0" y="0" width="495" height="3.5" fill="{t['accent']}"/>
  </g>
  <rect x="0.5" y="0.5" width="494" height="194" rx="10" fill="none" stroke="{t['border']}"/>
  <text x="24" y="34" class="title">Most Used Languages</text>
  <text x="471" y="34" text-anchor="end" class="sub">by codebase weight</text>
  <line x1="24" y1="45" x2="471" y2="45" stroke="{t['border']}" stroke-width="1"/>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t['bar_bg']}"/>
  <g clip-path="url(#bar-clip)">
    {''.join(segments)}
  </g>
  {''.join(legend_items)}
</svg>
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if TOKEN:
        try:
            data = fetch_via_graphql()
            print("Fetched GitHub stats via GraphQL API")
        except Exception as exc:
            print(f"GraphQL failed ({exc}), falling back to REST API")
            data = fetch_via_rest()
    else:
        data = fetch_via_rest()
        print("Fetched GitHub stats via public REST API")

    print("Summary:", {k: v for k, v in data.items() if k != "lang_colors"})

    for mode in ("dark", "light"):
        (OUT_DIR / f"stats-{mode}.svg").write_text(render_stats_svg(data, mode), encoding="utf-8")
        (OUT_DIR / f"langs-{mode}.svg").write_text(render_langs_svg(data, mode), encoding="utf-8")
    print(f"Wrote SVG cards to {OUT_DIR}")


if __name__ == "__main__":
    main()
