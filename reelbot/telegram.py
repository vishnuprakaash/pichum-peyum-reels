"""Send each reel (video + caption) to the Telegram channel. Free Telegram Bot API."""
import os, sys, json, requests

API = "https://api.telegram.org/bot{key}/{method}"

def _call(method, **kw):
    r = requests.post(API.format(key=os.environ["TG_BOT_KEY"], method=method), timeout=300, **kw)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]

SAVED = __import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "tg_chat_id"

def chat_id():
    """Where reels go: TG_CHAT_ID secret if set, else the chat saved in data/tg_chat_id,
    else find it from the bot's recent messages (someone pressing Start / messaging the bot,
    or a channel the bot was made admin of) and save it for next time."""
    cid = os.getenv("TG_CHAT_ID", "").strip()
    if cid:
        return cid
    if SAVED.exists() and SAVED.read_text().strip():
        return SAVED.read_text().strip()
    for u in reversed(_call("getUpdates")):
        chat = (u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}).get("chat", {})
        if chat.get("type") in ("private", "channel", "group", "supergroup"):
            name = chat.get("title") or chat.get("first_name") or chat.get("username") or ""
            print(f"Found Telegram {chat['type']} chat '{name}', saving it for future runs.")
            SAVED.write_text(str(chat["id"]))
            return str(chat["id"])
    me = _call("getMe"); wh = _call("getWebhookInfo")
    print(f"Bot is @{me.get('username')}; webhook: {wh.get('url') or 'none'}; pending updates: {wh.get('pending_update_count')}")
    raise RuntimeError("No Telegram chat found. Open the bot in Telegram, tap Start and send it any message, then run again.")

def send_reel(video_path, caption, cover=None):
    cap = caption if len(caption) <= 1024 else caption[:1020] + "..."
    if cover:
        with open(cover, "rb") as f:
            _call("sendPhoto", data={"chat_id": chat_id(), "caption": "Cover"}, files={"photo": ("cover.png", f, "image/png")})
    with open(video_path, "rb") as f:
        msg = _call("sendVideo", data={"chat_id": chat_id(), "caption": cap, "supports_streaming": "true",
                                       "width": 1080, "height": 1920}, files={"video": ("reel.mp4", f, "video/mp4")})
    return msg.get("message_id")

if __name__ == "__main__":  # python -m reelbot.telegram  (REEL_TAG=YYYY-MM-DD resends that reel)
    tag = os.getenv("REEL_TAG", "").strip()
    if tag:
        import subprocess, tempfile
        from .post import prepare_for_instagram
        d = tempfile.mkdtemp()
        subprocess.run(["gh", "release", "download", f"reel-{tag}", "--dir", d, "--pattern", "reel.mp4",
                        "--pattern", "caption.txt", "--pattern", "script.json", "--pattern", "cover.png"], check=True)
        prepare_for_instagram(d)
        cover = f"{d}/cover.png" if os.path.exists(f"{d}/cover.png") else None
        from .config import clock, slot_of
        head = f"Preview: posts to Instagram at {clock(slot_of(tag))} IST on {tag[:10]}.\n"
        try:
            from .align import summary
            rep = json.load(open(f"{d}/script.json", encoding="utf-8")).get("sync_check")
            head += (summary(rep) + "\n") if rep else ""
        except Exception:
            pass
        head += "\n"
        print("Sent reel", tag, "as message", send_reel(f"{d}/reel.mp4", head + open(f"{d}/caption.txt", encoding="utf-8").read(), cover))
    else:
        cid = chat_id()
        _call("sendMessage", data={"chat_id": cid, "text": "Pottum Podiyum bot connected. Daily reels will arrive here at 7 PM."})
        print("Test message sent to", cid)
