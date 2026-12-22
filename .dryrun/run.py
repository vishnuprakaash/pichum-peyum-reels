import json,sys; from pathlib import Path
from reelbot import align,video,make
tag=sys.argv[1]; out=Path("out")/tag; reel=json.load(open(out/"script.json")); reel["story_plan"]=reel.get("story_plan") or {"topic":reel["topic"]}
tm=[tuple(x) for x in reel["timings"]]; n=str(out/"narration.wav")
plan=[(i,cs,ce,c) for i,(sc,(s,e)) in enumerate(zip(reel["scenes"],tm)) for cs,ce,c in video._chunks(sc["line_ml"],s,e)]
caps,rep=align.sync(n,plan); print(align.summary(rep))
make.animate(reel,tm,n,caps,out,tag); print("LAYOUT",reel["layout"]); reel["captions"]=caps
json.dump(reel,open(out/"dry.json","w"),ensure_ascii=False,indent=1)
