"""Build conservative point-in-time news candidates from already preserved Alfonso RSS evidence.
Do not use retrospective source scores. Retain every uncertain row in original archive.
Run once per master partition; date boundary for each ticker must be supplied from the
immediately previous partition, or the actual master start date.
"""
import argparse,bisect,collections,datetime as dt,hashlib,json,re
from pathlib import Path
import pyarrow as pa,pyarrow.parquet as pq
def norm(v):return re.sub(r'[^a-z0-9]+',' ',(v or '').lower()).strip()
def date(s):return dt.date.fromisoformat(str(s)[:10])
ALIAS={
'AMZN':('amazon',r'\bAmazon\b',r'\b(?:Amazon\.com|AWS|Prime|Bezos|shares?|stock|retail|cloud|e.commerce|company|warehouse|delivery|earnings|shopping|seller|Alexa|Kindle|workers?|revenue|business|marketplace|subscription)\b'),
'AAPL':('apple',r'\bApple\b',r'\b(?:Apple Inc|iPhone|iPad|MacBook|Mac|iOS|App Store|Cook|stock|shares?|AirPods|Watch|Safari|developer|software|hardware|app|technology|tech|privacy|product|device|service|earnings|revenue|company|patent)\b'),
'TSLA':('tesla',r'\bTesla\b',r'\b(?:Tesla Inc|Musk|vehicle|electric|EV|battery|car|model [3SXY]|gigafactory|stock|shares?|automaker|company|motor|factory|truck|delivery|autopilot|earnings|revenue|charging)\b'),
'INTC':('intel',r'\bIntel\b',r'\b(?:Intel Corporation|chip|processor|CPU|semiconductor|Core|AMD|stock|shares?|Xeon|laptop|computer|earnings|revenue|company|manufacturing|foundry|graphics|hardware)\b'),
'NVDA':('nvidia',r'\bNvidia\b',None),
'MSFT':('microsoft',r'\bMicrosoft\b',None),
'META':('meta',r'\bMeta Platforms\b',None),
'GOOGL':('alphabet',r'\bAlphabet\b',r'\b(?:Alphabet Inc|Google|stock|shares?|earnings|revenue|company|CEO|market cap)\b'),
'COST':('costco',r'\bCostco\b',None),
'ADBE':('adobe',r'\bAdobe\b',r'\b(?:Adobe Inc|Photoshop|Creative Cloud|Acrobat|Illustrator|PDF|Premiere|software|stock|shares?|company|earnings|revenue|digital|Flash|Reader)\b'),
'AMD':('advanced micro devices',r'\b(?:AMD|Advanced Micro Devices)\b',r'\b(?:Advanced Micro Devices|chip|processor|CPU|GPU|Ryzen|Radeon|Intel|Nvidia|semiconductor|computer|graphics|stock|shares?|earnings|revenue|company|laptop|server|gaming|hardware)\b'),
'QCOM':('qualcomm',r'\bQualcomm\b',None),
'CSCO':('cisco',r'\bCisco\b',r'\b(?:Cisco Systems|network|router|security|software|Webex|stock|shares?|company|earnings|revenue|technology|tech|switch|cloud)\b'),
'AVGO':('broadcom',r'\bBroadcom\b',None),
'PANW':('palo alto networks',r'\bPalo Alto Networks\b',None),
'AMGN':('amgen',r'\bAmgen\b',None),
'REGN':('regeneron pharmaceuticals',r'\bRegeneron\b',None),
}
def candidate(source,master,lower,output,prior=None):
  pf=pq.ParquetFile(master); fields=['ticker','trade_date','company','sec_cik','recovery_sec_cik','recovery_news_events_json']
  titlefields=[n for n in pf.schema_arrow.names if ('news' in n and 'title' in n and 'latest' in n)]
  rows=pq.read_table(master,columns=fields+titlefields).to_pylist(); mapping=collections.defaultdict(list)
  for r in rows:
    if r['ticker'] in ALIAS:mapping[r['ticker']].append(r)
  for xs in mapping.values():xs.sort(key=lambda r:r['trade_date'])
  if not mapping:return {}
  lower=date(lower); upper=max(r['trade_date'] for xs in mapping.values() for r in xs)
  prior=prior or {}; events=[];seen=set(); counts=collections.Counter()
  # Existing recovery JSON is checked again by original merge routine; baseline latest titles
  # independently prevent re-adding an exact known headline on the assigned date.
  for batch in pq.ParquetFile(source).iter_batches(columns=['source_tickers','publication_date','publication_raw','title','metadata_json','revision','source_file','source','row_group','row_in_group'],batch_size=8192):
    for r in batch.to_pylist():
      pub=date(r['publication_date'])
      if pub<lower or pub>=upper:continue
      ticker=r['source_tickers'][0] if len(r['source_tickers'] or [])==1 else None
      if ticker not in mapping:counts['no_master_ticker']+=1;continue
      dates=[x['trade_date'] for x in mapping[ticker]]
      if ticker in prior and pub<date(prior[ticker]):continue
      ix=bisect.bisect_right(dates,pub)
      if ix==len(dates):counts['next_partition_required']+=1;continue
      target=mapping[ticker][ix];meta=json.loads(r['metadata_json']);title=r['title'] or ''
      if meta.get('ticker')!=ticker or str(meta.get('pub_date'))[:10]!=pub.isoformat() or not title.strip():counts['invalid_source_metadata']+=1;continue
      company,pattern,context=ALIAS[ticker]
      if not re.search(r'\b'+re.escape(company)+r'\b',norm(target['company'])):counts['master_issuer_mismatch']+=1;continue
      # Title from Google RSS normally has publisher as final suffix; retain exact original title.
      title_main,sep,publisher=title.rpartition(' - ')
      if not sep:title_main,publisher=title,''
      if ticker=='META' and pub<dt.date(2021,10,28):counts['historical_name_unresolved']+=1;continue
      if not re.search(pattern,title_main,re.I) or (context and not re.search(context,title_main,re.I)):
        counts['insufficient_title_issuer_evidence']+=1;continue
      if ticker=='TSLA' and re.search(r'\bNikola Tesla\b',title_main,re.I):counts['ambiguous_name']+=1;continue
      url=meta.get('rss_url') or ''
      if not url.startswith('https://news.google.com/rss/articles/'):counts['invalid_rss_locator']+=1;continue
      if any(norm(target.get(n)) in {norm(title),norm(title_main)} for n in titlefields if target.get(n)):
        counts['already_present_latest_title']+=1;continue
      n=norm(title_main);event_id=hashlib.sha256((ticker+'|'+pub.isoformat()+'|'+n).encode()).hexdigest()
      if event_id in seen:counts['duplicate_source_title']+=1;continue
      seen.add(event_id)
      provenance=[dict(source='alfonso_news',event_key=meta.get('hash') or event_id,original_title=title,original_publication_date=pub.isoformat(),url=url,publisher=publisher,revision=r['revision'],source_file=r['source_file'],publication_raw=r['publication_raw'])]
      events.append(dict(ticker=ticker,trade_date=target['trade_date'],pub=pub,event_id=event_id,title=title_main,normtitle=n,url=url,publisher=publisher,disposition='eligible_source_tag_and_direct_named_historical_issuer',historical_company=target['company'],historical_cik=None,direct_evidence='source tag + company on same stock date + direct headline name/context',attribution_correction='source_tag_verified_named_company',original_source_tickers=json.dumps([ticker]),provenance=json.dumps(provenance,ensure_ascii=False)))
  counts['eligible_unique_candidates']=len(events)
  if events:pq.write_table(pa.Table.from_pylist(events),output,compression='zstd')
  return dict(counts)
if __name__=='__main__':
  p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('master');p.add_argument('--lower',required=True);p.add_argument('--output',required=True);p.add_argument('--prior-by-ticker');a=p.parse_args()
  print(json.dumps(candidate(a.source,a.master,a.lower,a.output,json.loads(Path(a.prior_by_ticker).read_text()) if a.prior_by_ticker else None)))
