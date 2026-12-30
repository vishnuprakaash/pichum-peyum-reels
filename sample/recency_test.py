import sys, json, os; sys.path.insert(0, ".")
os.environ.setdefault("TEXT_MODEL", "gemini-3-flash-preview")   # spare the daily reel's own model
from reelbot import script_gen as S, recency as R, review
today = "2026-12-30"
notes, items = S.research(today)
c = S.rank_topics(today, notes)
base = {k: 9 for k in S.WEIGHTS} | {"safety": 10}
fake = {w: S.viral_score(base | R.check(w, today)) for w in ("digital arrest scam", "demonetisation notes queue")}
json.dump({"headlines": len(items), "ranking": c, "same_topic_scores_9_everywhere": fake}, open("sample/ranking_result.json", "w"), indent=1, ensure_ascii=False)
