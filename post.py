#!/usr/bin/env python3
"""Publish one Reel from queue.json to Instagram (Facebook Login for Business / Unified login path).
Env: IG_TOKEN, IG_USER_ID, GITHUB_REPOSITORY (owner/repo), PART (e.g. part1)
Optional: IG_API_BASE (default https://graph.facebook.com/v25.0), DRY_RUN=1
The token is sent only in the Authorization header and is never printed."""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error

BASE = os.environ.get("IG_API_BASE", "https://graph.facebook.com/v25.0").rstrip("/")
TOKEN = os.environ.get("IG_TOKEN", "")
UID = os.environ.get("IG_USER_ID", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
PART = os.environ.get("PART", "")
DRY = os.environ.get("DRY_RUN") == "1"

def die(msg):
    print("ERROR:", msg); sys.exit(1)

def call(method, path, params=None):
    url = BASE + path
    data = None
    if method == "GET" and params:
        url += "?" + urllib.parse.urlencode(params)
    elif params:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        die(f"{method} {path} -> HTTP {e.code}: {body[:500]}")

def main():
    queue = json.load(open("queue.json", encoding="utf-8"))
    item = next((q for q in queue if q["id"] == PART), None)
    if not item: die(f"'{PART}' is not in queue.json")
    try: posted = json.load(open("posted.json", encoding="utf-8"))
    except FileNotFoundError: posted = {}
    if PART in posted: die(f"{PART} was already posted ({posted[PART]['media_id']}). Not posting again.")
    video_url = f"https://raw.githubusercontent.com/{REPO}/main/videos/{item['file']}"
    caption = item["caption"].strip() + "\n\n" + item["hashtags"].strip()
    print("Part:", PART, "| video:", video_url, "| caption chars:", len(caption))
    if DRY:
        print("DRY RUN: nothing sent."); return
    if not TOKEN or not UID: die("IG_TOKEN and IG_USER_ID secrets are required")
    c = call("POST", f"/{UID}/media", {"media_type": "REELS", "video_url": video_url, "caption": caption})
    cid = c.get("id") or die(f"no container id: {c}")
    print("container created")
    for i in range(20):  # up to ~10 minutes
        time.sleep(int(os.environ.get("POLL_SECONDS", "30")))
        st = call("GET", f"/{cid}", {"fields": "status_code"}).get("status_code")
        print("status:", st)
        if st == "FINISHED": break
        if st in ("ERROR", "EXPIRED"): die(f"container status {st}")
    else:
        die("video still processing after 10 minutes; not published")
    pub = call("POST", f"/{UID}/media_publish", {"creation_id": cid})
    mid = pub.get("id") or die(f"publish failed: {pub}")
    posted[PART] = {"media_id": mid, "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(posted, open("posted.json", "w", encoding="utf-8"), indent=2)
    print("PUBLISHED", PART, mid)
    # Optional extras. A failure here never undoes the post.
    try:
        link = call("GET", f"/{mid}", {"fields": "permalink"}).get("permalink")
        print("LINK:", link)
    except SystemExit:
        print("(could not read the post link)")
    if item.get("first_comment"):
        try:
            call("POST", f"/{mid}/comments", {"message": item["first_comment"]})
            print("first comment added (pin it by hand in the app)")
        except SystemExit:
            print("(first comment was not added; post it by hand)")

main()
