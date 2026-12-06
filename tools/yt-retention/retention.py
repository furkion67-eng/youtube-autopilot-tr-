#!/usr/bin/env python3
"""Analyze a YouTube Studio audience-retention CSV export."""
import csv,json,os,sys
def load_csv(path):
 rows=[]
 with open(path,newline="",encoding="utf-8-sig",errors="replace") as fh:
  for r in csv.reader(fh):
   nums=[]
   for c in r:
    try: nums.append(float(c.strip().replace("%","").replace(",","")))
    except ValueError: nums.append(None)
   vals=[n for n in nums if n is not None]
   if len(vals)>=2: rows.append((vals[0],vals[1]))
 return rows
def main():
 a=sys.argv[1:]; js="--json" in a; a=[x for x in a if x!="--json"]
 if not a or not os.path.exists(a[0]): print(__doc__); sys.exit(1)
 rows=load_csv(a[0])
 if len(rows)<8: print("could not read at least 8 data points"); sys.exit(1)
 xs=[r[0] for r in rows]; ys=[r[1] for r in rows]; pct=max(xs)<=100.5
 dur=float(a[a.index("--duration")+1]) if "--duration" in a else None
 def at(x): return x/100*dur if pct and dur else x
 cutoff=30 if not pct else (30/dur*100 if dur else 10); hook_end=min((y for x,y in rows if x<=cutoff),default=ys[0]); drops=[]
 for i in range(1,len(rows)):
  d=ys[i-1]-ys[i]; span=xs[i]-xs[i-1] or 1; drops.append((d/span,xs[i-1],xs[i],d))
 drops.sort(reverse=True); cliffs=[{"from":round(x,2),"to":round(y,2),"lost":round(d,2),"at_seconds":round(at(x),1) if (not pct or dur) else None} for _,x,y,d in drops[:5] if d>.8]
 mid=[d for rate,x,_,d in drops if x>cutoff]; out={"points":len(rows),"start":ys[0],"hook_leak":round(ys[0]-hook_end,2),"end":ys[-1],"cliffs":cliffs,"slide_per_unit":round(sum(mid)/len(mid),3) if mid else 0}
 if js: print(json.dumps(out,indent=1))
 else:
  print(f'HOOK LEAK {out["hook_leak"]:.1f}%'); print("CLIFFS",cliffs); print("SLIDE",out["slide_per_unit"])
if __name__=="__main__": main()
