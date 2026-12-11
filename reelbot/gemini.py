import os, time
from google import genai

_client = None
def client():
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client

def retry(fn, tries=6, what="Gemini call"):
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if any(k in msg for k in ("429", "RESOURCE_EXHAUSTED", "503", "500", "UNAVAILABLE", "DEADLINE")) and i < tries - 1:
                wait = 15 * (i + 1)
                print(f"{what}: busy or rate-limited, retrying in {wait}s ({msg[:120]})")
                time.sleep(wait)
                continue
            raise
