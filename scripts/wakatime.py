#!/usr/bin/env python3
"""Write WakaTime language stats into README.md between the waka markers.

Needs a WakaTime OAuth token (https://wakatime.com/oauth) in WAKATIME_TOKEN.
Only language names and times are written. Standard library only.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://wakatime.com/api/v1/users/current/stats/last_30_days"
README = Path("README.md")
MARKERS = re.compile(r"(<!--START_SECTION:waka-->).*?(<!--END_SECTION:waka-->)", re.S)
TOP = 8
BAR = 25


def fetch(token):
    request = urllib.request.Request(
        URL, headers={"Authorization": f"Bearer {token}", "User-Agent": "profile-readme"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.load(response)["data"]
        except urllib.error.HTTPError as err:
            reason = err.read().decode(errors="replace")[:300]
            sys.exit(f"WakaTime returned HTTP {err.code}: {reason}")
        # WakaTime may still be calculating the stats on the first request.
        if data.get("languages") or data.get("is_up_to_date"):
            return data
        if attempt < 3:
            time.sleep(30)
    return data


def render(data):
    languages = (data.get("languages") or [])[:TOP]
    if not languages:
        return "No coding time tracked yet."
    lines = [f"Total: {data.get('human_readable_total', 'n/a')}", ""]
    for item in languages:
        filled = round(item["percent"] / 100 * BAR)
        lines.append(f"{item['name'][:16]:<16} {item['text']:<18} "
                     f"{'█' * filled}{'░' * (BAR - filled)} {item['percent']:6.2f} %")
    return "\n".join(lines)


def update(readme, block):
    if not MARKERS.search(readme):
        sys.exit("README.md is missing the waka section markers.")
    return MARKERS.sub(lambda m: f"{m[1]}\n```text\n{block}\n```\n{m[2]}", readme, count=1)


def main():
    token = os.environ.get("WAKATIME_TOKEN", "").strip()
    if not token:
        sys.exit("WAKATIME_TOKEN is not set.")
    README.write_text(update(README.read_text(encoding="utf-8"), render(fetch(token))), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()