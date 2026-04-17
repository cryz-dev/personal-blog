#!/usr/bin/env python3
"""
Fetch latest YouTube stats, append snapshot to data/goals.json when
3+ weeks have passed since the last entry, then regenerate the goals
section in goals.html.

Instagram stats are left untouched by this script (manual for now).
"""

import datetime
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

DATA_PATH = "data/goals.json"
HTML_PATH = "goals.html"
MIN_DAYS_BETWEEN_SNAPSHOTS = 21


def fetch_instagram_stats(token: str, handles: list[str]) -> dict:
    """Return {handle: int_followers} using Apify instagram-profile-scraper."""
    url = (
        "https://api.apify.com/v2/acts/apify~instagram-profile-scraper"
        f"/run-sync-get-dataset-items?token={token}"
    )
    body = json.dumps({"usernames": list(handles)}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.load(resp)

    result: dict = {}
    for item in data:
        username = item.get("username")
        followers = item.get("followersCount")
        if username and followers is not None:
            result[username] = int(followers)
    return result


def fetch_youtube_stats(api_key: str, handles: list[str]) -> dict:
    """Return {handle: {"subs": int, "views": int}} for valid handles."""
    ids_by_handle: dict[str, str] = {}
    for handle in handles:
        params = urllib.parse.urlencode({
            "part": "id",
            "forHandle": handle,
            "key": api_key,
        })
        url = f"https://www.googleapis.com/youtube/v3/channels?{params}"
        with urllib.request.urlopen(url) as resp:
            data = json.load(resp)
        items = data.get("items") or []
        if items:
            ids_by_handle[handle] = items[0]["id"]
        else:
            print(f"warn: could not resolve handle {handle}", file=sys.stderr)

    if not ids_by_handle:
        return {}

    params = urllib.parse.urlencode({
        "part": "statistics",
        "id": ",".join(ids_by_handle.values()),
        "key": api_key,
    })
    url = f"https://www.googleapis.com/youtube/v3/channels?{params}"
    with urllib.request.urlopen(url) as resp:
        data = json.load(resp)
    stats_by_id = {item["id"]: item["statistics"] for item in data.get("items", [])}

    result: dict = {}
    for handle, cid in ids_by_handle.items():
        s = stats_by_id.get(cid, {})
        result[handle] = {
            "subs": int(s.get("subscriberCount", 0)),
            "views": int(s.get("viewCount", 0)),
        }
    return result


def format_count(n: int) -> str:
    if n >= 1000:
        s = f"{n/1000:.1f}K"
        return s.replace(".0K", "K")
    return str(n)


def format_date(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def sqrt_scale(value: int, goal: int) -> float:
    if goal <= 0:
        return 0.0
    pct = max(0.0, min(value / goal, 1.0))
    return math.sqrt(pct) * 100.0


def render_goal_item(goal: dict) -> str:
    history = goal["history"]
    current = history[-1]
    target = goal["target"]
    current_pct = sqrt_scale(current["count"], target)

    marker_lines = []
    for h in history[:-1]:
        pct = sqrt_scale(h["count"], target)
        marker_lines.append(
            f'                <div class="progress-marker previous" '
            f'style="left: {pct:.1f}%" '
            f'data-date="{format_date(h["date"])} · {format_count(h["count"])}"></div>'
        )
    marker_lines.append(
        f'                <div class="progress-marker" '
        f'style="left: {current_pct:.1f}%" '
        f'data-date="{format_date(current["date"])} · {format_count(current["count"])}"></div>'
    )

    meta_line = ""
    if goal.get("platform") == "youtube":
        current_views = int(current.get("views", 0) or 0)
        if current_views > 0:
            parts = [f"{format_count(current_views)} total views"]
            if len(history) >= 2:
                prev_views = int(history[-2].get("views", 0) or 0)
                delta = current_views - prev_views
                if delta > 0:
                    parts.append(f"+{format_count(delta)} since last refresh")
            meta_line = f'            <div class="goal-meta">{" · ".join(parts)}</div>\n'

    return (
        "        <div class=\"goal-item\">\n"
        "            <div class=\"goal-header\">\n"
        f"                <span class=\"goal-text\">{goal['name']}</span>\n"
        f"                <span class=\"goal-stats\"><span class=\"count\">{format_count(current['count'])}</span> / {format_count(target)}</span>\n"
        "            </div>\n"
        "            <div class=\"progress-bar\">\n"
        f'                <div class="progress-fill" style="width: {current_pct:.1f}%"></div>\n'
        + "\n".join(marker_lines) + "\n"
        "            </div>\n"
        + meta_line
        + "        </div>"
    )


def _apply_snapshot(goal: dict, new_entry: dict) -> bool:
    """Append or refresh the latest snapshot. Returns True if the goal changed."""
    history = goal["history"]
    last_date = datetime.date.fromisoformat(history[-1]["date"])
    days_since = (datetime.date.today() - last_date).days
    if days_since >= MIN_DAYS_BETWEEN_SNAPSHOTS:
        history.append(new_entry)
        return True
    if history[-1] != new_entry:
        history[-1] = new_entry
        return True
    return False


def update_json(data: dict) -> bool:
    """Fetch live stats and update history. Returns True if JSON changed."""
    today = datetime.date.today().isoformat()
    changed = False

    api_key = os.environ.get("YOUTUBE_API_KEY")
    if api_key:
        yt_goals = {
            g["youtube_handle"]: key
            for key, g in data["goals"].items()
            if g.get("youtube_handle")
        }
        if yt_goals:
            stats = fetch_youtube_stats(api_key, list(yt_goals.keys()))
            for handle, info in stats.items():
                goal = data["goals"][yt_goals[handle]]
                new_entry = {
                    "date": today,
                    "count": info["subs"],
                    "views": info["views"],
                }
                changed = _apply_snapshot(goal, new_entry) or changed
    else:
        print("no YOUTUBE_API_KEY — skipping YouTube fetch", file=sys.stderr)

    apify_token = os.environ.get("APIFY_TOKEN")
    if apify_token:
        ig_goals = {
            g["instagram_handle"]: key
            for key, g in data["goals"].items()
            if g.get("instagram_handle")
        }
        if ig_goals:
            ig_stats = fetch_instagram_stats(apify_token, list(ig_goals.keys()))
            for handle, followers in ig_stats.items():
                goal = data["goals"][ig_goals[handle]]
                new_entry = {"date": today, "count": followers}
                changed = _apply_snapshot(goal, new_entry) or changed
    else:
        print("no APIFY_TOKEN — skipping Instagram fetch", file=sys.stderr)

    if changed:
        data["last_updated"] = today
    return changed


def rewrite_html(data: dict) -> None:
    with open(HTML_PATH) as f:
        html = f.read()

    rendered = "\n\n".join(render_goal_item(g) for g in data["goals"].values())

    html = re.sub(
        r"(<!-- GOALS:START -->)(.*?)(<!-- GOALS:END -->)",
        lambda m: f"{m.group(1)}\n{rendered}\n        {m.group(3)}",
        html,
        flags=re.DOTALL,
    )

    html = re.sub(
        r"(<!-- UPDATED:START -->)(.*?)(<!-- UPDATED:END -->)",
        lambda m: f"{m.group(1)}{format_date(data['last_updated'])}{m.group(3)}",
        html,
        flags=re.DOTALL,
    )

    with open(HTML_PATH, "w") as f:
        f.write(html)


def main() -> int:
    with open(DATA_PATH) as f:
        data = json.load(f)

    json_changed = update_json(data)

    if json_changed:
        with open(DATA_PATH, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")

    rewrite_html(data)

    print(f"updated goals.html (json changed: {json_changed})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
