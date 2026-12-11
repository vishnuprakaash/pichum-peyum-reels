"""Send each reel (video + caption) to the Telegram channel. Free Telegram Bot API."""
import os, sys, requests

API = "https://api.telegram.org/bot{key}/{method}"

def _call(method, **kw):
    r = requests.post(API.format(key=os.environ["TG_BOT_KEY"], method=method), timeout=300, **kw)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]

def chat_id():
    """TG_CHAT_ID if set (e.g. @pottumpodiyum or -100...). Otherwise find the channel the bot was made admin of."""
    cid = os.getenv("TG_CHAT_ID", "").strip()
    if cid:
        return cid
    for u in reversed(_call("getUpdates", data={"allowed_updates": '["channel_post","my_chat_member"]'})):
        chat = (u.get("channel_post") or u.get("my_chat_member") or {}).get("chat", {})
        if chat.get("type") == "channel":
            print(f"Found Telegram channel '{chat.get('title')}' with id {chat['id']}. Save it as the TG_CHAT_ID secret to make this permanent.")
            return str(chat["id"])
    raise RuntimeError("No Telegram channel found. Add the bot to the channel as an admin with 'Post messages', "
                       "post any message in the channel, then run again (or set the TG_CHAT_ID secret).")

def send_reel(video_path, caption):
    cap = caption if len(caption) <= 1024 else caption[:1020] + "..."
    with open(video_path, "rb") as f:
        msg = _call("sendVideo", data={"chat_id": chat_id(), "caption": cap, "supports_streaming": "true",
                                       "width": 1080, "height": 1920}, files={"video": ("reel.mp4", f, "video/mp4")})
    return msg.get("message_id")

if __name__ == "__main__":  # connection test: python -m reelbot.telegram
    cid = chat_id()
    _call("sendMessage", data={"chat_id": cid, "text": "Pottum Podiyum bot connected. Daily reels will appear here."})
    print("Test message sent to", cid)
