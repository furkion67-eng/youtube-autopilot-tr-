#!/usr/bin/env python3
"""Rank collected public video data by views relative to each channel's median (4+ videos/channel)."""
import json,re,statistics,sys
def main():
 a=sys.argv[1:]; js="--json" in a; a=[x for x in a if x!="--json"]; lo=float(a[a.index("--min")+1]) if "--min" in a else 1.5; files=[x for x in a if not x.startswith("--") and not re.match(r"^[\d.]+$",x)]
 if not files: print(__doc__); sys.exit(1)
 rows=json.load(open(files[0])); rows=rows.get("videos",[]) if isinstance(rows,dict) else rows; by={}
 for r in rows: by.setdefault(r.get("channel","?"),[]).append(r)
 out=[]; thin=[]
 for ch,vids in by.items():
  if len(vids)<4: thin.append({"channel":ch,"count":len(vids)}); continue
  med=statistics.median(float(v.get("views",0) or 0) for v in vids)
  for v in vids:
   mult=float(v.get("views",0) or 0)/med if med else 0
   if mult>=lo: out.append({"channel":ch,"title":v.get("title",""),"views":int(v.get("views",0) or 0),"median":int(med),"multiple":round(mult,2),"url":v.get("url","")})
 out.sort(key=lambda x:-x["multiple"]); result={"outliers":out,"skipped_thin_channels":thin}
 if js: print(json.dumps(result,indent=1))
 else:
  for r in out[:25]: print(f'{r["multiple"]:5.2f}x {r["views"]:>9,} vs {r["median"]:>9,} {r["channel"][:22]:22} {r["title"][:55]}')
  if thin: print("Skipped channels with under four collected videos:",thin)
if __name__=="__main__": main()
