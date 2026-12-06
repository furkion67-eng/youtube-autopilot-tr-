#!/usr/bin/env python3
"""Lint YouTube title + thumbnail pairing."""
import json,re,sys,os
DESKTOP,MOBILE,HARD=60,40,100
VAGUE={"amazing","incredible","insane","crazy","huge","massive","ultimate","best","powerful","secret","revolutionary","mindblowing","epic","perfect","complete","everything"}
STOP={"the","a","an","of","for","to","in","on","and","or","is","are","with","your","you","my","i","this","that","it","how","what","why"}
def words(t): return re.findall(r"[a-z0-9']+",t.lower())
def check(title,thumb=None):
 t=title.strip(); n=len(t); issues=[]; good=[]
 if n>HARD: issues.append(("length",f"{n} chars; hard limit {HARD}"))
 elif n>DESKTOP: issues.append(("length",f"{n} chars; desktop truncation near {DESKTOP}"))
 else: good.append(f"{n} chars within desktop limit")
 if n>MOBILE: issues.append(("mobile",f'mobile preview begins "{t[:MOBILE].rsplit(" ",1)[0]}..."'))
 caps=[w for w in t.split() if len(w)>2 and w.isupper()]
 if len(caps)>2: issues.append(("shouting",f"{len(caps)} all-caps words"))
 v=[w for w in words(t) if w in VAGUE]
 if v: issues.append(("vague",", ".join(sorted(set(v)))))
 nums=re.findall(r"\d[\d,.]*%?",t)
 if nums: good.append("concrete figure: "+", ".join(nums[:3]))
 else: issues.append(("no-number","no number, date or name"))
 if t.endswith("?"): good.append("open question")
 if thumb:
  shared=(set(words(t))-STOP)&(set(words(thumb))-STOP)
  if shared: issues.append(("duplicate","thumbnail repeats: "+", ".join(sorted(shared))))
  else: good.append("title and thumbnail use different words")
  if len(words(thumb))>4: issues.append(("thumb-length",f"{len(words(thumb))} thumbnail words"))
 return {"title":t,"chars":n,"score":max(0,min(100,100-14*len(issues)+4*len(good))),"issues":issues,"good":good}
def main():
 a=sys.argv[1:]; js="--json" in a; a=[x for x in a if x!="--json"]; thumb=a[a.index("--thumb")+1] if "--thumb" in a else None
 if "--title" in a: rows=[check(a[a.index("--title")+1],thumb)]
 elif a and os.path.exists(a[0]): rows=[check(l,thumb) for l in open(a[0]).read().splitlines() if l.strip()]
 else: print(__doc__); sys.exit(1)
 rows.sort(key=lambda r:-r["score"])
 if js: print(json.dumps(rows,indent=1))
 else:
  for r in rows:
   print(f'\n"{r["title"]}" — {r["score"]}/100')
   for k,m in r["issues"]: print("  !",k,m)
   for m in r["good"]: print("  +",m)
if __name__=="__main__": main()
