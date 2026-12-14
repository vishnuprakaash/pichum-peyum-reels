"""Caption/voice sync: finds when each caption chunk is actually spoken in the narration (Gemini listens to the audio,
free tier), checks the spoken words match the on-screen text, and falls back to silence-snapped timing if needed."""
import difflib, json, re
from typing import List
import numpy as np, soundfile as sf
from pydantic import BaseModel, Field
from google.genai import types
from .gemini import client, retry
from .config import TEXT_MODEL

class ChunkTime(BaseModel):
    i: int = Field(description="Chunk number as given.")
    start: float = Field(description="Second the first word of this chunk starts being spoken.")
    end: float = Field(description="Second the last word of this chunk finishes.")
    heard: str = Field(description="The words actually heard for this chunk, in Malayalam script.")

class Alignment(BaseModel):
    chunks: List[ChunkTime]

def _norm(s):
    return re.sub(r"[^\wഀ-ൿ]+", "", s.lower())

def _gemini(wav, texts):
    audio = open(wav, "rb").read()
    listing = "\n".join(f"{i}: {t}" for i, t in enumerate(texts))
    prompt = ("This is a Malayalam narration. Below are its on-screen caption chunks in order. For EVERY chunk, give the exact "
              "start and end time in seconds when it is spoken in the audio, and write what you actually hear for that chunk. "
              "Times must be in order and must not overlap.\n\n" + listing)
    r = retry(lambda: client().models.generate_content(
        model=TEXT_MODEL,
        contents=[types.Part.from_bytes(data=audio, mime_type="audio/wav"), prompt],
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Alignment, temperature=0)),
        what="caption alignment")
    al = r.parsed if isinstance(r.parsed, Alignment) else Alignment.model_validate_json(r.text)
    return sorted(al.chunks, key=lambda c: c.i)

def _snap(wav, plan):
    """Fallback: move each chunk boundary to the quietest moment within 0.4 s of the estimate."""
    a, sr = sf.read(wav, dtype="float32")
    if a.ndim > 1: a = a.mean(1)
    hop = int(sr * 0.01)
    env = np.sqrt(np.convolve(a ** 2, np.ones(hop) / hop, "same"))[::hop]
    out = []
    for k, (si, s, e, c) in enumerate(plan):
        if out and out[-1][0] == si:
            lo, hi = int((s - 0.4) * 100), int((s + 0.4) * 100)
            lo, hi = max(lo, int(out[-1][1] * 100) + 10), min(hi, int(e * 100) - 10)
            if hi > lo:
                s = (lo + int(np.argmin(env[lo:hi]))) / 100
                out[-1] = (out[-1][0], out[-1][1], s, out[-1][3])
        out.append((si, s, e, c))
    return out

def sync(wav, plan):
    """plan: [(scene_index, est_start, est_end, text)]. Returns (timed plan, report)."""
    texts = [p[3] for p in plan]
    dur = sf.info(wav).duration
    report = {"method": "estimate", "chunks": len(plan), "mismatches": []}
    try:
        got = _gemini(wav, texts)
        ok = len(got) == len(plan) and all(0 <= g.start < g.end <= dur + 0.3 for g in got) \
             and all(got[k].start >= got[k - 1].start for k in range(1, len(got)))
        # each chunk must stay near its own scene's window, or the alignment is not trusted
        ok = ok and all(abs(g.start - p[1]) < 3.0 for g, p in zip(got, plan))
        if ok:
            timed = []
            for k, (g, p) in enumerate(zip(got, plan)):
                end = got[k + 1].start if k + 1 < len(got) and plan[k + 1][0] == p[0] else max(g.end, p[2])
                timed.append((p[0], g.start, max(end, g.start + 0.3), p[3]))
                sim = difflib.SequenceMatcher(None, _norm(p[3]), _norm(g.heard)).ratio()
                if sim < 0.6:
                    report["mismatches"].append({"shown": p[3], "heard": g.heard, "at": round(g.start, 1)})
            report["method"] = "listened"
            report["max_shift_s"] = round(max(abs(t[1] - p[1]) for t, p in zip(timed, plan)), 2)
            return timed, report
        report["note"] = "alignment rejected (out of order or far from scene), used silence snapping"
    except Exception as e:
        report["note"] = f"alignment failed ({str(e)[:120]}), used silence snapping"
    return _snap(wav, plan), report

def summary(report):
    if report["method"] != "listened":
        return f"Sync check: could not verify by listening; {report.get('note', '')}"
    if not report["mismatches"]:
        return f"Sync check: OK. All {report['chunks']} caption lines match the voice and are timed to it."
    lines = [f"Sync check: {len(report['mismatches'])} caption line(s) differ from what the voice says:"]
    lines += [f"- {m['at']}s shown \"{m['shown']}\" / heard \"{m['heard']}\"" for m in report["mismatches"][:5]]
    return "\n".join(lines)
