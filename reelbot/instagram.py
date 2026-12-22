"""Post a local MP4 as a Reel with the Instagram Graph API (resumable upload, no public URL needed)."""
import os, subprocess, time, requests

GRAPH = "https://graph.facebook.com/" + os.getenv("GRAPH_VERSION", "v23.0")
RUPLOAD = "https://rupload.facebook.com/ig-api-upload/" + os.getenv("GRAPH_VERSION", "v23.0")

def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API error {r.status_code}: {r.text[:800]}")
    return r.json()

def release_url(path, tag):
    """Temporary public link: the file goes on the reel's own GitHub release, and GitHub's download link for it
    is signed, needs no login and expires by itself, so Instagram can fetch the file although the repo is private."""
    name = os.path.basename(path)
    subprocess.run(["gh", "release", "upload", tag, path, "--clobber"], check=True, capture_output=True, text=True)
    api = subprocess.run(["gh", "release", "view", tag, "--json", "assets", "--jq",
                          f'.assets[] | select(.name == "{name}") | .apiUrl'],
                         check=True, capture_output=True, text=True).stdout.strip()
    r = requests.get(api, allow_redirects=False, timeout=60, headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/octet-stream"})
    url = r.headers.get("Location", "")
    if r.status_code != 302 or not url.startswith("https://"):
        raise RuntimeError(f"no signed release link: {r.status_code}")
    return url

def remove_release_file(path, tag):
    subprocess.run(["gh", "release", "delete-asset", tag, os.path.basename(path), "-y"], capture_output=True)

def post_reel_from_url(video_path, caption, tag, ig_user_id=None, token=None, thumb_offset=None, dry_run=False):
    """Main route: Instagram downloads the video from a public URL (no rupload push, which Meta often refuses for ~65 s reels)."""
    ig_user_id = ig_user_id or os.environ["IG_USER_ID"]
    token = token or os.environ["IG_ACCESS_TOKEN"]
    auth = {"Authorization": f"OAuth {token}"}
    url = release_url(video_path, tag)
    print("  public copy ready on", url.split("/")[2])   # never log the signed link itself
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

def post_reel(video_path, caption, ig_user_id=None, token=None, thumb_offset=None):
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
