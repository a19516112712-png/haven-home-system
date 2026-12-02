#!/usr/bin/env python3
"""
100% Free & Official Pinterest API v5 Auto-Publisher (GitHub Actions Ready).
Requires Pinterest Developer App with STANDARD ACCESS approved (free).

Environment variables (set in GitHub Repo Settings -> Secrets -> Actions):
  PINTEREST_APP_ID
  PINTEREST_APP_SECRET
  PINTEREST_REFRESH_TOKEN
  PINTEREST_API_BASE   (optional: default https://api.pinterest.com/v5; use https://api-sandbox.pinterest.com/v5 for Trial testing)
"""

import base64
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib import request, parse, error

ROOT = Path(__file__).resolve().parent.parent
QUEUE_PATH = ROOT / "pinterest_automation" / "queue.json"
API_BASE = os.environ.get("PINTEREST_API_BASE", "https://api.pinterest.com/v5").rstrip("/")


def http_json(url, method="GET", headers=None, data=None):
    req = request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} on {url}: {body}") from e


def get_access_token():
    app_id = os.environ["PINTEREST_APP_ID"]
    app_secret = os.environ["PINTEREST_APP_SECRET"]
    refresh_token = os.environ["PINTEREST_REFRESH_TOKEN"]
    basic = base64.b64encode(f"{app_id}:{app_secret}".encode()).decode()
    payload = parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }).encode("utf-8")
    res = http_json(
        f"{API_BASE}/oauth/token",
        method="POST",
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data=payload,
    )
    return res["access_token"]


def get_or_create_board_id(token, board_name):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    boards = http_json(f"{API_BASE}/boards?page_size=100", headers=headers)
    for b in boards.get("items", []):
        if b.get("name", "").strip().lower() == board_name.strip().lower():
            return b["id"]
    created = http_json(
        f"{API_BASE}/boards",
        method="POST",
        headers=headers,
        data=json.dumps({"name": board_name, "privacy": "PUBLIC"}).encode("utf-8"),
    )
    return created["id"]


def publish_next_pin():
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    next_item = next((item for item in queue if item.get("status") == "ready"), None)
    if not next_item:
        print("No ready pins left in queue.json. Exiting cleanly.")
        return 0

    if "YOUR_GITHUB_USERNAME" in next_item["media_url"] or "YOUR_GITHUB_USERNAME" in next_item["link"]:
        raise RuntimeError("Run configure_links.py first to replace YOUR_GITHUB_USERNAME placeholders!")

    token = get_access_token()
    board_id = get_or_create_board_id(token, next_item["board"])

    body = {
        "board_id": board_id,
        "title": next_item["title"][:100],
        "description": next_item["description"][:500],
        "alt_text": next_item.get("alt_text", next_item["title"])[:500],
        "link": next_item["link"],
        "media_source": {
            "source_type": "image_url",
            "url": next_item["media_url"],
        },
    }
    res = http_json(
        f"{API_BASE}/pins",
        method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        data=json.dumps(body).encode("utf-8"),
    )
    next_item["status"] = "posted"
    next_item["pin_id"] = res.get("id", "")
    next_item["posted_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    QUEUE_PATH.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Published {next_item['id']} -> Pin ID: {next_item['pin_id']} (Board: {next_item['board']})")
    return 0


if __name__ == "__main__":
    sys.exit(publish_next_pin())
