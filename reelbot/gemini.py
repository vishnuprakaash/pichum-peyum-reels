import os, time
from google import genai
from google.genai import types

_client = None
def client():
    global _client
    if _client is None:
        # Speech generation is only on the v1beta API.
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                               http_options=types.HttpOptions(api_version=os.getenv("GEMINI_API_VERSION", "v1beta"),
                                                                 timeout=int(os.getenv("GEMINI_TIMEOUT_MS", "0")) or None))
    return _client

def retry(fn, tries=6, what="Gemini call"):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if any(k in msg for k in ("429", "RESOURCE_EXHAUSTED", "503", "500", "UNAVAILABLE", "DEADLINE", "timed out", "Timeout")) and i < tries - 1:
                wait = 15 * (i + 1)
                print(f"{what}: busy or rate-limited, retrying in {wait}s ({msg[:300]})", flush=True)
                time.sleep(wait)
                continue
            raise
