"""Checks for anything abnormal, in two places:
1. check(): every drawn picture before it is used (body, face, clothes, same person as the reference, objects, writing, rooms).
2. check_shots(): one finished frame of every shot (floating, wrong size, cut off, misplaced lips, covered faces).
The AI lists what it sees; for hands, arms, legs and heads the code does the counting, so an extra one cannot be waved through."""
import sys, time
from pathlib import Path
from typing import List
from PIL import Image
from pydantic import BaseModel, Field
from google.genai import types

MODELS = ["gemini-3.5-flash", "gemini-3-flash-preview", "gemini-flash-lite-latest"]   # not the daily reel's first choices

class Body(BaseModel):
    name: str = Field(description="Picture name exactly as given.")
    hands: List[str] = Field(description="One entry per visible hand: where it is in the picture and what it does. List every hand, even if that makes more than two.")
    arms: List[str] = Field(description="One entry per visible arm or sleeve, tracing it from the shoulder. If one shoulder has two forearms, list both.")
    legs: List[str] = Field(description="One entry per visible leg; empty if hidden by clothes or out of the picture.")
    heads: int = Field(description="Number of people or heads visible; 0 for an empty room.")
    body: List[str] = Field(description="Body faults: limb or hand joined to nothing, missing hand or forearm that nothing hides, six or more fingers, fused or melted fingers, hand on backwards, twisted joint, impossible proportions, a gap or hole in the body. Empty if none.")
    face: List[str] = Field(description="Face faults: missing, extra or misplaced eye, eyebrow, ear, nose or mouth, melted features, broken glasses, half a moustache. Empty if none.")
    identity: List[str] = Field(description="Only when a reference is given: clearly another person or other clothes (sex, age, hair, glasses, moustache, garment type or garment colour). Pose, expression, held objects and small shade differences do not count. Empty if none.")
    objects: List[str] = Field(description="Object or room faults: object fused into the body or floating, furniture that is broken, half-drawn, floating or impossible, a person or body part in a room that should be empty. Empty if none.")
    writing: List[str] = Field(description="Any letters, garbled text, logo or watermark. Empty if none.")

class Bodies(BaseModel):
    pictures: List[Body]

PROMPT = """You check cartoon pictures for mistakes made by an image generator, before they go into a video. Look slowly at each picture:
the left side, the right side, the chest, the hips, every hand, the face, the clothes, then objects and background.
Such pictures often have a third hand, for example one arm raised and ANOTHER arm of the same side hanging down. Do not assume a person
has two hands: list every hand and arm you actually see. Report only what a viewer would notice as wrong. Clothing folds, a cartoon style,
simple hands with normal fingers, body parts hidden behind something or outside the picture, and a plain green or grey backdrop are NOT faults.
Pictures marked ROOM must be empty of people. Where it says what the artist was asked for, anything asked for on purpose (other clothes,
no cap, a messy room) is NOT a fault, but every impossible or broken thing still is."""

def problems(b, room=False):
    out = [f"{len(v)} {k}: " + "; ".join(v) for k, v in (("hands", b.hands), ("arms", b.arms), ("legs", b.legs)) if len(v) > 2]
    if b.heads != (0 if room else 1): out.append(f"{b.heads} people or heads")
    return out + [f"{k}: {x}" for k in ("body", "face", "identity", "objects", "writing") for x in getattr(b, k)]

def _small(im, size=(768, 1024)):
    im = im.convert("RGB"); im.thumbnail(size); return im

def _ask(parts, schema, client, models, done):
    """Asks the first model that answers completely. done(parsed) returns the result, or None if something was skipped."""
    last = None
    for m in models:
        for wait in (0, 15):
            time.sleep(wait)
            try:
                r = client.models.generate_content(model=m, contents=parts, config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=schema, temperature=0))
                got = done(schema.model_validate_json(r.text))
                if got is not None: print("checked with", m); return got
                last = RuntimeError(f"{m} skipped something")
            except Exception as e:
                last = e
            print("check:", m, "failed:", str(last)[:160])
            if "503" not in str(last): break
    raise last

def check(pictures, client, models=MODELS, refs=None, asked=None):
    """pictures: {name: PIL image}; names starting with bg_ are empty rooms. refs: {name: approved picture of that person}.
    asked: {name: what the artist was told to draw}, so a change made on purpose is not a fault.
    Returns {name: [what is wrong]}, an empty list when the picture is fine."""
    refs, asked = refs or {}, asked or {}; parts = [PROMPT]
    for n, im in pictures.items():
        if refs.get(n) is not None: parts += [f"Reference for {n} (the approved look; do not judge this one):", _small(refs[n], (384, 512))]
        parts += [f"Picture {n}{' (ROOM)' if n.startswith('bg_') else ''}:" + (f" The artist was asked for: {asked[n]}" if asked.get(n) else ""), _small(im)]
    def done(a):
        got = {}
        for b in a.pictures:
            n = b.name.removeprefix("Picture ").replace("(ROOM)", "").strip(": "); got[n] = problems(b, n.startswith("bg_"))
        return {n: got[n] for n in pictures} if set(pictures) <= set(got) else None
    return _ask(parts, Bodies, client, models, done)

class Shot(BaseModel):
    name: str = Field(description="Frame name exactly as given.")
    faults: List[str] = Field(description="What is clearly wrong in this frame, each in a few words. Empty if nothing.")

class Shots(BaseModel):
    frames: List[Shot]

SHOT_PROMPT = """These are finished frames of a vertical cartoon reel: cut-out characters over a drawn room, with captions. Report only clear
mistakes a viewer would notice: a person floating in the air or sunk into furniture; one adult far too small or large beside another or beside the room;
a head or face cut off or outside the frame; a body that ends in mid-air; a mouth or eyelid drawn in the wrong place on the face, or two mouths;
extra or missing hands or arms; a leftover green or grey patch or ragged edge around a person; one person covering another's face; a caption or
yellow label covering eyes or mouth; captions running off the screen or broken letters.
These are intended and NOT faults: characters cut by the bottom or side of the frame below the head, closed eyes (a blink), a blurred
background, red rays, the video-call bar with a small self-view box, cartoon proportions, the @pottum.podiyum watermark, a falling curtain,
and people standing in front of furniture."""

def check_shots(frames, client, models=MODELS):
    """frames: {name: finished frame}. Returns {name: [what is wrong]}."""
    parts = [SHOT_PROMPT]
    for n, im in frames.items(): parts += [f"Frame {n}:", _small(im, (540, 960))]
    def done(a):
        got = {f.name.removeprefix("Frame ").strip(": "): f.faults for f in a.frames}
        return {n: got[n] for n in frames} if set(frames) <= set(got) else None
    return _ask(parts, Shots, client, models, done)

def settle(pictures, redraw, client, plain, tries=2, refs=None, asked=None):
    """Checks all pictures, redraws the failed ones (telling the artist what was wrong) and checks those again.
    A picture that still fails, or that could not be checked, is never used: plain(name) gives the character's approved
    standing picture, or None, and then the reel must stop. redraw(name, attempt, wrong) returns a new picture."""
    good, todo, log = {}, dict(pictures), {}
    for k in range(tries + 1):
        wrong = check(todo, client, refs=refs, asked=asked)
        good.update({n: im for n, im in todo.items() if not wrong[n]})
        bad = {n: w for n, w in wrong.items() if w}
        for n, w in bad.items(): print(f"  {n} rejected: {' | '.join(w)}"); log.setdefault(n, []).append(w)
        if not bad: return good, log
        if k < tries: todo = {n: redraw(n, k + 1, w) for n, w in bad.items()}
    for n in bad:
        good[n] = plain(n)
        if good[n] is None: raise RuntimeError(f"{n} still is wrong after {tries} redraws: {bad[n]}")
        print(f"  {n} still wrong, using the plain standing picture")
    return good, log

if __name__ == "__main__":      # test: every broken example must fail, everything in use must pass
    import json, os
    from concurrent.futures import ThreadPoolExecutor
    from google import genai
    here = Path(__file__).parent; c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta", timeout=100_000))
    req = json.load(open(here / "request.json", encoding="utf-8")); chars = here.parent / "assets/characters"; load = lambda p: Image.open(p).convert("RGB")
    ref_of = {n: r for n, r, _, _ in req["art"]}
    ref = lambda r: None if not r else load(here / f"art/{r}.png" if (here / f"art/{r}.png").exists() else chars / f"{r}.jpg")
    pics = {p.stem: load(p) for p in sorted((here / "art").glob("*.png"))}; refs = {n: ref(ref_of.get(n)) for n in pics}
    for p in sorted((here / "check_test/pictures").glob("*.jpg")):      # bg_t1.jpg, t2__Achan.jpg: number, then whose reference
        n, _, r = p.stem.partition("__"); pics[n] = load(p); refs[n] = ref(r)
    frames = {p.stem: load(p) for p in sorted((here / "check_test/frames").glob("*.jpg"))}
    names = list(pics); half = [names[::2], names[1::2]]
    jobs = [("pictures", m, h) for m in MODELS[1:] for h in half] + ([("frames", m, None) for m in MODELS[1:2]] if "frames" in sys.argv else [])
    def one(j):
        kind, m, h = j
        try: return check({n: pics[n] for n in h}, c, [m], refs, {j[0]: j[3] for j in req["art"]}) if h else check_shots(frames, c, [m])
        except Exception as e: return repr(e)[:300]
    with ThreadPoolExecutor(4) as ex: res = [[j[0], j[1], r] for j, r in zip(jobs, ex.map(one, jobs))]
    (here / "check_test/result-4.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
