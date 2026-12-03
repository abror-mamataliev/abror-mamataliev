#!/usr/bin/env python3
"""Build assets/activity.svg and assets/languages.svg from the GitHub GraphQL API.

Only aggregate numbers are written. Repository and organization names are never
saved or printed, because the profile repo and its Action logs are public.
Standard library only.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ACTIVITY_DAYS = 90
LANGUAGE_DAYS = 365
TOP_LANGUAGES = 8
EXCLUDE = {"HTML", "CSS", "Jupyter Notebook"}  # edit to taste
OUT = Path("assets")
BG, FG, MUTED, ACCENT = "#0d1117", "#e6edf3", "#8b949e", "#39d353"

CALENDAR_QUERY = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    id
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}"""

REPO_QUERY = """
query($id: ID!, $since: GitTimestamp!, $cursor: String) {
  viewer {
    repositories(first: 25, after: $cursor, isFork: false,
                 affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER],
                 ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
      pageInfo { hasNextPage endCursor }
      nodes {
        defaultBranchRef { target { ... on Commit { history(author: {id: $id}, since: $since) { totalCount } } } }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
    }
  }
}"""


def graphql(token, query, variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-readme"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.load(response)
    except urllib.error.HTTPError as err:
        sys.exit(f"GitHub API returned HTTP {err.code}. Check the ACTIVITY_TOKEN secret.")
    errors = body.get("errors", [])
    if errors:
        # Print error types only: messages can contain organization names.
        kinds = sorted({e.get("type", "UNKNOWN") for e in errors})
        print(f"warning: {len(errors)} API error(s): {', '.join(kinds)}")
    if not body.get("data") or not body["data"].get("viewer"):
        sys.exit("No data returned. Check the token scopes.")
    return body["data"]["viewer"]


def svg(width, height, title, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI,Helvetica,Arial,sans-serif">'
        f'<rect width="100%" height="100%" rx="8" fill="{BG}"/>'
        f'<text x="24" y="32" fill="{FG}" font-size="16" font-weight="600">{escape(title)}</text>'
        f"{body}</svg>\n"
    )


def activity_svg(days, year_total):
    width, height, left, right, top, bottom = 850, 260, 48, 826, 70, 220
    peak = max([c for _, c in days] + [1])
    step = (right - left) / max(len(days) - 1, 1)
    points = [(left + i * step, bottom - c / peak * (bottom - top)) for i, (_, c) in enumerate(days)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    body = f'<text x="24" y="52" fill="{MUTED}" font-size="12">{year_total} contributions in the past year</text>'
    for fraction in (0, 0.5, 1):
        y = bottom - fraction * (bottom - top)
        body += (f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="#21262d"/>'
                 f'<text x="{left - 8}" y="{y + 4}" fill="{MUTED}" font-size="11" text-anchor="end">{round(peak * fraction)}</text>')
    body += (f'<polygon points="{left},{bottom} {line} {points[-1][0]:.1f},{bottom}" fill="{ACCENT}" opacity="0.18"/>'
             f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2" stroke-linejoin="round"/>'
             f'<text x="{left}" y="242" fill="{MUTED}" font-size="11">{days[0][0]}</text>'
             f'<text x="{right}" y="242" fill="{MUTED}" font-size="11" text-anchor="end">{days[-1][0]}</text>')
    return svg(width, height, f"Activity, last {len(days)} days", body)


def language_shares(repos):
    """Split each repo's authored commits across its languages by byte share."""
    scores, colors = defaultdict(float), {}
    for repo in repos:
        if not repo:
            continue
        target = (repo.get("defaultBranchRef") or {}).get("target") or {}
        commits = (target.get("history") or {}).get("totalCount", 0)
        edges = [e for e in (repo.get("languages") or {}).get("edges", []) if e["node"]["name"] not in EXCLUDE]
        size = sum(e["size"] for e in edges)
        if not commits or not size:
            continue
        for edge in edges:
            name = edge["node"]["name"]
            scores[name] += commits * edge["size"] / size
            colors[name] = edge["node"]["color"] or MUTED
    total = sum(scores.values())
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])[:TOP_LANGUAGES]
    return [(name, 100 * value / total, colors[name]) for name, value in ranked]


def languages_svg(shares):
    body = ""
    if not shares:
        body = f'<text x="24" y="66" fill="{MUTED}" font-size="12">No commits found yet</text>'
    for i, (name, percent, color) in enumerate(shares):
        y = 60 + i * 28
        body += (f'<text x="24" y="{y + 9}" fill="{FG}" font-size="12">{escape(name)}</text>'
                 f'<rect x="150" y="{y}" width="200" height="10" rx="5" fill="#21262d"/>'
                 f'<rect x="150" y="{y}" width="{max(2 * percent, 2):.1f}" height="10" rx="5" fill="{escape(color)}"/>'
                 f'<text x="396" y="{y + 9}" fill="{MUTED}" font-size="12" text-anchor="end">{percent:.1f}%</text>')
    return svg(420, 70 + 28 * max(len(shares), 1), "Languages I commit in (1 year)", body)


def main():
    token = os.environ.get("ACTIVITY_TOKEN")
    if not token:
        sys.exit("ACTIVITY_TOKEN is not set.")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    year_ago = now - timedelta(days=LANGUAGE_DAYS - 1)
    viewer = graphql(token, CALENDAR_QUERY, {"from": year_ago.isoformat(), "to": now.isoformat()})
    calendar = viewer["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in calendar["weeks"] for d in w["contributionDays"]]

    repos, cursor = [], None
    while True:
        page = graphql(token, REPO_QUERY, {"id": viewer["id"], "since": year_ago.isoformat(), "cursor": cursor})["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    OUT.mkdir(exist_ok=True)
    (OUT / "activity.svg").write_text(activity_svg(days[-ACTIVITY_DAYS:], calendar["totalContributions"]))
    (OUT / "languages.svg").write_text(languages_svg(language_shares(repos)))
    print(f"done: scanned {len(repos)} repositories")


if __name__ == "__main__":
    main()
