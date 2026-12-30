import sys, json, datetime; sys.path.insert(0, ".")
from reelbot import recency as R
today = "2026-12-30"
out = {}
for w in ["digital arrest Kerala", "digital arrest scam", "auto taxi fare Kerala", "stray dog Kerala", "ethanol petrol mileage", "demonetisation notes queue", "Mullaperiyar dam 2011 protest", "KSRTC minnal inauguration"]:
    out[w] = R.check(w, today)
    try: out[w]["sample"] = [f"{d} {t}" for d, t in R.search(w)[:8]]
    except Exception as e: out[w]["sample"] = repr(e)
json.dump(out, open("sample/recency_result.json", "w"), indent=1, ensure_ascii=False)
