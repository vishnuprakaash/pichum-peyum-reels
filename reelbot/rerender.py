"""Draw an already built reel again with the current look, keeping its story, voice, cover and caption.
python -m reelbot.rerender <dir with script.json and narration.wav>"""
import json, sys
from pathlib import Path
from . import make

def main(out):
    path = out / "script.json"
    reel = json.loads(path.read_text(encoding="utf-8"))
    narration, timings = str(out / "narration.wav"), reel["timings"]
    reel.pop("split_scenes", None); reel.pop("pictures", None)
    captions = make.sync_captions(reel, narration, timings)
    print("Done:", make.animate(reel, timings, narration, captions, out, reel["date"]), reel["layout"])
    path.write_text(json.dumps(reel, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main(Path(sys.argv[1]))
