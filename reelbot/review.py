"""Writes the GitHub issue body that Vishnu reviews before a reel posts."""
import json, re, sys

def _c(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip().replace("|", "/")

def body(script_path, video_url):
    r = json.load(open(script_path, encoding="utf-8"))
    rows = "\n".join(f"| {i} | {s['speaker']} | {_c(s['line_ml'])} | {_c(s['line_en'])} |"
                     for i, s in enumerate(r["scenes"], 1))
    claims = "\n".join(f"- {c}" for c in r["factual_claims"]) or "- none"
    rk = r.get("topic_ranking") or []
    ranking = "\n".join(f"| {c['viral_score']} | {_c(c['topic'])} | {c['relatability']}/{c['shareability']}/{c['comedy_potential']}/{c['emotional_punch']}/{c.get('usefulness','-')}/{c.get('conversation','-')}/{c.get('curiosity','-')}/{c['freshness']}/{c['safety']}/{c.get('recency') or '-'} | {_c(c['reason'])} {_c(c.get('recency_note', ''))} |" for c in rk) or "| - | ranking unavailable | | |"
    fb = "\n**Note:** topic ranking was unavailable today, so this is the best saved runner-up from a recent day's ranking." if r.get("fallback_topic") else ""
    cap = open(script_path.replace("script.json", "caption.txt"), encoding="utf-8").read()
    return f"""**Watch the reel:** {video_url}

**Topic:** {r['topic']} ({r['pillar']})
**Why today:** {r['why_today']}
**Check before approving:** {r['risk_notes']}{fb}

### Approve
Add the label **approved** to this issue (GitHub app: open the issue, tap Labels). It posts at 7 PM IST, or right away if it's already past 7.
To skip today, close the issue.

### Topic ranking (viral potential)
| Score | Topic | Relatable/Share/Comedy/Emotion/Useful/Talk/Curious/Fresh/Safe/Recent | Why |
|---|---|---|---|
{ranking}

### Script
| # | Who | Malayalam | English |
|---|---|---|---|
{rows}

### Facts used (check against the headlines)
{claims}

### Caption
```
{cap}
```
"""

if __name__ == "__main__":
    print(body(sys.argv[1], sys.argv[2]))
