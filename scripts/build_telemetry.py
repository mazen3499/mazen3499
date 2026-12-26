#!/usr/bin/env python3
"""Generate theme-adaptive GitHub Executive KPI telemetry SVGs (Camo-safe).

Stdlib-only Python 3.10+. Supports:
  - Live fetch via GitHub REST API (paginated repos + user profile)
  - --offline-seed: honest Day-0 baseline cards before first Actions run
  - --test: deterministic unit tests for aggregation, escaping, and Camo safety
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

DATA_BI_KEYWORDS = (
    "python",
    "sql",
    "power-bi",
    "powerbi",
    "power bi",
    "tableau",
    "duckdb",
    "streamlit",
    "data-analytics",
    "data-engineering",
    "business-intelligence",
    "bi",
    "etl",
    "star-schema",
    "medallion",
    "parquet",
    "pandas",
    "scipy",
    "mysql",
    "sql-server",
    "analytics",
    "dax",
    "warehouse",
)

LANG_COLORS = {
    "Python": "#38BDF8",
    "SQL": "#10B981",
    "Jupyter Notebook": "#F59E0B",
    "T-SQL": "#0EA5E9",
    "TSQL": "#0EA5E9",
    "C++": "#818CF8",
    "PowerShell": "#60A5FA",
    "DAX": "#FBBF24",
    "Shell": "#34D399",
    "Other": "#64748B",
}

THEMES = {
    "dark": {
        "canvas": "#0D1117",
        "surface": "#161B22",
        "border": "#30363D",
        "text_primary": "#F0F6FC",
        "text_secondary": "#8B949E",
        "accent_primary": "#38BDF8",
        "accent_secondary": "#10B981",
        "bar_track": "#21262D",
    },
    "light": {
        "canvas": "#FFFFFF",
        "surface": "#F6F8FA",
        "border": "#D0D7DE",
        "text_primary": "#1F2328",
        "text_secondary": "#59636E",
        "accent_primary": "#0284C7",
        "accent_secondary": "#059669",
        "bar_track": "#EAEEF2",
    },
}


def _xml(value: Any) -> str:
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


def _github_get(url: str, token: str | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "mazen3499-telemetry",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _is_data_bi_repo(repo: dict[str, Any]) -> bool:
    topics = " ".join(str(t) for t in (repo.get("topics") or []))
    text = " ".join(
        [
            str(repo.get("name") or ""),
            str(repo.get("description") or ""),
            str(repo.get("language") or ""),
            topics,
        ]
    ).lower()
    return any(kw in text for kw in DATA_BI_KEYWORDS)


def aggregate_telemetry(
    username: str,
    profile: dict[str, Any],
    repos: list[dict[str, Any]],
    generated_at: str | None = None,
) -> dict[str, Any]:
    owned = [r for r in repos if not r.get("fork")]
    public_repos = int(profile.get("public_repos", len(owned)))
    total_stars = sum(int(r.get("stargazers_count") or 0) for r in owned)
    data_bi_count = sum(1 for r in owned if _is_data_bi_repo(r))

    latest_push = ""
    for repo in owned:
        pushed = str(repo.get("pushed_at") or "")
        if pushed and pushed > latest_push:
            latest_push = pushed
    latest_activity = latest_push[:10] if latest_push else "N/A"

    lang_counts: Counter[str] = Counter()
    for repo in owned:
        lang = repo.get("language")
        if lang:
            lang_counts[str(lang)] += 1

    total_lang_repos = sum(lang_counts.values())
    languages: list[dict[str, Any]] = []
    if total_lang_repos > 0:
        top = lang_counts.most_common(4)
        other_count = total_lang_repos - sum(c for _, c in top)
        items = list(top)
        if other_count > 0:
            items.append(("Other", other_count))
        running = 0.0
        for idx, (name, count) in enumerate(items):
            if idx == len(items) - 1:
                pct = round(max(0.0, 100.0 - running), 1)
            else:
                pct = round((count / total_lang_repos) * 100.0, 1)
                running += pct
            languages.append(
                {
                    "name": name,
                    "count": count,
                    "pct": pct,
                    "color": LANG_COLORS.get(name, LANG_COLORS["Other"]),
                }
            )

    stamp = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d UTC")
    return {
        "username": username,
        "public_repos": str(public_repos),
        "total_stars": str(total_stars),
        "data_bi_repos": str(data_bi_count),
        "latest_activity": latest_activity,
        "languages": languages,
        "status": "LIVE",
        "updated_at": stamp,
        "source_note": f"Auto-synced via GitHub Actions · {stamp}",
    }


def build_offline_seed(username: str) -> dict[str, Any]:
    return {
        "username": username,
        "public_repos": "—",
        "total_stars": "—",
        "data_bi_repos": "—",
        "latest_activity": "Pending Sync",
        "languages": [],
        "status": "PENDING SYNC",
        "updated_at": "Awaiting first run",
        "source_note": "Run .github/workflows/telemetry.yml to populate live GitHub API metrics",
    }


def fetch_github_telemetry(username: str, token: str | None = None) -> dict[str, Any]:
    profile = _github_get(f"https://api.github.com/users/{username}", token=token)
    repos: list[dict[str, Any]] = []
    for page in range(1, 11):
        batch = _github_get(
            f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=pushed&page={page}",
            token=token,
        )
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
    return aggregate_telemetry(username, profile, repos)


def render_telemetry_svg(data: dict[str, Any], theme: str = "dark") -> str:
    if theme not in THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    t = THEMES[theme]
    username = _xml(data["username"])
    status = _xml(data["status"])
    source_note = _xml(data["source_note"])
    status_color = t["accent_secondary"] if data["status"] == "LIVE" else t["accent_primary"]

    kpis = [
        ("PUBLIC REPOS", data["public_repos"], t["text_primary"],
         '<path d="M4 3h8v12l-4-2.6L4 15V3z"/>'),
        ("TOTAL STARS", data["total_stars"], t["accent_primary"],
         '<polygon points="8,1.5 10,5.8 14.7,6.3 11.2,9.4 12.2,14 8,11.6 3.8,14 4.8,9.4 1.3,6.3 6,5.8"/>'),
        ("DATA & BI REPOS", data["data_bi_repos"], t["accent_secondary"],
         '<ellipse cx="8" cy="3.5" rx="5.8" ry="2.2"/><path d="M2.2 3.5v4.3c0 1.2 2.6 2.2 5.8 2.2s5.8-1 5.8-2.2V3.5"/><path d="M2.2 7.8v4.3c0 1.2 2.6 2.2 5.8 2.2s5.8-1 5.8-2.2V7.8"/>'),
        ("LATEST ACTIVITY", data["latest_activity"], t["text_primary"],
         '<circle cx="8" cy="8" r="6"/><polyline points="8,4.6 8,8 10.6,9.6"/>'),
    ]

    kpi_svg_parts: list[str] = []
    card_w = 198
    gap = 14
    start_x = 33
    for idx, (label, val, val_color, icon_path) in enumerate(kpis):
        x = start_x + idx * (card_w + gap)
        val_size = "18" if len(str(val)) > 8 else "24"
        val_y = "116" if val_size == "18" else "118"
        kpi_svg_parts.append(
            f'<rect x="{x}" y="68" width="{card_w}" height="68" rx="10" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<g transform="translate({x + 14},79)" fill="none" stroke="{t["accent_primary"] if idx % 2 == 1 else t["accent_secondary"]}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{icon_path}</g>'
            f'<text x="{x + 36}" y="91" fill="{t["text_secondary"]}" font-family="\'JetBrains Mono\', \'Fira Code\', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" font-weight="600" letter-spacing="0.6">{_xml(label)}</text>'
            f'<text x="{x + 14}" y="{val_y}" fill="{val_color}" font-family="\'Segoe UI\', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif" font-size="{val_size}" font-weight="700">{_xml(val)}</text>'
        )

    bar_x = 33
    bar_y = 156
    bar_w = 834
    bar_h = 10
    languages = data.get("languages") or []
    bar_parts: list[str] = [
        f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t["bar_track"]}"/>'
    ]
    legend_parts: list[str] = []

    if languages:
        cur_x = float(bar_x)
        clip_id = f"langBarClip-{theme}"
        seg_parts: list[str] = []
        for idx, lang in enumerate(languages):
            w = (float(lang["pct"]) / 100.0) * bar_w
            if idx == len(languages) - 1:
                w = max(0.0, (bar_x + bar_w) - cur_x)
            seg_parts.append(
                f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" fill="{_xml(lang["color"])}"/>'
            )
            cur_x += w
        bar_parts.append(
            f'<clipPath id="{clip_id}"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>'
            f'<g clip-path="url(#{clip_id})">{"".join(seg_parts)}</g>'
        )
        lx = bar_x
        for lang in languages:
            lname = _xml(lang["name"])
            lpct = f'{float(lang["pct"]):.1f}%'
            lcolor = _xml(lang["color"])
            legend_parts.append(
                f'<circle cx="{lx + 5}" cy="182" r="4" fill="{lcolor}"/>'
                f'<text x="{lx + 14}" y="186" fill="{t["text_secondary"]}" font-family="\'JetBrains Mono\', \'Fira Code\', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">{lname} {lpct}</text>'
            )
            lx += max(125, len(str(lang["name"])) * 7 + 72)
    else:
        legend_parts.append(
            f'<text x="{bar_x}" y="186" fill="{t["text_secondary"]}" font-family="\'JetBrains Mono\', \'Fira Code\', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">Language share distribution populates automatically on first live sync</text>'
        )

    status_dot_x = 867 - (len(data["status"]) * 7 + 10)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="230" viewBox="0 0 900 230" role="img" aria-labelledby="title desc">
  <title id="title">GitHub Executive KPI Telemetry — {username}</title>
  <desc id="desc">Self-hosted {theme}-mode telemetry card summarizing public repositories, stars, Data and BI repo count, latest activity, and primary language share.</desc>
  <rect x="0.75" y="0.75" width="898.5" height="228.5" rx="14" ry="14" fill="{t['canvas']}" stroke="{t['border']}" stroke-width="1.5"/>
  <rect x="1" y="1" width="898" height="3" rx="1.5" fill="{t['accent_primary']}"/>

  <g transform="translate(33,24)" fill="none" stroke="{t['accent_primary']}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <rect x="2" y="2" width="16" height="16" rx="3"/>
    <line x1="6.5" y1="13.5" x2="6.5" y2="9.5"/>
    <line x1="10" y1="13.5" x2="10" y2="6.5"/>
    <line x1="13.5" y1="13.5" x2="13.5" y2="10.5"/>
  </g>
  <text x="61" y="38" fill="{t['text_primary']}" font-family="'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif" font-size="16" font-weight="700">Executive GitHub Telemetry · @{username}</text>
  <circle cx="{status_dot_x}" cy="33" r="3.5" fill="{status_color}"/>
  <text x="867" y="37" fill="{status_color}" font-family="'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10.5" font-weight="700" text-anchor="end">{status}</text>

  <line x1="33" y1="53" x2="867" y2="53" stroke="{t['border']}" stroke-width="1"/>

  {"".join(kpi_svg_parts)}

  {"".join(bar_parts)}
  {"".join(legend_parts)}

  <line x1="33" y1="199" x2="867" y2="199" stroke="{t['border']}" stroke-width="1"/>
  <text x="33" y="216" fill="{t['text_secondary']}" font-family="'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10">{source_note}</text>
  <text x="867" y="216" fill="{t['text_secondary']}" font-family="'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="10" text-anchor="end">Python stdlib · Zero external servers</text>
</svg>
"""


def _assert_camo_safe(svg_text: str) -> None:
    lower = svg_text.lower()
    for banned in ("<script", "<foreignobject", "@import", "javascript:", "href=\"http", "xlink:href=\"http"):
        assert banned not in lower, f"Camo-unsafe token detected: {banned}"
    root = ET.fromstring(svg_text)
    assert root.tag.endswith("svg"), "Root element must be <svg>"


def run_self_tests() -> None:
    sample_profile = {"public_repos": 12}
    sample_repos = [
        {
            "name": "nyc-coffee-shop-bi-platform",
            "description": "Power BI & DuckDB <sales> & 'retail' ETL",
            "language": "Python",
            "stargazers_count": 7,
            "fork": False,
            "topics": ["power-bi", "sql-server", "duckdb"],
            "pushed_at": "2026-12-20T10:15:00Z",
        },
        {
            "name": "sql-star-schema-lab",
            "description": "Warehouse modeling",
            "language": "SQL",
            "stargazers_count": 3,
            "fork": False,
            "topics": ["star-schema"],
            "pushed_at": "2026-12-25T18:00:00Z",
        },
        {
            "name": "cpp-algorithms",
            "description": "Problem solving",
            "language": "C++",
            "stargazers_count": 2,
            "fork": False,
            "topics": [],
            "pushed_at": "2026-10-01T09:00:00Z",
        },
        {
            "name": "forked-demo",
            "description": "Should be ignored",
            "language": "Python",
            "stargazers_count": 999,
            "fork": True,
            "topics": ["python"],
            "pushed_at": "2026-12-26T23:59:59Z",
        },
    ]
    data = aggregate_telemetry("test<user>&\"1", sample_profile, sample_repos, generated_at="2026-12-26 UTC")
    assert data["public_repos"] == "12"
    assert data["total_stars"] == "12", f"Expected 12 excluding fork, got {data['total_stars']}"
    assert data["data_bi_repos"] == "2", f"Expected 2 Data/BI repos, got {data['data_bi_repos']}"
    assert data["latest_activity"] == "2026-12-25"
    total_pct = round(sum(float(x["pct"]) for x in data["languages"]), 1)
    assert total_pct == 100.0, f"Language percentages must sum to 100.0, got {total_pct}"

    for theme in ("dark", "light"):
        svg = render_telemetry_svg(data, theme=theme)
        _assert_camo_safe(svg)
        assert "test&lt;user&gt;&amp;&quot;1" in svg

    empty = aggregate_telemetry("empty-user", {"public_repos": 0}, [], generated_at="2026-12-26 UTC")
    assert empty["total_stars"] == "0"
    assert empty["latest_activity"] == "N/A"
    assert empty["languages"] == []
    for theme in ("dark", "light"):
        _assert_camo_safe(render_telemetry_svg(empty, theme=theme))
        _assert_camo_safe(render_telemetry_svg(build_offline_seed("mazen3499"), theme=theme))

    print("build_telemetry self-tests passed (aggregation, forks, escaping, empty-state, dark/light XML & Camo safety).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build dual-theme GitHub telemetry SVG cards.")
    parser.add_argument("--user", default=os.environ.get("GITHUB_USER", "mazen3499"))
    parser.add_argument("--out-dir", default="assets")
    parser.add_argument("--offline-seed", action="store_true", help="Emit honest Day-0 pending-sync SVGs.")
    parser.add_argument("--test", action="store_true", help="Run built-in unit tests and exit.")
    args = parser.parse_args()

    if args.test:
        run_self_tests()
        return 0

    if args.offline_seed:
        data = build_offline_seed(args.user)
    else:
        token = os.environ.get("GITHUB_TOKEN") or None
        try:
            data = fetch_github_telemetry(args.user, token=token)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            print(f"ERROR: failed to fetch GitHub telemetry for {args.user}: {exc}", file=sys.stderr)
            return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        svg = render_telemetry_svg(data, theme=theme)
        _assert_camo_safe(svg)
        target = out_dir / f"telemetry-card-{theme}.svg"
        target.write_text(svg, encoding="utf-8", newline="\n")
        print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
