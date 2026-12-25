import json,re,collections,sys
import pyarrow.parquet as pq
from drive_access import BacktestDrive
from intake_runner import gate,send
from pathlib import Path
import tempfile
PAIRS=[
("2021-06","1JYMsWg9pxTlLAMaUzkEZZKpS4Twn51UW","1ggNe5OQDGt_Uk6yzx7IZD5voKQ9phCZj"),
("2023-05","1w1dJkIhbLpN-hxL5avomLus1WRPTH5nS","1ZbkNJke6S2vFDHtgabRkdtoV2ogx-nqv"),
("2026-04","1y5xThzUDDD5MSk8k83E7PBbAWPZgXABG","1hGZpxX2MgIRiGidaNFcDoeBMTwU8JF6y")]
def norm(s):return " ".join(s.casefold().split())
def titles(v):
    if isinstance(v,str):
        s=v.strip()
        if s.startswith(("[","{")):
            try:return titles(json.loads(s))
            except (ValueError,TypeError):pass
        return [s] if s and len(s)<=1000 else []
    if isinstance(v,list):return [t for x in v for t in titles(x)]
    if isinstance(v,dict):return [t for k,x in v.items() if re.search(r"title|headline|^events$|^news$",str(k),re.I) for t in titles(x)]
    return []
def load(d,id):
    with d.open(id) as f:
        p=pq.ParquetFile(f); cols=p.schema_arrow.names
        tick=next((x for x in cols if x.lower() in ("ticker","symbol","stock_symbol")),None)
        date=next((x for x in cols if x.lower() in ("date","trading_date","trade_date","snapshot_date","as_of_date")),None)
        tc=[x for x in cols if re.search(r"(news.*(title|headline)|(title|headline).*news|^latest_title|^latest_headline|^news_events$|^news$|^events$)",x,re.I) and not re.search(r"count|url|source|publisher|days|score",x,re.I)]
        if not tick or not date or not tc:raise ValueError(json.dumps({"ticker":tick,"date":date,"title_columns":tc,"schema":cols[:120]}))
        rows=collections.defaultdict(set); snaps=0
        for batch in p.iter_batches(columns=[tick,date]+tc,batch_size=4096):
            for row in batch.to_pylist():
                t=str(row[tick] or "").upper().strip(); day=str(row[date] or "")[:10]
                if not t or not re.fullmatch(r"\d{4}-\d\d-\d\d",day):continue
                k=(t,day); rows[k].update(norm(s) for c in tc for s in titles(row.get(c)));snaps+=1
        return rows,{"ticker_field":tick,"date_field":date,"title_fields":tc,"rows":snaps}
def main():
    d=BacktestDrive();out={"scope":"Nano through Mid complete monthly lite, identical ticker and date; title snapshots only, no article archive or inferred publication dates","months":[]}
    selected=[p for p in PAIRS if p[0]==sys.argv[1]]
    if len(selected)!=1:raise ValueError('Unknown month')
    for month,full,trim in selected:
        try:
            a,am=load(d,full);b,bm=load(d,trim); keys=a.keys()&b.keys()
            c=collections.Counter()
            for k in keys:
                x,y=a[k],b[k]
                c["matched_ticker_dates"]+=1
                c["full_with_title"]+=bool(x);c["trim_with_title"]+=bool(y)
                c["full_titles"]+=len(x);c["trim_titles"]+=len(y)
                c["shared_titles"]+=len(x&y);c["full_only_titles"]+=len(x-y);c["trim_only_titles"]+=len(y-x)
                c["full_title_trim_empty"]+=bool(x and not y)
            out["months"].append({"month":month,"full_schema":am,"trim_schema":bm,"counts":dict(c)})
        except Exception as e:out["months"].append({"month":month,"error":type(e).__name__+": "+str(e)[:3000]})
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/("same_ticker_audit_"+sys.argv[1]+".json");p.write_text(json.dumps(out,indent=2));send(gate(),p)
    print(json.dumps(out))
    if any("error" in m for m in out["months"]): raise SystemExit(2)
if __name__=="__main__":main()
