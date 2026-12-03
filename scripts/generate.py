#!/usr/bin/env python3
"""Build assets/activity.svg and assets/languages.svg from the GitHub GraphQL API.

Only aggregate numbers are written. Repository and organization names are never
saved or printed, because the profile repo and its Action logs are public.
Standard library only.
"""
import json
import os
import sys
import time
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

VIEWER_QUERY = """
query { viewer { id } }"""

CALENDAR_QUERY = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}"""

CHUNK_DAYS = 30

REPO_QUERY = """
query($cursor: String) {
  viewer {
    repositories(first: 25, after: $cursor, isFork: false,
                 affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER],
                 ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id
        pushedAt
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } }
      }
    }
  }
}"""

HISTORY_QUERY = """
query($ids: [ID!]!, $author: ID!, $since: GitTimestamp!) {
  nodes(ids: $ids) {
    ... on Repository {
      id
      defaultBranchRef { target { ... on Commit { history(author: {id: $author}, since: $since) { totalCount } } } }
    }
  }
}"""

BATCH = 5


class ApiError(Exception):
    pass


def describe(errors):
    """Classify errors without echoing messages, which can contain private names."""
    kinds = set()
    for error in errors:
        message = error.get("message", "").lower()
        if error.get("type"):
            kinds.add(error["type"])
        elif "something went wrong" in message or "timeout" in message or "timedout" in message:
            kinds.add("TIMEOUT")
        elif "doesn't exist on type" in message or "argument" in message or "variable" in message:
            kinds.add("BAD_QUERY")
        elif "saml" in message:
            kinds.add("SAML")
        elif "personal access token" in message or "forbids access" in message:
            kinds.add("ORG_TOKEN_POLICY")
        else:
            kinds.add("UNKNOWN")
    return ", ".join(sorted(kinds))


def graphql(token, stage, query, variables, attempts=3):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-readme"},
    )
    reason = "UNKNOWN"
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.load(response)
        except urllib.error.HTTPError as err:
            if err.code in (401, 403):
                raise ApiError(f"{stage}: HTTP {err.code}. Check the ACTIVITY_TOKEN secret or rate limits.")
            reason = f"HTTP {err.code}"
        except (urllib.error.URLError, TimeoutError):
            reason = "network error"
        else:
            errors = body.get("errors", [])
            data = body.get("data")
            if data and any(value is not None for value in data.values()):
                if errors:
                    print(f"warning: {stage}: partial data ({describe(errors)})")
                return data
            reason = describe(errors)
        if attempt + 1 < attempts:
            time.sleep(2 ** attempt)
    raise ApiError(f"{stage}: failed ({reason})")


def fetch_calendar(token, first, last):
    """Daily counts from first to last, in short windows that shrink on failure."""
    counts = {}

    def window(start, end):
        variables = {"from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"}
        try:
            data = graphql(token, f"calendar {start} to {end}", CALENDAR_QUERY, variables, attempts=2)
        except ApiError as err:
            if start == end or "HTTP 40" in str(err):
                raise
            print(f"warning: {err}; retrying in smaller windows")
            middle = start + (end - start) // 2
            window(start, middle)
            window(middle + timedelta(days=1), end)
            return
        weeks = data["viewer"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        for week in weeks:
            for day in week["contributionDays"]:
                if str(start) <= day["date"] <= str(end):
                    counts[day["date"]] = day["contributionCount"]

    start = first
    while start <= last:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), last)
        window(start, end)
        start = end + timedelta(days=1)
    return sorted(counts.items())


def fetch_repos(token, author, since):
    """List repositories first, then count authored commits in small batches."""
    repos, cursor = [], None
    while True:
        page = graphql(token, "repository list", REPO_QUERY, {"cursor": cursor})["viewer"]["repositories"]
        repos += [r for r in page["nodes"] if r]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    # Repos with no push inside the window cannot hold recent commits.
    cutoff = since[:10]
    active = {r["id"]: r for r in repos if (r.get("pushedAt") or "")[:10] >= cutoff}
    skipped = 0

    def count(ids):
        nonlocal skipped
        try:
            data = graphql(token, "commit counts", HISTORY_QUERY,
                           {"ids": ids, "author": author, "since": since},
                           attempts=2)
        except ApiError as err:
            if len(ids) == 1:
                skipped += 1
                print(f"warning: {err}")
            else:
                for repo_id in ids:
                    count([repo_id])
            return
        for node in data["nodes"]:
            if node and node.get("id") in active:
                active[node["id"]]["defaultBranchRef"] = node.get("defaultBranchRef")

    ids = list(active)
    for start in range(0, len(ids), BATCH):
        count(ids[start:start + BATCH])
    print(f"scanned {len(repos)} repositories, {len(active)} active, {skipped} skipped")
    return list(active.values())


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
    since = (now - timedelta(days=LANGUAGE_DAYS - 1)).isoformat()
    try:
        author = graphql(token, "user lookup", VIEWER_QUERY, {})["viewer"]["id"]
        days = fetch_calendar(token, (now - timedelta(days=LANGUAGE_DAYS - 1)).date(), now.date())
        repos = fetch_repos(token, author, since)
    except ApiError as err:
        sys.exit(str(err))

    OUT.mkdir(exist_ok=True)
    (OUT / "activity.svg").write_text(activity_svg(days[-ACTIVITY_DAYS:], sum(count for _, count in days)))
    (OUT / "languages.svg").write_text(languages_svg(language_shares(repos)))
    print("done")


if __name__ == "__main__":
    main()