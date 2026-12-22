"""Posts every open, approved reel issue. Run by the 7:30 AM IST schedule or when an issue is labelled."""
import datetime, json, os, subprocess, sys, time, zoneinfo, tempfile, glob
from .instagram import post_reel, post_reel_from_url, remove_release_file, UploadRefused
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

def post_instagram(d, caption, thumb, tag):
    """1) Instagram fetches the reel from a temporary link (most reliable). 2) Direct upload, full then lighter encode.
    Every one of these keeps the cover; the plain reel without it is only the last resort."""
    src = f"{d}/reel_cover.mp4" if thumb else f"{d}/reel.mp4"
    try:
        return post_reel_from_url(src, caption, f"reel-{tag}", thumb_offset=thumb)
    except Exception as e:
        print("Instagram link route failed, falling back to direct upload:", e)
    finally:
        if thumb:   # without a cover, src is the release's own reel.mp4
            remove_release_file(src, f"reel-{tag}")
    # Instagram's upload server refuses reels at random, so each try is a fresh one
    tries = [(lambda: src, thumb), (lambda: lighter_copy(src), thumb), (lambda: lighter_copy(src), thumb)]
    if thumb:
        tries += [(lambda: f"{d}/reel.mp4", None), (lambda: lighter_copy(f"{d}/reel.mp4"), None)]
    for i, (make, t) in enumerate(tries, 1):
        path = make()
        try:
            result = post_reel(path, caption, thumb_offset=t)
        except UploadRefused as e:
            print(f"  direct upload {i} of {len(tries)} refused ({os.path.basename(path)}, thumb_offset={t}): {e}")
            if i == len(tries):
                raise
            time.sleep(20)
        else:
            if thumb and not t:
                print("WARNING: posted without the cover; Instagram refused every upload that had it")
            return result

def lighter_copy(src):
    """Same reel at a lower bitrate (smaller file) for a second Instagram attempt."""
    out = src.replace(".mp4", "_light.mp4")
    if os.path.exists(out):
        return out
    enc = [x if x != "20" else "26" for x in IG_ENC]   # crf 20 -> 26
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, *enc, "-maxrate", "4M", "-bufsize", "8M", out], check=True)
    print("Lighter copy:", os.path.getsize(out) // 1024, "KB")
    return out

COVER_SECONDS = 0.2   # the cover is appended as the last frames; Instagram uses that frame as the reel cover

def find_cover(d, tag):
    """cover.png from the release, else data/covers/<date>.png, else draw it from script.json."""
    if os.path.exists(f"{d}/cover.png"):
        return f"{d}/cover.png"
    saved = os.path.join(os.path.dirname(__file__), "..", "data", "covers", f"{tag}.png")
    if os.path.exists(saved):
        return saved
    try:
        sc = json.load(open(f"{d}/script.json", encoding="utf-8"))
        if sc.get("cover"):
            from .cover import build
            return build(sc["cover"], f"{d}/cover.png")
    except Exception as e:
        print("No cover:", e)
    return None

def append_cover(d, cover):
    """Add the cover as the final 0.2 s; returns the cover's time in ms for Instagram's thumb_offset."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                f"{d}/reel.mp4"], capture_output=True, text=True, check=True).stdout.strip())
    fc = (f"[1:v]scale=1080:1920,fps=30,format=yuv420p,setsar=1[c];[0:v]setsar=1[v];"
          f"anullsrc=r=48000:cl=stereo:d={COVER_SECONDS}[s];[v][0:a][c][s]concat=n=2:v=1:a=1[ov][oa]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", f"{d}/reel.mp4", "-loop", "1", "-t", str(COVER_SECONDS),
                    "-i", cover, "-filter_complex", fc, "-map", "[ov]", "-map", "[oa]", *IG_ENC, f"{d}/reel_cover.mp4"], check=True)
    print("Cover appended")
    return int((dur + COVER_SECONDS / 2) * 1000)

def post_youtube(issue, d, caption):
    """Same reel (watermarked, no cover frame) as a YouTube Short. Skipped if not set up or already uploaded for this issue."""
    if not os.getenv("YT_REFRESH_TOKEN"):
        return None
    if "Posted to YouTube" in gh("issue", "view", str(issue), "--json", "comments", "--jq", ".comments[].body"):
        return None
    from .youtube import upload_short, youtube_meta
    try:
        title, desc, tags = youtube_meta(f"{d}/script.json", caption)
        url = upload_short(f"{d}/reel.mp4", title, desc, tags=tags)
        print("YouTube:", url)
        gh("issue", "comment", str(issue), "--body", f"Posted to YouTube: {url}")  # right away, so a re-run never uploads twice
        return f"Posted to YouTube: {url}"
    except Exception as e:
        print("YouTube failed:", e)
        return f"YouTube upload failed: {e}"

def main():
    now = datetime.datetime.now(zoneinfo.ZoneInfo("Asia/Kolkata"))
    if os.getenv("GITHUB_EVENT_NAME") == "issues" and (now.hour, now.minute) < (7, 30):
        print("Approved early; the 7:30 AM IST run will post it.")
        return
    issues = json.loads(gh("issue", "list", "--label", "approved", "--label", "reel", "--state", "open",
                           "--json", "number,title"))
    if not issues:
        print("Nothing approved to post.")
        return
    for iss in sorted(issues, key=lambda x: x["number"]):
        tag = iss["title"].split()[-1]          # "Reel for 2026-12-12" -> 2026-12-12
        if tag > now.date().isoformat():
            print(f"Reel for {tag} is for a later day; it posts at 7:30 AM IST that day.")
            continue
        d = tempfile.mkdtemp()
        gh("release", "download", f"reel-{tag}", "--dir", d, "--pattern", "reel.mp4", "--pattern", "caption.txt",
           "--pattern", "script.json", "--pattern", "cover.png")
        caption = open(f"{d}/caption.txt", encoding="utf-8").read()
        prepare_for_instagram(d)
        cover = find_cover(d, tag)
        thumb = append_cover(d, cover) if cover else None
        print(f"Posting {tag}...")
        notes, ig_error, link = [], None, None
        # YouTube first: Instagram's upload retries can take most of the job's time
        yt_note = post_youtube(iss["number"], d, caption)
        if yt_note and "failed" in yt_note:
            notes.append(yt_note)
        try:
            media_id, link = post_instagram(d, caption, thumb, tag)
            notes.append(f"Posted to Instagram: {link}")
            topics.mark_posted(tag, link)
            print("Instagram:", link)
        except Exception as e:
            ig_error = e
            notes.append(f"Instagram post failed: {e}")
        if os.getenv("TG_BOT_KEY"):
            try:
                # the video and cover already went to Telegram as a preview when the reel was built
                msg = f"Posted {tag}: {link}" if not ig_error else f"Instagram post for {tag} failed: {ig_error}"
                msg += f"\n{yt_note}" if yt_note else ""
                telegram._call("sendMessage", data={"chat_id": telegram.chat_id(), "text": msg[:4000]})
                notes.append("Told Telegram.")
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
