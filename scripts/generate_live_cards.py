#!/usr/bin/env python3
"""Generate Live SDE Snapshot and LeetCode Progress SVG cards.

Zero third-party dependencies — uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import pathlib
import sys
import urllib.error
import urllib.request


GITHUB_USER = os.environ.get("GITHUB_USERNAME", "strikerAmish")
LEETCODE_USER = os.environ.get("LEETCODE_USERNAME", "strikeramish")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

DISPLAY_NAME = "Ravi Amish"
INTERN_LABEL = "Negentro AI (Founder's Office)"
STACK = ["Python", "C++", "FastAPI", "AWS"]


def _http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: dict | None = None, timeout: int = 20):
    hdrs = {"User-Agent": f"{GITHUB_USER}-profile-cards/1.0"}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_stats(username: str, token: str = "") -> dict:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    user = _http_json(f"https://api.github.com/users/{username}", headers=headers)
    repos = _http_json(
        f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed&direction=desc",
        headers=headers,
    )

    owned = [r for r in repos if not r.get("fork")]
    latest_repo = owned[0]["name"] if owned else username

    lang_counts: dict[str, int] = {}
    for r in owned:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    top_langs = [k for k, _ in sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    if not top_langs:
        top_langs = ["Python", "C++", "TypeScript"]

    return {
        "public_repos": int(user.get("public_repos", len(owned))),
        "latest_repo": latest_repo,
        "langs": top_langs,
    }


def fetch_leetcode_stats(username: str) -> dict:
    query = """
    query getUserProfile($username: String!) {
      allQuestionsCount {
        difficulty
        count
      }
      matchedUser(username: $username) {
        profile {
          ranking
        }
        submitStatsGlobal {
          acSubmissionNum {
            difficulty
            count
          }
        }
        userCalendar {
          streak
          totalActiveDays
        }
      }
    }
    """
    defaults = {
        "synced": False,
        "solved": 0,
        "easy": 0,
        "medium": 0,
        "hard": 0,
        "easy_total": 983,
        "medium_total": 2168,
        "hard_total": 1006,
        "streak": 0,
        "active_days": 0,
        "ranking": 0,
    }
    try:
        resp = _http_json(
            "https://leetcode.com/graphql",
            method="POST",
            headers={
                "Referer": f"https://leetcode.com/u/{username}/",
                "Origin": "https://leetcode.com",
            },
            body={"query": query, "variables": {"username": username}},
            timeout=20,
        )
        data = resp.get("data") or {}
        totals = {
            item["difficulty"]: int(item["count"])
            for item in (data.get("allQuestionsCount") or [])
        }
        matched = data.get("matchedUser") or {}
        ac = {
            item["difficulty"]: int(item["count"])
            for item in ((matched.get("submitStatsGlobal") or {}).get("acSubmissionNum") or [])
        }
        cal = matched.get("userCalendar") or {}
        profile = matched.get("profile") or {}
        return {
            "synced": bool(matched),
            "solved": ac.get("All", 0),
            "easy": ac.get("Easy", 0),
            "medium": ac.get("Medium", 0),
            "hard": ac.get("Hard", 0),
            "easy_total": totals.get("Easy", defaults["easy_total"]),
            "medium_total": totals.get("Medium", defaults["medium_total"]),
            "hard_total": totals.get("Hard", defaults["hard_total"]),
            "streak": int(cal.get("streak") or 0),
            "active_days": int(cal.get("totalActiveDays") or 0),
            "ranking": int(profile.get("ranking") or 0),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"WARN: LeetCode fetch failed ({exc}); using fallback defaults.", file=sys.stderr)
        return defaults


def fmt_utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y · %H:%M UTC")


def fmt_rank(ranking: int, solved: int) -> str:
    if solved <= 0 or ranking <= 0:
        return "Starting"
    if ranking >= 1_000_000:
        return f"#{ranking / 1_000_000:.1f}M"
    if ranking >= 1_000:
        return f"#{ranking / 1_000:.0f}k"
    return f"#{ranking}"


def render_sde_snapshot(gh: dict, lc: dict, timestamp: str) -> str:
    name_json = html.escape(json.dumps(DISPLAY_NAME))
    intern_json = html.escape(json.dumps(INTERN_LABEL))
    stack_json = html.escape(json.dumps(STACK, separators=(",", " ")))
    latest_json = html.escape(json.dumps(gh["latest_repo"]))
    langs_json = html.escape(json.dumps(gh["langs"]))
    repos_num = gh["public_repos"]
    lc_num = lc["solved"]
    ts_esc = html.escape(timestamp)
    cursor_x = int(24 + 10 + (4 + len(timestamp)) * 7.6 + 8)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="560" height="278" viewBox="0 0 560 278" role="img" aria-label="Live SDE Snapshot for {html.escape(DISPLAY_NAME)}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b0e14"/>
      <stop offset="100%" stop-color="#0d111a"/>
    </linearGradient>
    <style>
      .mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace; }}
      .title {{ font-size: 12px; fill: #9ca3af; letter-spacing: 0.2px; }}
      .synced {{ font-size: 10.5px; font-weight: 700; fill: #34d399; letter-spacing: 0.8px; }}
      .prompt {{ font-size: 13.5px; fill: #f43f5e; font-weight: 600; }}
      .cmd {{ font-size: 13.5px; fill: #e5e7eb; }}
      .brace {{ font-size: 13.5px; fill: #94a3b8; }}
      .key {{ font-size: 13.5px; fill: #79c0ff; }}
      .str {{ font-size: 13.5px; fill: #7ee787; }}
      .num {{ font-size: 13.5px; fill: #d2a8ff; }}
      .comment {{ font-size: 12px; fill: #64748b; }}
      @keyframes blink {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0.12; }}
      }}
      .cursor {{ animation: blink 1.1s steps(1, end) infinite; }}
    </style>
  </defs>

  <rect x="0.75" y="0.75" width="558.5" height="276.5" rx="12" fill="url(#bg)" stroke="#262c3d" stroke-width="1.5"/>
  <!-- Title bar -->
  <path d="M 1 12.75 Q 1 1 12.75 1 L 547.25 1 Q 559 1 559 12.75 L 559 40 L 1 40 Z" fill="#141925"/>
  <line x1="1" y1="40" x2="559" y2="40" stroke="#23293a" stroke-width="1"/>

  <!-- Window dots -->
  <circle cx="24" cy="20.5" r="5.5" fill="#ff5f56"/>
  <circle cx="42" cy="20.5" r="5.5" fill="#ffbd2e"/>
  <circle cx="60" cy="20.5" r="5.5" fill="#27c93f"/>

  <text x="280" y="24.5" text-anchor="middle" class="mono title">sde-status --live</text>

  <!-- Synced pill -->
  <circle cx="483" cy="20.5" r="3.5" fill="#34d399"/>
  <text x="492" y="24" class="mono synced">SYNCED</text>

  <!-- Terminal body -->
  <text x="24" y="70" class="mono"><tspan class="prompt">$</tspan><tspan class="cmd"> whoami --sde</tspan></text>
  <text x="24" y="94" class="mono brace">{{</text>

  <text x="42" y="118" class="mono"><tspan class="key">"name"</tspan><tspan class="brace">: </tspan><tspan class="str">{name_json}</tspan><tspan class="brace">,</tspan></text>
  <text x="42" y="142" class="mono"><tspan class="key">"intern"</tspan><tspan class="brace">: </tspan><tspan class="str">{intern_json}</tspan><tspan class="brace">,</tspan></text>
  <text x="42" y="166" class="mono"><tspan class="key">"stack"</tspan><tspan class="brace">: </tspan><tspan class="str">{stack_json}</tspan><tspan class="brace">,</tspan></text>
  <text x="42" y="190" class="mono"><tspan class="key">"repos"</tspan><tspan class="brace">: </tspan><tspan class="num">{repos_num}</tspan><tspan class="brace">, </tspan><tspan class="key">"leetcode"</tspan><tspan class="brace">: </tspan><tspan class="num">{lc_num}</tspan><tspan class="brace">,</tspan></text>
  <text x="42" y="214" class="mono"><tspan class="key">"latest_repo"</tspan><tspan class="brace">: </tspan><tspan class="str">{latest_json}</tspan><tspan class="brace">,</tspan></text>
  <text x="42" y="238" class="mono"><tspan class="key">"langs"</tspan><tspan class="brace">: </tspan><tspan class="str">{langs_json}</tspan></text>

  <text x="24" y="261" class="mono"><tspan class="brace">}}</tspan><tspan class="comment">  # {ts_esc}</tspan></text>
  <rect x="{cursor_x}" y="248" width="8" height="15" rx="1.5" fill="#58a6ff" class="cursor"/>
</svg>
"""


def render_leetcode_card(lc: dict, timestamp: str) -> str:
    total_all = max(1, lc["easy_total"] + lc["medium_total"] + lc["hard_total"])
    solved = lc["solved"]
    pct = solved / total_all

    r = 46.0
    circ = 2.0 * math.pi * r
    # Show a subtle minimum arc so the ring looks alive even at 0 solved
    dash_len = max(18.0, circ * min(1.0, pct))
    dash_gap = max(0.0, circ - dash_len)

    bar_w = 292.0

    def bar_fill(val: int, tot: int) -> float:
        if val <= 0 or tot <= 0:
            return 0.0
        return max(4.0, bar_w * min(1.0, val / tot))

    easy_w = bar_fill(lc["easy"], lc["easy_total"])
    med_w = bar_fill(lc["medium"], lc["medium_total"])
    hard_w = bar_fill(lc["hard"], lc["hard_total"])

    rank_str = html.escape(fmt_rank(lc["ranking"], solved))
    ts_esc = html.escape(timestamp)
    badge_text = "SYNCED" if lc["synced"] else "LIVE"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="560" height="270" viewBox="0 0 560 270" role="img" aria-label="LeetCode Progress for {html.escape(LEETCODE_USER)}">
  <defs>
    <linearGradient id="cardBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0b0d1b"/>
      <stop offset="100%" stop-color="#111326"/>
    </linearGradient>
    <linearGradient id="topAccent" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#818cf8"/>
      <stop offset="50%" stop-color="#a78bfa"/>
      <stop offset="100%" stop-color="#60a5fa"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#818cf8"/>
      <stop offset="100%" stop-color="#a78bfa"/>
    </linearGradient>
    <clipPath id="cardClip">
      <rect x="0" y="0" width="560" height="270" rx="14"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace; }}
      .title {{ font-size: 18px; font-weight: 700; fill: #f8fafc; }}
      .badge {{ font-size: 10.5px; font-weight: 700; fill: #cbd5e1; letter-spacing: 0.7px; }}
      .big {{ font-size: 32px; font-weight: 800; fill: #f8fafc; }}
      .sub {{ font-size: 9px; font-weight: 600; fill: #94a3b8; letter-spacing: 0.9px; }}
      .label-easy {{ font-size: 13px; font-weight: 700; fill: #34d399; }}
      .label-med {{ font-size: 13px; font-weight: 700; fill: #fbbf24; }}
      .label-hard {{ font-size: 13px; font-weight: 700; fill: #f87171; }}
      .frac {{ font-size: 12px; fill: #94a3b8; }}
      .frac-bold {{ fill: #e2e8f0; font-weight: 600; }}
      .stat-label {{ font-size: 11px; fill: #94a3b8; }}
      .stat-val {{ font-size: 13px; font-weight: 700; fill: #f1f5f9; }}
      .stat-rank {{ font-size: 13px; font-weight: 700; fill: #60a5fa; }}
      .footer {{ font-size: 10.5px; fill: #64748b; }}
    </style>
  </defs>

  <g clip-path="url(#cardClip)">
    <rect x="0.75" y="0.75" width="558.5" height="268.5" rx="14" fill="url(#cardBg)" stroke="#2b2547" stroke-width="1.5"/>
    <rect x="0" y="0" width="560" height="3.5" fill="url(#topAccent)"/>

    <!-- Header -->
    <text x="28" y="42" class="sans title">LeetCode Progress</text>

    <rect x="444" y="21" width="88" height="26" rx="13" fill="#161b33" stroke="#2c3358" stroke-width="1"/>
    <circle cx="462" cy="34" r="3.5" fill="#34d399"/>
    <text x="472" y="37.5" class="mono badge">{badge_text}</text>

    <!-- Donut Ring -->
    <g transform="translate(106, 122)">
      <circle cx="0" cy="0" r="{r:.1f}" fill="none" stroke="#1e243d" stroke-width="10"/>
      <circle cx="0" cy="0" r="{r:.1f}" fill="none" stroke="url(#ringGrad)" stroke-width="10"
              stroke-linecap="round"
              stroke-dasharray="{dash_len:.2f} {dash_gap:.2f}"
              transform="rotate(-90)"/>
      <text x="0" y="7" text-anchor="middle" class="sans big">{solved}</text>
      <text x="0" y="25" text-anchor="middle" class="mono sub">SOLVED · LIVE</text>
    </g>

    <!-- Difficulty Bars -->
    <g transform="translate(240, 82)">
      <text x="0" y="0" class="sans label-easy">Easy</text>
      <text x="{bar_w:.0f}" y="0" text-anchor="end" class="mono frac"><tspan class="frac-bold">{lc["easy"]}</tspan> / {lc["easy_total"]}</text>
      <rect x="0" y="10" width="{bar_w:.0f}" height="8" rx="4" fill="#1e243d"/>
      {f'<rect x="0" y="10" width="{easy_w:.2f}" height="8" rx="4" fill="#34d399"/>' if easy_w > 0 else ''}

      <text x="0" y="42" class="sans label-med">Medium</text>
      <text x="{bar_w:.0f}" y="42" text-anchor="end" class="mono frac"><tspan class="frac-bold">{lc["medium"]}</tspan> / {lc["medium_total"]}</text>
      <rect x="0" y="52" width="{bar_w:.0f}" height="8" rx="4" fill="#1e243d"/>
      {f'<rect x="0" y="52" width="{med_w:.2f}" height="8" rx="4" fill="#fbbf24"/>' if med_w > 0 else ''}

      <text x="0" y="84" class="sans label-hard">Hard</text>
      <text x="{bar_w:.0f}" y="84" text-anchor="end" class="mono frac"><tspan class="frac-bold">{lc["hard"]}</tspan> / {lc["hard_total"]}</text>
      <rect x="0" y="94" width="{bar_w:.0f}" height="8" rx="4" fill="#1e243d"/>
      {f'<rect x="0" y="94" width="{hard_w:.2f}" height="8" rx="4" fill="#f87171"/>' if hard_w > 0 else ''}
    </g>

    <!-- Bottom Stat Boxes -->
    <g transform="translate(28, 198)">
      <rect x="0" y="0" width="160" height="36" rx="8" fill="#13172b" stroke="#252b4a" stroke-width="1"/>
      <text x="14" y="22" class="sans stat-label">Streak</text>
      <text x="146" y="22" text-anchor="end" class="mono stat-val">{lc["streak"]}d</text>

      <rect x="172" y="0" width="160" height="36" rx="8" fill="#13172b" stroke="#252b4a" stroke-width="1"/>
      <text x="186" y="22" class="sans stat-label">Active</text>
      <text x="318" y="22" text-anchor="end" class="mono stat-val">{lc["active_days"]}d</text>

      <rect x="344" y="0" width="160" height="36" rx="8" fill="#13172b" stroke="#252b4a" stroke-width="1"/>
      <text x="358" y="22" class="sans stat-label">Rank</text>
      <text x="490" y="22" text-anchor="end" class="sans stat-rank">{rank_str}</text>
    </g>

    <!-- Footer -->
    <text x="28" y="255" class="mono footer">Auto-synced every 6h · leetcode.com/u/{html.escape(LEETCODE_USER)}</text>
    <text x="532" y="255" text-anchor="end" class="mono footer">{ts_esc}</text>
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/tmp/stats-cache")
    args = parser.parse_args()

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    gh = fetch_github_stats(GITHUB_USER, GITHUB_TOKEN)
    lc = fetch_leetcode_stats(LEETCODE_USER)
    ts = fmt_utc_now()

    sde_path = out_dir / "sde-snapshot.svg"
    lc_path = out_dir / "leetcode-progress.svg"

    sde_path.write_text(render_sde_snapshot(gh, lc, ts), encoding="utf-8")
    lc_path.write_text(render_leetcode_card(lc, ts), encoding="utf-8")

    print(f"Wrote {sde_path} (repos={gh['public_repos']}, latest={gh['latest_repo']}, langs={gh['langs']})")
    print(f"Wrote {lc_path} (synced={lc['synced']}, solved={lc['solved']}, streak={lc['streak']}d)")


if __name__ == "__main__":
    main()
