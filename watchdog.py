#!/usr/bin/env python3
"""Watchdog + release manager. Prints a status table and exits 1 if a credential is broken.
Writes warnings (not failures) for things the owner should do: videos still private, nothing posted somewhere.
Env: IG_TOKEN IG_USER_ID FB_PAGE_TOKEN FB_PAGE_ID YT_CLIENT_ID YT_CLIENT_SECRET YT_REFRESH_TOKEN
No secret is ever printed."""
import json, os, sys, urllib.request, urllib.parse, urllib.error

G = "https://graph.facebook.com/v25.0"
fails, warns = [], []

def get(url, headers=None, data=None, method=None):
    req = urllib.request.Request(url, headers=headers or {}, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode() or "{}")
        except Exception: return e.code, {}
    except Exception as e: return 0, {"error": str(e)[:100]}

def err(d):
    e = d.get("error", "") if isinstance(d, dict) else ""
    return str(e.get("message", "") if isinstance(e, dict) else e)[:150]

def load(f):
    try: return json.load(open(f, encoding="utf-8"))
    except FileNotFoundError: return {}

# 1. Credentials
st, d = get(f"{G}/{os.environ.get('IG_USER_ID','')}?fields=username", {"Authorization": "Bearer " + os.environ.get("IG_TOKEN", "")})
print("Instagram token:", "OK (" + str(d.get("username")) + ")" if st == 200 else "BROKEN"); st == 200 or fails.append("Instagram token is not working: " + err(d))

st, d = get(f"{G}/{os.environ.get('FB_PAGE_ID','')}?fields=name", {"Authorization": "Bearer " + os.environ.get("FB_PAGE_TOKEN", "")})
print("Facebook Page token:", "OK (" + str(d.get("name")) + ")" if st == 200 else "BROKEN"); st == 200 or fails.append("Facebook Page token is not working: " + err(d))

body = urllib.parse.urlencode({"client_id": os.environ.get("YT_CLIENT_ID", "").strip(), "client_secret": os.environ.get("YT_CLIENT_SECRET", "").strip(),
        "refresh_token": os.environ.get("YT_REFRESH_TOKEN", "").strip(), "grant_type": "refresh_token"}).encode()
st, d = get("https://oauth2.googleapis.com/token", data=body)
ok = st == 200 and "access_token" in d
print("YouTube token:", "OK" if ok else "BROKEN (" + err(d) + ")")
ok or fails.append("YouTube token is not working (" + err(d) + "). The Google app in Testing mode expires tokens after about 7 days: make a new token or publish the app to production.")

# 2. Release status across platforms
queue, ig, yt, fb = load("queue.json"), load("posted.json"), load("posted_yt.json"), load("posted_fb.json")
print("\n%-8s %-10s %-22s %-10s" % ("part", "Instagram", "YouTube", "Facebook"))
for q in queue:
    i = q["id"]
    ytv = yt.get(i, {}).get("video_id")
    if not ytv: ys = "not uploaded"
    else:
        c, _ = get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote("https://youtu.be/" + ytv, safe=""))
        ys = "public" if c == 200 else ("unknown (no network)" if c == 0 else "PRIVATE/hidden")
        if c not in (200, 0): warns.append(f"{i}: YouTube video {ytv} is still private. Publish it in YouTube Studio when ready.")
    print("%-8s %-10s %-22s %-10s" % (i, "yes" if i in ig else "NO", ys, "yes" if i in fb else "NO"))
    if i in ig and i not in fb: warns.append(f"{i}: posted on Instagram but not on Facebook.")
    if i in ig and q.get("youtube") and i not in yt: warns.append(f"{i}: posted on Instagram but not uploaded to YouTube.")

print()
for w in warns: print("WARN:", w)
for f in fails: print("FAIL:", f)
open("watchdog_report.txt", "w", encoding="utf-8").write("\n".join(["Failures:"] + ["- " + f for f in fails] + ["Reminders:"] + ["- " + w for w in warns]))
sys.exit(1 if fails else 0)
