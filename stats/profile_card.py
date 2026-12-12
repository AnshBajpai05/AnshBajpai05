"""The profile's main stats card: public work plus private work in the organizations.

Public numbers come from the GitHub API (works with the workflow's built-in
token). Private organization work comes from the totals each organization
publishes in its public `.github` repo (stats/<login>.json, numbers only), so
this repo holds no token that can see private code.

The rank uses github-readme-stats' formula (MIT licence, same weights and
medians as calculateRank), fed with every number above, so it is the rank that
card would give if it could see the private work.

    USER   login (default: owner of this repo)
    ORGS   organizations whose totals to add, comma-separated
"""

from __future__ import annotations

import html
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
OUT = Path(__file__).parent / "profile.svg"
BG, BORDER, TITLE, TEXT, ICON, RING = "#151515", "#e4e2e2", "#ffffff", "#9f9f9f", "#79ff97", "#79ff97"


def get(url: str):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats-card"}
    if url.startswith(API) and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as err:
            if err.code in (403, 429) and attempt < 2:
                time.sleep(30)
                continue
            raise SystemExit(f"stats: HTTP {err.code}; card left as it was")
        except (urllib.error.URLError, TimeoutError):
            if attempt < 2:
                time.sleep(5)
                continue
            raise SystemExit("stats: network error; card left as it was")


def search(kind: str, query: str) -> int:
    time.sleep(2.5 if os.environ.get("GITHUB_TOKEN") else 7)  # search rate limits
    return int(get(f"{API}/search/{kind}?q={urllib.parse.quote(query)}&per_page=1")["total_count"])


def public(user: str, orgs: list[str]) -> dict:
    """Public work outside the listed organizations (theirs comes from their totals)."""
    outside = " ".join(f"-org:{o}" for o in orgs) + " is:public"
    stars, page = 0, 1
    while True:  # same as github-readme-stats: every repo the user owns
        repos = get(f"{API}/users/{user}/repos?type=owner&per_page=100&page={page}")
        stars += sum(r["stargazers_count"] for r in repos)
        if len(repos) < 100:
            break
        page += 1
    profile = get(f"{API}/users/{user}")
    return {
        "name": profile.get("name") or user,
        "followers": profile["followers"],
        "stars": stars,
        "commits": search("commits", f"author:{user} {outside}"),
        "prs": search("issues", f"author:{user} type:pr {outside}"),
        "prs_merged": search("issues", f"author:{user} type:pr is:merged {outside}"),
        "reviews": search("issues", f"reviewed-by:{user} -author:{user} type:pr {outside}"),
        "issues": search("issues", f"author:{user} type:issue {outside}"),
    }


def rank(commits: int, prs: int, issues: int, reviews: int, stars: int, followers: int) -> tuple[str, float]:
    """github-readme-stats calculateRank with include_all_commits=true."""
    expo = lambda x: 1 - 2 ** -x  # noqa: E731
    lognorm = lambda x: x / (1 + x)  # noqa: E731
    score = (
        2 * expo(commits / 1000) + 3 * expo(prs / 50) + 1 * expo(issues / 25)
        + 1 * expo(reviews / 2) + 4 * lognorm(stars / 50) + 1 * lognorm(followers / 10)
    ) / 12
    percentile = (1 - score) * 100
    for limit, level in zip((1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100), ("S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C")):
        if percentile <= limit:
            return level, percentile
    return "C", percentile


def svg(name: str, rows: list[tuple[str, int]], level: str, percentile: float, orgs: list[str]) -> str:
    width, top, step = 495, 82, 25
    height = max(top + step * len(rows) + 30, 195)
    lines = "\n".join(
        f'<g transform="translate(25,{top + i * step})"><circle cx="6" cy="-5" r="4" fill="{ICON}"/>'
        f'<text x="22" y="0" class="stat">{html.escape(label)}:</text>'
        f'<text x="230" y="0" class="stat value">{value:,}</text></g>'
        for i, (label, value) in enumerate(rows)
    )
    radius = 40
    circumference = 2 * math.pi * radius
    offset = circumference * percentile / 100  # ring filled to 100 - percentile, as on github-readme-stats
    cx, cy = width - 90, top + (step * len(rows)) / 2 - 12
    note = "Private work in " + " and ".join(orgs) + " included"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(name)}'s GitHub stats, rank {level}">
<style>
.title {{ font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE}; }}
.note {{ font: 400 12px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TEXT}; }}
.stat {{ font: 600 14px 'Segoe UI', Ubuntu, 'Helvetica Neue', Sans-Serif; fill: {TEXT}; }}
.value {{ fill: {TITLE}; }}
.level {{ font: 800 24px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE}; }}
.pct {{ font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TEXT}; }}
</style>
<rect x="0.5" y="0.5" rx="4.5" width="{width - 1}" height="{height - 1}" fill="{BG}" stroke="{BORDER}"/>
<text x="25" y="35" class="title">{html.escape(name)}'s GitHub Stats</text>
<text x="25" y="55" class="note">{html.escape(note)}</text>
{lines}
<g transform="translate({cx:.1f},{cy:.1f})">
  <circle r="{radius}" fill="none" stroke="{RING}" stroke-opacity="0.2" stroke-width="6"/>
  <circle r="{radius}" fill="none" stroke="{RING}" stroke-width="6" stroke-linecap="round"
          stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{offset:.2f}" transform="rotate(-90)"/>
  <text y="2" class="level" text-anchor="middle" dominant-baseline="central">{level}</text>
  <text y="{radius + 20}" class="pct" text-anchor="middle">top {percentile:.0f}%</text>
</g>
</svg>
"""


def main() -> int:
    user = os.environ.get("USER_LOGIN") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "AnshBajpai05"
    orgs = [o.strip() for o in os.environ.get("ORGS", "").split(",") if o.strip()]
    mine = public(user, orgs)
    total = {k: mine[k] for k in ("commits", "prs", "prs_merged", "reviews", "issues")}
    for org in orgs:
        theirs = get(f"https://raw.githubusercontent.com/{org}/.github/main/stats/{user}.json")
        for key in total:
            total[key] += int(theirs.get(key, 0))
    level, percentile = rank(total["commits"], total["prs"], total["issues"], total["reviews"], mine["stars"], mine["followers"])
    rows = [
        ("Total stars earned", mine["stars"]),
        ("Total commits", total["commits"]),
        ("Pull requests opened", total["prs"]),
        ("Pull requests merged", total["prs_merged"]),
        ("Pull requests reviewed", total["reviews"]),
        ("Issues opened", total["issues"]),
    ]
    rows = [r for r in rows if r[1] > 0]
    OUT.write_text(svg(mine["name"], rows, level, percentile, orgs), encoding="utf-8")
    print(f"stats: {', '.join(f'{label.lower()} {value}' for label, value in rows)}; followers {mine['followers']}; rank {level} (top {percentile:.0f}%)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
