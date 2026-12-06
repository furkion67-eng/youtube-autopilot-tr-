#!/usr/bin/env python3
"""Heuristic YouTube hook scorer. Low scores are a reason to revise, not a prediction."""
import json,re,sys
FILLER=set("basically actually literally just really very so kind sort like guys hey welcome today video subscribe channel".split())
VAGUE=set("amazing incredible insane crazy huge massive game changer secret powerful ultimate best revolutionary mind blowing unbelievable".split())
CONCRETE=re.compile(r"\b(\d[\d,.]*\s?(%|k|m|x|s|m|h)?|\$\d|\d+\s?(second|minute|hour|day|week|month|year)s?)\b",re.I)
YOU=re.compile(r"\b(you|your|you're|youre|yourself)\b",re.I); STAKE=re.compile(r"\b(lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead)\b",re.I); CURIOSITY=re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually)\b",re.I)
def words(t): return re.findall(r"[a-z0-9'%$.]+",t.lower())
def score(t):
 w=words(t); nums=len(CONCRETE.findall(t)); vague=sum(x in VAGUE for x in w); filler=sum(x in FILLER for x in w)
 parts={"SPECIFICITY":max(0,min(100,34+nums*22-vague*16-filler*5)),"ADDRESS":max(0,min(100,26+len(YOU.findall(t))*20+(30 if YOU.search(" ".join(t.split()[:6])) else 0))),"STAKES":max(0,min(100,22+len(STAKE.findall(t))*26+(14 if CONCRETE.search(t) else 0))),"CURIOSITY":max(0,min(100,24+len(CURIOSITY.findall(t))*17+(18 if t.strip().endswith("?") else 0)+(-18 if re.search(r"\b(because|so that|which means)\b",t,re.I) else 0)))}
 n=len(w); parts["BREVITY"]=0 if not n else (100 if 9<=n<=24 else max(30,100-(9-n)*11) if n<9 else max(10,100-(n-24)*7))
 vals=list(parts.values()); verdict=round(.6*sum(vals)/len(vals)+.4*min(vals))
 return {"hook":t.strip(),"properties":parts,"verdict":verdict,"band":"STRONG" if verdict>=72 else "WORKABLE" if verdict>=55 else "WEAK"}
def main():
 a=sys.argv[1:]; js="--json" in a; a=[x for x in a if x!="--json"]
 if "--hook" in a: lines=[a[a.index("--hook")+1]]
 elif a: lines=[x for x in open(a[0],encoding="utf-8").read().splitlines() if x.strip()]
 else: print(__doc__); sys.exit(1)
 out=sorted([score(x) for x in lines],key=lambda x:-x["verdict"])
 if js: print(json.dumps(out,indent=1))
 else:
  for r in out: print(r["verdict"],r["band"],r["properties"],"—",r["hook"])
if __name__=="__main__": main()
