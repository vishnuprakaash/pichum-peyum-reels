"""Post a local MP4 as a Reel with the Instagram Graph API (resumable upload, no public URL needed)."""
import os, time, requests

GRAPH = "https://graph.facebook.com/" + os.getenv("GRAPH_VERSION", "v23.0")
RUPLOAD = "https://rupload.facebook.com/ig-api-upload/" + os.getenv("GRAPH_VERSION", "v23.0")

def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API error {r.status_code}: {r.text[:800]}")
    return r.json()

def post_reel(video_path, caption, ig_user_id=None, token=None, thumb_offset=None, fallback_path=None):
    """Tries the video (with its cover frame) once, then falls back to the plain video, each with a fresh container."""
    tries = [(video_path, thumb_offset)]
    if fallback_path:
        tries += [(fallback_path, None), (fallback_path, None)]
    else:
        tries += [(video_path, None)]
    for i, (path, t) in enumerate(tries, 1):
        try:
            return _post_once(path, caption, ig_user_id, token, t)
        except UploadRefused as e:
            print(f"  upload attempt {i} refused ({os.path.basename(path)}, thumb_offset={t}): {e}")
            if i == len(tries):
                raise
            time.sleep(20)

def temp_public_url(path, hours="12h"):
    """Free temporary public link (litterbox.catbox.moe, auto-deleted after `hours`) so Instagram can fetch the file itself."""
    with open(path, "rb") as f:
        r = requests.post("https://litterbox.catbox.moe/resources/internals/api.php",
                          data={"reqtype": "fileupload", "time": hours},
                          files={"fileToUpload": (os.path.basename(path), f, "video/mp4")}, timeout=300)
    url = r.text.strip()
    if r.status_code >= 400 or not url.startswith("https://"):
        raise RuntimeError(f"temporary host failed: {r.status_code} {url[:200]}")
    return url

def post_reel_from_url(video_path, caption, ig_user_id=None, token=None, thumb_offset=None, dry_run=False):
    """Main route: Instagram downloads the video from a public URL (no rupload push, which Meta often refuses for ~65 s reels)."""
    ig_user_id = ig_user_id or os.environ["IG_USER_ID"]
    token = token or os.environ["IG_ACCESS_TOKEN"]
    auth = {"Authorization": f"OAuth {token}"}
    url = temp_public_url(video_path)
    print("  public copy:", url)
    c = _check(requests.post(f"{GRAPH}/{ig_user_id}/media", headers=auth, data={
        "media_type": "REELS", "video_url": url, "caption": caption,
        "share_to_feed": "true", "is_ai_generated": "true",
        **({"thumb_offset": str(thumb_offset)} if thumb_offset is not None else {})}))
    cid = c["id"]
    print("  container created", cid)
    for _ in range(40):
        s = _check(requests.get(f"{GRAPH}/{cid}", headers=auth, params={"fields": "status_code,status"}))
        print("  processing:", s)
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not fetch/process the video: {s}")
        time.sleep(20)
    else:
        raise RuntimeError("Instagram processing timed out")
    if dry_run:
        return cid, "(dry run: container FINISHED, not published)"
    p = _check(requests.post(f"{GRAPH}/{ig_user_id}/media_publish", headers=auth, data={"creation_id": cid}))
    link = _check(requests.get(f"{GRAPH}/{p['id']}", headers=auth, params={"fields": "permalink"})).get("permalink")
    return p["id"], link

class UploadRefused(RuntimeError):
    pass

def _post_once(video_path, caption, ig_user_id=None, token=None, thumb_offset=None):
    ig_user_id = ig_user_id or os.environ["IG_USER_ID"]
    token = token or os.environ["IG_ACCESS_TOKEN"]
    auth = {"Authorization": f"OAuth {token}"}
    # 1. container
    c = _check(requests.post(f"{GRAPH}/{ig_user_id}/media", headers=auth, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption,
        "share_to_feed": "true", "is_ai_generated": "true",
        **({"thumb_offset": str(thumb_offset)} if thumb_offset is not None else {})}))
    cid = c["id"]
    print("  container created", cid, "upload uri:", c.get("uri", "(none)"))
    # 2. upload bytes
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        data = f.read()
    up = c.get("uri") or f"{RUPLOAD}/{cid}"
    r = requests.post(up, headers={**auth, "offset": "0", "file_size": str(size),
                                   "Content-Type": "application/octet-stream"}, data=data, timeout=600)
    print("  upload response:", r.status_code, r.text[:300])
    if r.status_code >= 400:
        # Meta often answers 400 ProcessingFailedError for reels over ~40 s although the upload went through
        # and the container still finishes. So check the container before treating it as refused.
        for _ in range(6):   # a refused upload never finishes; don't burn the job's time on it
            time.sleep(30)
            s = _check(requests.get(f"{GRAPH}/{cid}", headers=auth, params={"fields": "status_code,status"}))
            print("  after 400, container:", s)
            if s.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
                break
        if s.get("status_code") != "FINISHED":
            raise UploadRefused(f"{r.text[:300]} / container {s}")
    # 3. wait for processing
    for _ in range(40):
        s = _check(requests.get(f"{GRAPH}/{cid}", headers=auth, params={"fields": "status_code,status"}))
        print("  processing:", s)
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram could not process the video: {s}")
        time.sleep(30)
    else:
        raise RuntimeError("Instagram processing timed out after 20 minutes")
    # 4. publish
    p = _check(requests.post(f"{GRAPH}/{ig_user_id}/media_publish", headers=auth, data={"creation_id": cid}))
    media_id = p["id"]
    link = _check(requests.get(f"{GRAPH}/{media_id}", headers=auth, params={"fields": "permalink"})).get("permalink")
    return media_id, link
