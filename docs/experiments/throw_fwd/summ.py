import json,sys
for f in sys.argv[1:]:
  R=json.load(open(f))["rows"]
  def rate(fn):
    s=[r for r in R if fn(r)]; return round(100*sum(r["ok"] for r in s)/max(1,len(s)))
  out=[]
  for hz in [30,15,8,4]:
    out.append("%dHz p.3/.6/1.2 %d/%d/%d up %d/%d/%d dg %d/%d/%d | sz.2 %d sl.15 %d" % ((hz,)+tuple(rate(lambda r,g=g,v=v:r["hz"]==hz and r["id"]==g+v) for g in ["push","fwdup","diag"] for v in ["0.3","0.6","1.2"])+(100-rate(lambda r:r["hz"]==hz and r["id"]=="slowz0.2"),100-rate(lambda r:r["hz"]==hz and r["id"]=="slow0.15"))))
  print("==",f); print("\n".join(out))
