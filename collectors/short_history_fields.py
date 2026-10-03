"""One-calendar-month short-interest comparison from published FINRA files."""
import csv,gzip,io,re,time
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd


def apply_short_history(frame, client):
    current_date=client.short_meta.get('source_asof')
    if not current_date or not client.short:return frame
    current=pd.Timestamp(current_date)
    prior=current-pd.DateOffset(months=1)
    query={'custom_month[month]':f'{prior.month:02d}','custom_year[year]':str(datetime.now(timezone.utc).year-prior.year)}
    remaining=client.deadline-time.monotonic()
    if remaining<=0:return frame
    try:
        response=client.http.get('https://www.finra.org/finra-data/browse-catalog/equity-short-interest/files',params=query,timeout=min(8,remaining))
        response.raise_for_status()
        stamps=set(re.findall(r'https://cdn\.finra\.org/equity/otcmarket/biweekly/shrt(\d{8})\.csv',response.text))
        eligible=[s for s in stamps if s.startswith(prior.strftime('%Y%m')) and datetime.strptime(s,'%Y%m%d').date()<current.date()]
        if not eligible:raise ValueError('No prior-month published file')
        stamp=min(eligible,key=lambda s:(abs(datetime.strptime(s,'%Y%m%d').day-prior.day),s))
        url='https://cdn.finra.org/equity/otcmarket/biweekly/shrt'+stamp+'.csv'
        path=client.root/'finra'/('shrt'+stamp+'.csv.gz');path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            remaining=client.deadline-time.monotonic()
            if remaining<=0:return frame
            response=client.http.get(url,timeout=min(8,remaining));response.raise_for_status()
            if len(response.content)>6_000_000:raise ValueError('FINRA file too large')
            with gzip.open(path,'wb') as handle:handle.write(response.content)
        with gzip.open(path,'rt',encoding='utf-8-sig') as handle:raw=handle.read()
        dialect=csv.Sniffer().sniff(raw[:4000],delimiters=',|\t')
        rows={r['symbolCode']:r for r in csv.DictReader(io.StringIO(raw),dialect=dialect) if r.get('symbolCode')}
        from field_enrichment import number,symbol
        for index,row in frame.iterrows():
            ticker=symbol(row);a=number(client.short.get(ticker,{}).get('currentShortPositionQuantity'));b=number(rows.get(ticker,{}).get('currentShortPositionQuantity'))
            meta={'source':'FINRA previous calendar month short interest','source_url':url,'source_asof':datetime.strptime(stamp,'%Y%m%d').date().isoformat(),'current_settlement':current_date,'current_source_url':client.short_meta.get('source_url'),'fetched_at':datetime.now(timezone.utc).isoformat(),'raw_file':client.reference(path),'unit':'shares','benchmark_status':'SOURCE_VERIFIED_NO_FINVIZ_HISTORY_COMPARATOR','publication_status':'PUBLISHED_ARCHIVE_LINK_OBSERVED'}
            client.replace(frame,index,ticker,'Short Interest Previous Month',b,meta,'finra_closest_settlement_previous_calendar_month_v1')
            client.replace(frame,index,ticker,'Short Interest Change %',100*(a-b)/b if a is not None and b is not None and b>0 else None,{**meta,'unit':'percentage_points','current_short_shares':a,'previous_month_short_shares':b},'current_vs_previous_calendar_month_short_shares_v1')
            if b is not None:frame.loc[index,'Short Interest Previous Month Date']=meta['source_asof']
    except Exception as error:
        client.errors.append({'source':'FINRA short history','status':'SOURCE_UNAVAILABLE','error_type':type(error).__name__})
    return frame
