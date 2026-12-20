#!/usr/bin/env python3
"""Fetch a public GitHub contribution calendar and write its JSON snapshot."""

import datetime
import json
import os
import re
import sys

import requests
from bs4 import BeautifulSoup


HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "data", "contributions.json")


def fetch_calendar(username):
    url = f"https://github.com/users/{username}/contributions"
    response = requests.get(
        url,
        headers={"User-Agent": "Daulat1249-profile-heatmap"},
        timeout=30,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    tooltips = {
        tooltip.get("for"): tooltip.get_text(" ", strip=True)
        for tooltip in soup.select("tool-tip")
        if tooltip.get("for")
    }

    days = []
    for cell in soup.select("td.ContributionCalendar-day[data-date]"):
        date = cell["data-date"]
        tooltip = tooltips.get(cell.get("id"), "")
        match = re.match(r"(\d+)\s+contribution", tooltip)
        if match:
            count = int(match.group(1))
        elif "No contributions" in tooltip:
            count = 0
        else:
            count = 0
        days.append({"date": date, "count": count})

    if not days:
        raise RuntimeError("GitHub did not return any contribution-calendar days")

    days.sort(key=lambda day: day["date"])
    return days


def streak_stats(days):
    longest_length = 0
    longest_start = None
    longest_end = None
    current_length = 0
    current_start = None
    current_end = None

    run_length = 0
    run_start = None
    for day in days:
        if day["count"] > 0:
            if run_length == 0:
                run_start = day["date"]
            run_length += 1
            current_length = run_length
            current_start = run_start
            current_end = day["date"]
            if run_length >= longest_length:
                longest_length = run_length
                longest_start = run_start
                longest_end = day["date"]
        else:
            run_length = 0
            run_start = None

    if not days or days[-1]["count"] == 0:
        current_length = 0
        current_start = None
        current_end = None

    return (
        {"length": current_length, "start": current_start, "end": current_end},
        {"length": longest_length, "start": longest_start, "end": longest_end},
    )


def build_snapshot(username, days):
    counts = [day["count"] for day in days]
    best_count = max(counts, default=0)
    best_day = next(
        (day for day in days if day["count"] == best_count),
        {"date": days[0]["date"], "count": 0},
    )
    current, longest = streak_stats(days)

    monthly = {}
    for day in days:
        month = day["date"][:7]
        monthly[month] = monthly.get(month, 0) + day["count"]

    return {
        "username": username,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "range": {"start": days[0]["date"], "end": days[-1]["date"]},
        "total_contributions": sum(counts),
        "active_days": sum(count > 0 for count in counts),
        "avg_per_active_day": round(
            sum(counts) / sum(count > 0 for count in counts), 1
        )
        if any(count > 0 for count in counts)
        else 0,
        "current_streak": current,
        "longest_streak": longest,
        "best_day": best_day,
        "monthly": [
            {"month": month, "total": monthly[month]}
            for month in sorted(monthly)
        ],
        "days": days,
    }


def main():
    username = os.environ.get("GITHUB_REPOSITORY_OWNER") or os.environ.get(
        "GITHUB_USERNAME", "Daulat1249"
    )
    try:
        days = fetch_calendar(username)
        snapshot = build_snapshot(username, days)
    except Exception as error:
        if os.path.exists(OUT_PATH):
            print(f"fetch failed ({error}); keeping existing snapshot", file=sys.stderr)
            return
        raise

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    temp_path = OUT_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as output:
        json.dump(snapshot, output, indent=2)
        output.write("\n")
    os.replace(temp_path, OUT_PATH)
    print(
        f"wrote {OUT_PATH}: {snapshot['total_contributions']} contributions "
        f"across {len(days)} days"
    )


if __name__ == "__main__":
    main()
