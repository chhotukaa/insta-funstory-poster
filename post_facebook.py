#!/usr/bin/env python3
"""Post one Reel from queue.json to the Facebook Page (Reels API), or just check the token.
Env: FB_PAGE_TOKEN, FB_PAGE_ID, PART; MODE=check|post (default post).
The token is sent only in an Authorization header and is never printed."""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error

BASE = os.environ.get("FB_API_BASE", "https://graph.facebook.com/v25.0").rstrip("/")
TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
PID = os.environ.get("FB_PAGE_ID", "").strip()
PART = os.environ.get("PART", "")
MODE = os.environ.get("MODE", "post")

def die(m): print("ERROR:", m); sys.exit(1)

def call(method, url, params=None, headers=None, data=None):
    h = {"Authorization": "Bearer " + TOKEN}; h.update(headers or {})
    if method == "GET" and params: url += "?" + urllib.parse.urlencode(params)
    elif params is not None: data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=300) as r: return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        die(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")

def use_page_token():
    """A system-user token must be swapped for the Page's own token before posting Reels."""
    global TOKEN
    pt = call("GET", f"{BASE}/{PID}", {"fields": "access_token"}).get("access_token")
    if not pt: die("Facebook returned no Page access token; the system user needs Content access to the Page")
    TOKEN = pt
    print("page token obtained (length %d)" % len(pt))

def check():
    print("secret format check: token_set=%s token_len=%d page_id_set=%s page_id_is_digits=%s" % (bool(TOKEN), len(TOKEN), bool(PID), PID.isdigit()))
    if not TOKEN or not PID: die("FB_PAGE_TOKEN or FB_PAGE_ID is missing")
    p = call("GET", f"{BASE}/{PID}", {"fields": "id,name"})
    print("PAGE OK:", p.get("name"), "| id matches:", p.get("id") == PID)
    perms = call("GET", f"{BASE}/me/permissions").get("data", [])
    got = sorted(x["permission"] for x in perms if x.get("status") == "granted")
    print("granted permissions:", ", ".join(got) or "(none listed; normal for a system-user Page token)")
    use_page_token()
    # real test of the posting right: ask for the Page's reels edge (read), no post is made
    r = call("GET", f"{BASE}/{PID}/video_reels", {"limit": 1, "fields": "id"})
    print("READ video_reels OK, found", len(r.get("data", [])), "item(s)")
    print("CHECK PASSED (nothing was posted)")

def post():
    if not TOKEN or not PID: die("FB_PAGE_TOKEN or FB_PAGE_ID is missing")
    item = next((q for q in json.load(open("queue.json", encoding="utf-8")) if q["id"] == PART), None)
    if not item: die(f"'{PART}' is not in queue.json")
    use_page_token()
    done = json.load(open("posted_fb.json")) if os.path.exists("posted_fb.json") else {}
    if PART in done: print(f"{PART} is already on Facebook ({done[PART].get('video_id')}); skipping."); return
    path = os.path.join("videos", item["file"])
    if not os.path.exists(path): die(f"video file missing: {path}")
    data = open(path, "rb").read()
    desc = (item["caption"] + "\n\n" + item.get("hashtags", "")).strip()
    s = call("POST", f"{BASE}/{PID}/video_reels", {"upload_phase": "start"})
    vid, up = s["video_id"], s["upload_url"]
    call("POST", up, headers={"Authorization": "OAuth " + TOKEN, "offset": "0", "file_size": str(len(data)),
                              "Content-Type": "application/octet-stream"}, data=data)
    call("POST", f"{BASE}/{PID}/video_reels", {"upload_phase": "finish", "video_id": vid,
                                               "video_state": "PUBLISHED", "description": desc})
    for _ in range(30):
        st = call("GET", f"{BASE}/{vid}", {"fields": "status"}).get("status", {})
        ps = st.get("video_status")
        print("status:", ps)
        if ps in ("ready", "published"): break
        if ps == "error": die("Facebook reported a processing error: " + json.dumps(st)[:300])
        time.sleep(10)
    done[PART] = {"video_id": vid, "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(done, open("posted_fb.json", "w"), indent=1)
    print("POSTED to Facebook:", PART, vid)

if __name__ == "__main__":
    check() if MODE == "check" else post()
