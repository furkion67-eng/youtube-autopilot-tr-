#!/usr/bin/env python3
"""Create an edit decision list from SRT, VTT or Whisper JSON; does not modify video."""
import json,os,re,sys
FILLER_ONLY=re.compile(r"^[\s,.-]*((um+|uh+|er+|ah+|so|okay|ok|right|yeah|like|anyway|basically|actually|you know|i mean|let me see|hold on)[\s,.-]*)+$",re.I)
def parse_ts(s):
 s=s.strip().replace(",","."); p=s.split(":"); return int(p[0])*3600+int(p[1])*60+float(p[2]) if len(p)==3 else int(p[0])*60+float(p[1])
def load(path):
 raw=open(path,encoding="utf-8",errors="replace").read()
 if path.endswith(".json"):
  d=json.loads(raw); segs=d.get("segments",d if isinstance(d,list) else []); return [(float(s["start"]),float(s["end"]),(s.get("text") or "").strip()) for s in segs]
 cues=[]; cur=None
 for line in raw.splitlines():
  m=re.match(r"\s*(\d[\d:.,]+)\s*-->\s*(\d[\d:.,]+)",line)
  if m: cur=[parse_ts(m.group(1)),parse_ts(m.group(2)),[]]; cues.append(cur)
  elif cur is not None and line.strip() and not line.strip().isdigit(): cur[2].append(line.strip())
 return [(a,b," ".join(t)) for a,b,t in cues if t]
def norm(t): return re.sub(r"[^a-z ]","",t.lower()).split()
def main():
 a=sys.argv[1:]; js="--json" in a; a=[x for x in a if x!="--json"]; floor=float(a[a.index("--floor")+1]) if "--floor" in a else .45; a=[x for x in a if not x.startswith("--") and not re.match(r"^[\d.]+$",x)]
 if not a or not os.path.exists(a[0]): print(__doc__); sys.exit(1)
 cues=load(a[0])
 if not cues: print("no cues found"); sys.exit(1)
 dur=cues[-1][1]; cuts=[]
 for i,(s,e,t) in enumerate(cues):
  if FILLER_ONLY.match(t): cuts.append({"kind":"FILLER","start":s,"end":e,"why":t[:48]})
  if i:
   gap=s-cues[i-1][1]
   if gap>floor: cuts.append({"kind":"DEAD","start":round(cues[i-1][1]+floor/2,3),"end":round(s-floor/2,3),"why":f"{gap:.2f}s gap"})
  if t.strip() and not FILLER_ONLY.match(t):
   j=i-1
   while j>=0 and (FILLER_ONLY.match(cues[j][2]) or not cues[j][2].strip()): j-=1
   if j>=0:
    a1,b1=norm(cues[j][2])[:5],norm(t)[:5]
    if len(a1)>=3 and a1==b1: cuts.append({"kind":"REPEAT","start":cues[j][0],"end":cues[j][1],"why":"restart of "+" ".join(a1)})
 cuts=[c for c in cuts if c["end"]>c["start"]]; cuts.sort(key=lambda c:c["start"]); removed=sum(c["end"]-c["start"] for c in cuts)
 out={"source":a[0],"duration":dur,"cuts":cuts,"removed":round(removed,3),"out":round(dur-removed,3)}
 if js: print(json.dumps(out,indent=1))
 else:
  for c in cuts: print(f'{c["kind"]} {c["start"]:.2f}->{c["end"]:.2f} {c["why"]}')
  print(f'{len(cuts)} cuts; {removed:.2f}s removed; {dur-removed:.2f}s output')
if __name__=="__main__": main()
