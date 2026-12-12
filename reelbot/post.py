"""Posts every open, approved reel issue. Run by the 7 PM IST schedule or when an issue is labelled."""
import datetime, json, os, subprocess, sys, zoneinfo, tempfile, glob
from .instagram import post_reel
from . import topics, telegram

def gh(*args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout

IG_ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-level", "4.1",
          "-pix_fmt", "yuv420p", "-r", "30", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
          "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart"]

def prepare_for_instagram(d):
    """Re-encode to Instagram's Reel spec (128k stereo audio, 2 s keyframes) and add the watermark if missing."""
    from .config import WATERMARK
    try:
        done = json.load(open(f"{d}/script.json", encoding="utf-8")).get("watermarked", False)
    except Exception:
        done = False
    vf = "format=yuv420p"
    if WATERMARK and not done:
        font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        vf = (f"drawtext=fontfile={font}:text='{WATERMARK}':fontsize=40:fontcolor=white@0.75:"
              f"borderw=3:bordercolor=black@0.45:x=w-tw-40:y=120,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{d}/reel.mp4", "-vf", vf, *IG_ENC, f"{d}/wm.mp4"], check=True)
    os.replace(f"{d}/wm.mp4", f"{d}/reel.mp4")
    print("Prepared for Instagram" + (" (watermark added)" if WATERMARK and not done else ""))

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
        gh("release", "download", f"reel-{tag}", "--dir", d, "--pattern", "reel.mp4", "--pattern", "caption.txt",
           "--pattern", "script.json")
        caption = open(f"{d}/caption.txt", encoding="utf-8").read()
        prepare_for_instagram(d)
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
