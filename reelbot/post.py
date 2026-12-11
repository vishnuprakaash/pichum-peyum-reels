"""Posts every open, approved reel issue. Run by the 7 PM IST schedule or when an issue is labelled."""
import datetime, json, os, subprocess, sys, zoneinfo, tempfile, glob
from .instagram import post_reel
from . import topics, telegram

def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout

def main():
    now = datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Kolkata"))
    if os.getenv("GITHUB_EVENT_NAME") == "issues" and now.hour < 19:
        print("Approved early; the 7 PM IST run will post it.")
        return
    issues = json.loads(gh("issue", "list", "--label", "approved", "--label", "reel", "--state", "open",
                           "--json", "number,title"))
    if not issues:
        print("Nothing approved to post.")
        return
    for iss in sorted(issues, key=lambda x: x["number"]):
        tag = iss["title"].split()[-1]          # "Reel for 2026-12-12" -> 2026-12-12
        d = tempfile.mkdtemp()
        gh("release", "download", f"reel-{tag}", "--dir", d, "--pattern", "reel.mp4", "--pattern", "caption.txt")
        caption = open(f"{d}/caption.txt", encoding="utf-8").read()
        print(f"Posting {tag}...")
        notes, ig_error = [], None
        try:
            media_id, link = post_reel(f"{d}/reel.mp4", caption)
            notes.append(f"Posted to Instagram: {link}")
            topics.mark_posted(tag, link)
            print("Instagram:", link)
        except Exception as e:
            ig_error = e
            notes.append(f"Instagram post failed: {e}")
        if os.getenv("TG_BOT_KEY"):
            try:
                telegram.send_reel(f"{d}/reel.mp4", caption)
                notes.append("Sent to Telegram.")
                print("Telegram: sent")
            except Exception as e:
                notes.append(f"Telegram failed: {e}")
                print("Telegram failed:", e)
        gh("issue", "comment", str(iss["number"]), "--body", "\n".join(notes))
        if ig_error:
            raise ig_error
        gh("issue", "close", str(iss["number"]))

if __name__ == "__main__":
    main()
