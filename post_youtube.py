#!/usr/bin/env python3
"""Upload one video from queue.json to YouTube (Data API v3, resumable upload). Stdlib only.
Env: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN, PART (e.g. part1 or q2); optional DRY_RUN, YT_TOKEN_URL, YT_UPLOAD_URL (tests).
Channel decisions live in yt_config.json (privacy, made_for_kids, synthetic_media); the script refuses to run until the owner has set them.
Secrets are never printed."""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error

PART = os.environ.get("PART", "")
TOKEN_URL = os.environ.get("YT_TOKEN_URL", "https://oauth2.googleapis.com/token")
UPLOAD_URL = os.environ.get("YT_UPLOAD_URL", "https://www.googleapis.com/upload/youtube/v3/videos")

def die(msg):
    print("ERROR:", msg); sys.exit(1)

def http(req, timeout=600):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:600]
        die(f"HTTP {e.code} from {req.full_url.split('?')[0]}: {body}")


def get_access():
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        if not os.environ.get(k): die(f"secret {k} is missing")
    cid, csec, rtok = (os.environ[k].strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    data = urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                   "refresh_token": rtok, "grant_type": "refresh_token"}).encode()
    _, _, body = http(urllib.request.Request(TOKEN_URL, data=data))
    return json.loads(body).get("access_token") or die("no access_token in token response")

def set_thumbnail(access, vid, part):
    """Upload thumbs/<part>.jpg as the custom thumbnail (needs a verified channel). Non-fatal for the caller."""
    f = os.path.join("thumbs", part + ".jpg")
    if not os.path.exists(f):
        print("no thumbnail file", f); return False
    img = open(f, "rb").read()
    url = os.environ.get("YT_THUMB_URL", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set") + "?" + urllib.parse.urlencode({"videoId": vid})
    req = urllib.request.Request(url, data=img, method="POST", headers={
        "Authorization": f"Bearer {access}", "Content-Type": "image/jpeg", "Content-Length": str(len(img))})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: r.read()
        print("THUMBNAIL SET for", vid); return True
    except urllib.error.HTTPError as e:
        print("THUMBNAIL FAILED:", e.code, e.read().decode("utf-8", "replace")[:500]); return False

def main():
    queue = json.load(open("queue.json", encoding="utf-8"))
    item = next((q for q in queue if q["id"] == PART), None)
    if not item: die(f"'{PART}' is not in queue.json")
    if os.environ.get("MODE") == "public":
        posted = json.load(open("posted_yt.json")) if os.path.exists("posted_yt.json") else {}
        if PART not in posted: die(f"{PART} is not uploaded yet")
        cfg = json.load(open("yt_config.json"))
        body = json.dumps({"id": posted[PART]["video_id"], "status": {"privacyStatus": "public",
            "selfDeclaredMadeForKids": bool(cfg["made_for_kids"]), "containsSyntheticMedia": bool(cfg["synthetic_media"]), "embeddable": True}}).encode()
        req = urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?part=status", data=body, method="PUT",
            headers={"Authorization": "Bearer " + get_access(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r: r.read()
        except urllib.error.HTTPError as e:
            die(f"make-public failed: {e.code} {e.read().decode('utf-8','replace')[:400]}")
        posted[PART]["privacy"] = "public"; json.dump(posted, open("posted_yt.json", "w"), indent=1)
        print("NOW PUBLIC", PART, "https://youtu.be/" + posted[PART]["video_id"]); sys.exit(0)
    if os.environ.get("MODE") == "thumb":
        posted = json.load(open("posted_yt.json")) if os.path.exists("posted_yt.json") else {}
        if PART not in posted: die(f"{PART} is not uploaded yet, so no thumbnail can be set")
        ok = set_thumbnail(get_access(), posted[PART]["video_id"], PART)
        sys.exit(0 if ok else 1)
    yt = item.get("youtube")
    if not yt: die(f"{PART} has no 'youtube' block in queue.json")
    cfg = json.load(open("yt_config.json", encoding="utf-8"))
    for k in ("privacy", "made_for_kids", "synthetic_media"):
        if cfg.get(k) is None: die(f"yt_config.json: '{k}' is not decided yet (owner must set it)")
    if cfg["privacy"] not in ("private", "unlisted", "public"): die("bad privacy value")
    posted = json.load(open("posted_yt.json")) if os.path.exists("posted_yt.json") else {}
    if PART in posted: die(f"{PART} was already uploaded to YouTube ({posted[PART]['video_id']}). Not uploading again.")
    path = os.path.join("videos", item["file"])
    if not os.path.exists(path): die(f"video file missing: {path}")
    size = os.path.getsize(path)
    meta = {
        "snippet": {"title": yt["title"][:100], "description": yt["description"][:4900],
                    "tags": yt.get("tags", []), "categoryId": "24",
                    "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
        "status": {"privacyStatus": cfg["privacy"], "selfDeclaredMadeForKids": bool(cfg["made_for_kids"]),
                   "containsSyntheticMedia": bool(cfg["synthetic_media"]), "embeddable": True},
    }
    print(f"Part: {PART} | file: {path} ({size/1e6:.1f} MB) | privacy: {cfg['privacy']} | title: {meta['snippet']['title']}")
    if os.environ.get("DRY_RUN"): print("DRY_RUN: stopping before any network call"); return
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        if not os.environ.get(k): die(f"secret {k} is missing")
    cid, csec, rtok = (os.environ[k].strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    # Non-secret format checks only (booleans and lengths), to explain login failures in a public log.
    print("secret format check:",
          "client_id_ends_apps.googleusercontent.com=" + str(cid.endswith(".apps.googleusercontent.com")),
          "client_id_is_playground_default=" + str(cid.startswith("407408718192")),
          "client_secret_starts_GOCSPX-=" + str(csec.startswith("GOCSPX-")),
          "refresh_token_starts_1//=" + str(rtok.startswith("1//")),
          "had_extra_whitespace=" + str(any(os.environ[k] != os.environ[k].strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))),
          "lens=" + "/".join(str(len(x)) for x in (cid, csec, rtok)))
    data = urllib.parse.urlencode({"client_id": cid, "client_secret": csec,
                                   "refresh_token": rtok, "grant_type": "refresh_token"}).encode()
    _, _, body = http(urllib.request.Request(TOKEN_URL, data=data))
    access = json.loads(body).get("access_token") or die("no access_token in token response")
    q = urllib.parse.urlencode({"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false"})
    init = urllib.request.Request(f"{UPLOAD_URL}?{q}", data=json.dumps(meta).encode("utf-8"), method="POST", headers={
        "Authorization": f"Bearer {access}", "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    _, hdr, _ = http(init)
    loc = next((v for k, v in hdr.items() if k.lower() == "location"), None) or die("no upload Location header")
    with open(path, "rb") as f: payload = f.read()
    put = urllib.request.Request(loc, data=payload, method="PUT", headers={
        "Authorization": f"Bearer {access}", "Content-Type": "video/mp4", "Content-Length": str(size)})
    _, _, body = http(put, timeout=1800)
    vid = json.loads(body).get("id") or die("upload finished but no video id returned")
    posted[PART] = {"video_id": vid, "privacy": cfg["privacy"], "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    json.dump(posted, open("posted_yt.json", "w"), indent=1)
    print("UPLOADED", PART, "https://youtu.be/" + vid)
    set_thumbnail(access, vid, PART)

main()
