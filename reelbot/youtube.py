"""Upload a reel to YouTube as a Short (YouTube Data API v3, free default quota; one upload costs ~1,600 of 10,000 units/day).

Needs secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (OAuth "Desktop app" client, scope youtube.upload).
Setup helper:  YT_AUTH_CODE=<code from the redirect URL>  python -m reelbot.youtube auth
  -> exchanges the one-time code and sends the refresh token to Vishnu's Telegram bot chat (never printed in logs).
Test:  REEL_TAG=YYYY-MM-DD YT_PRIVACY=private  python -m reelbot.youtube
"""
import json, os, sys, requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
REDIRECT = "http://localhost"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"

def auth_url(client_id):
    return ("https://accounts.google.com/o/oauth2/v2/auth?response_type=code&access_type=offline&prompt=consent"
            f"&client_id={client_id}&redirect_uri={REDIRECT}&scope={SCOPE}")

def _access_token():
    r = requests.post(TOKEN_URL, data={"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                       "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube sign-in failed ({r.status_code}): {r.text[:300]}")
    return r.json()["access_token"]

def title_for(script_path, caption):
    """The Malayalam hook from the script (else the caption's first line), plus #Shorts, within YouTube's 100 chars."""
    hook = ""
    try:
        hook = json.load(open(script_path, encoding="utf-8")).get("caption_ml", "")
    except Exception:
        pass
    hook = (hook or caption.strip().splitlines()[0]).replace("<", "").replace(">", "").strip()
    return hook[:90].rstrip() + " #Shorts"

def upload_short(video_path, title, description, privacy=None):
    """Returns the Short's URL."""
    privacy = privacy or os.getenv("YT_PRIVACY") or "public"
    token = _access_token()
    meta = {"snippet": {"title": title, "description": description.replace("<", "").replace(">", "")[:4900],
                        "categoryId": "23", "defaultLanguage": "ml", "defaultAudioLanguage": "ml"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    size = os.path.getsize(video_path)
    r = requests.post(UPLOAD_URL, json=meta, timeout=60,
                      headers={"Authorization": f"Bearer {token}", "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(size)})
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube upload start failed ({r.status_code}): {r.text[:500]}")
    with open(video_path, "rb") as f:
        r = requests.put(r.headers["Location"], data=f, timeout=900,
                         headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4", "Content-Length": str(size)})
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube upload failed ({r.status_code}): {r.text[:500]}")
    return f"https://youtube.com/shorts/{r.json()['id']}"

def _auth():
    from . import telegram
    r = requests.post(TOKEN_URL, data={"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                       "code": os.environ["YT_AUTH_CODE"].strip(), "redirect_uri": REDIRECT,
                                       "grant_type": "authorization_code"}, timeout=60)
    j = r.json()
    if "refresh_token" not in j:
        raise SystemExit(f"Code exchange failed: {j.get('error')} {j.get('error_description', '')}")
    telegram._call("sendMessage", data={"chat_id": telegram.chat_id(),
                   "text": "YouTube refresh token. Paste it as the GitHub secret YT_REFRESH_TOKEN, then delete this message:"})
    telegram._call("sendMessage", data={"chat_id": telegram.chat_id(), "text": j["refresh_token"]})
    print("Refresh token sent to Telegram.")

if __name__ == "__main__":
    if sys.argv[1:] == ["auth"]:
        _auth()
    else:  # test upload of a released reel
        import subprocess, tempfile
        from .post import prepare_for_instagram
        tag, d = os.environ["REEL_TAG"].strip(), tempfile.mkdtemp()
        subprocess.run(["gh", "release", "download", f"reel-{tag}", "--dir", d, "--pattern", "reel.mp4",
                        "--pattern", "caption.txt", "--pattern", "script.json"], check=True)
        prepare_for_instagram(d)
        cap = open(f"{d}/caption.txt", encoding="utf-8").read()
        print("YouTube:", upload_short(f"{d}/reel.mp4", title_for(f"{d}/script.json", cap), cap))
