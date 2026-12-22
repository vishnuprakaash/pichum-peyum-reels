import os, time
from google import genai
from google.genai import types
from .config import TEXT_MODEL, TEXT_FALLBACKS

_client = None
def client():
    global _client
    if _client is None:
        # Speech generation is only on the v1beta API.
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                               http_options=types.HttpOptions(api_version=os.getenv("GEMINI_API_VERSION", "v1beta"),
                                                              timeout=150_000))   # ms; a busy model once hung for 16 minutes
    return _client

def retry(fn, tries=6, what="Gemini call"):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if "PerDay" not in msg and any(k in msg for k in ("429", "RESOURCE_EXHAUSTED", "503", "500", "UNAVAILABLE", "DEADLINE")) and i < tries - 1:
                wait = 15 * (i + 1)
                print(f"{what}: busy or rate-limited, retrying in {wait}s ({msg[:120]})")
                time.sleep(wait)
                continue
            raise

_used_up = set()   # models whose daily free limit ran out, or that this key cannot use

def generate(contents, config, what="Gemini call"):
    """Text/JSON generation that moves to a backup model when one is used up, missing or stays busy."""
    last = None
    for m in dict.fromkeys([TEXT_MODEL, *TEXT_FALLBACKS]):
        if m in _used_up:
            continue
        try:
            return retry(lambda: client().models.generate_content(model=m, contents=contents, config=config),
                         tries=3, what=f"{what} ({m})")
        except Exception as e:
            last, msg = e, str(e)
            if "PerDay" in msg or "404" in msg or "NOT_FOUND" in msg:
                _used_up.add(m)
            print(f"{what}: {m} failed, trying the next model ({msg[:120]})")
    raise last or RuntimeError(f"{what}: every model's free limit is used up for today")
