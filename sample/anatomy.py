"""Looks at every character picture before it is used and counts hands, arms, legs and heads.
The AI lists what it sees; the code does the counting and decides, so an extra hand cannot be waved through."""
import sys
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
    heads: int
    defects: List[str] = Field(description="Other impossible things a viewer would notice at once: a hand or limb joined to nothing, six or more fingers, a hand on backwards, an object fused into the body, a missing arm that nothing hides, a second person. Empty if none.")

class Bodies(BaseModel):
    pictures: List[Body]

PROMPT = """You check cartoon character pictures for anatomy mistakes made by an image generator. Such pictures often have a third hand:
for example one arm raised and ANOTHER arm of the same side hanging down. Do not assume a person has two hands. Look at the left side,
the right side, the chest and the hips of each picture separately and list every hand and arm you actually see.
Clothing folds, held objects and normal cartoon simplification are not defects."""

def problems(b):
    out = [f"{len(v)} {k}: " + "; ".join(v) for k, v in (("hands", b.hands), ("arms", b.arms), ("legs", b.legs)) if len(v) > 2]
    if b.heads != 1: out.append(f"{b.heads} heads")
    return out + b.defects

def check(pictures, client, models=MODELS):
    """pictures: {name: PIL image}. Returns {name: [what is wrong]}, empty list when the picture is fine."""
    parts = [PROMPT]
    for n, im in pictures.items():
        im = im.convert("RGB"); im.thumbnail((768, 1024)); parts += [f"Picture {n}:", im]
    last = None
    for m in models:
        try:
            r = client.models.generate_content(model=m, contents=parts, config=types.GenerateContentConfig(
                response_mime_type="application/json", response_schema=Bodies, temperature=0))
            got = {b.name.removeprefix("Picture ").strip(": "): problems(b) for b in Bodies.model_validate_json(r.text).pictures}
            if set(pictures) <= set(got): print("checked with", m); return {n: got[n] for n in pictures}
            last = RuntimeError(f"{m} skipped some pictures")
        except Exception as e:
            last = e
        print("body check:", m, "failed:", str(last)[:200])
    raise last

def settle(pictures, redraw, client, plain, tries=2):
    """Checks all pictures, redraws the failed ones (telling the artist what was wrong) and checks those again.
    A picture that still fails, or that could not be checked, is never used: plain(name) gives the character's approved
    standing picture, or None, and then the reel must stop. redraw(name, attempt, wrong) returns a new picture."""
    good, todo, log = {}, dict(pictures), {}
    for k in range(tries + 1):
        wrong = check(todo, client)
        good.update({n: im for n, im in todo.items() if not wrong[n]})
        bad = {n: w for n, w in wrong.items() if w}
        for n, w in bad.items(): print(f"  {n} rejected: {' | '.join(w)}"); log.setdefault(n, []).append(w)
        if not bad: return good, log
        if k < tries: todo = {n: redraw(n, k + 1, w) for n, w in bad.items()}
    for n in bad:
        good[n] = plain(n)
        if good[n] is None: raise RuntimeError(f"{n} still has a wrong body after {tries} redraws: {bad[n]}")
        print(f"  {n} still wrong, using the plain standing picture")
    return good, log

if __name__ == "__main__":      # test: the known bad picture must fail, the pictures in use must pass
    import json, os
    from concurrent.futures import ThreadPoolExecutor
    from google import genai
    here = Path(__file__).parent; c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta", timeout=100_000))
    pics = {p.stem: Image.open(p).convert("RGB") for p in sorted((here / "art").glob("*.png")) if not p.stem.startswith("bg_")}
    pics["test_picture"] = Image.open(here / "check_test/unni_three_hands.png").convert("RGB")
    def one(m):
        try: return m, check(pics, c, [m])
        except Exception as e: return m, repr(e)[:300]
    with ThreadPoolExecutor(3) as ex: res = dict(ex.map(one, sys.argv[1:] or MODELS))
    (here / "check_test/result-2.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
