"""Alpaca SIP after-hours calculations."""
from datetime import datetime
_PRICE_EXCLUDE={'P','W','U','M','Q','9','C','H','N','R','V','Z','4','7','G'}
_VOLUME_EXCLUDE={'M','Q','9'}
def summarize_sip_after_hours(trades, session_close, session_end, regular_close, complete):
    if not complete:
        return {'close':None,'change_pct':None,'volume':None,'status':'INCOMPLETE_PAGINATION'}
    records=[]
    for t in trades:
        timestamp=datetime.fromisoformat(t['t'].replace('Z','+00:00'))
        if session_close<=timestamp<session_end:
            records.append((timestamp,t))
    records.sort(key=lambda p:p[0])
    closing_volume=0;extended_volume=0;price_trade=None
    for stamp,t in records:
        conditions=set(t.get('c',[]))
        if not conditions&_VOLUME_EXCLUDE:
            if '6' in conditions:
                closing_volume+=t['s']
            elif conditions&{'T','U'}:
                extended_volume+=t['s']
        if 'T' in conditions and not conditions&_PRICE_EXCLUDE and t['p']>0:
            price_trade=(stamp,t)
    close=price_trade[1]['p'] if price_trade else None
    return {'close':close,'change_pct':100*(close/regular_close-1) if close is not None and regular_close and regular_close>0 else None,'volume':extended_volume,'extended_volume':extended_volume,'closing_auction_volume':closing_volume,'price_asof':price_trade[0].isoformat() if price_trade else None,'status':'OK' if price_trade else 'NO_ELIGIBLE_EXTENDED_PRICE','definition':'post-close-SIP-extended-T/U-volume-excluding-auction; odd-lot extended trades included; last-T-price-including-odd-lots','source':'Alpaca historical SIP trades'}

def apply_sip_after_hours(frame, client, *, max_seconds=35, max_requests=12):
    """Bounded existing-client requests. Incomplete symbol batches never applied."""
    import os,time
    import pandas as pd
    key,secret=os.environ.get('ALPACA_API_KEY'),os.environ.get('ALPACA_SECRET_KEY')
    if not key or not secret:
        return frame
    close=pd.Timestamp(client.market_close).tz_convert('UTC')
    # Normal session postmarket ends at20ET; early-close postmarket ends17ET.
    ny=close.tz_convert('America/New_York')
    session_end=pd.Timestamp(str(client.target)+(' 17:00' if ny.hour<16 else ' 20:00'),tz='America/New_York').tz_convert('UTC')
    end=min(client.cutoff,pd.Timestamp.now(tz='UTC')-pd.Timedelta(minutes=16),session_end)
    if end<=close:
        return frame
    deadline=min(client.deadline,time.monotonic()+max_seconds)
    tickers=list(dict.fromkeys(str(r.get('Ticker') or r.get('Yahoo Ticker') or '').upper().replace('-','.') for _,r in frame.iterrows()))
    headers={'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}
    count=0;by_symbol={};failed={}
    for offset in range(0,len(tickers),25):
        batch=tickers[offset:offset+25]
        records={};complete=False;pages=[]
        params={'symbols':','.join(t.replace('.','-') for t in batch),'feed':'sip','start':close.isoformat(),'end':end.isoformat(),'limit':10000,'sort':'asc'}
        for page in range(3):
            if count>=max_requests or time.monotonic()>=deadline:break
            count+=1
            # Shared client records raw response and honors its own global deadline.
            original_deadline=client.deadline
            try:
                client.deadline=min(client.deadline,deadline)
                response=client.request('https://data.alpaca.markets/v2/stocks/trades',params=params,headers=headers,name=f'alpaca_after_hours_{offset}_{page}')
            finally:
                client.deadline=original_deadline
            if response is None:break
            data,meta=response;pages.append(meta)
            for ticker,rows in (data.get('trades') or {}).items():records.setdefault(ticker.replace('-','.'),[]).extend(rows)
            token=data.get('next_page_token')
            if not token:complete=True;break
            params['page_token']=token
        if not complete:
            for t in batch:failed[t]={'source':'Alpaca historical SIP trades','status':'INCOMPLETE_PAGINATION','request_pages':pages}
            continue
        for t in batch:by_symbol[t]=(records.get(t,[]),{'source':'Alpaca historical SIP trades','source_asof':end.isoformat(),'request_pages':pages,'session_close':close.isoformat(),'session_end':session_end.isoformat(),'includes_odd_lot_trades':True,'source_response_contains_closing_auction_trades':True,'display_volume_excludes_closing_auction':True,'complete_pagination':True,'session_complete':end>=session_end})
    for index,row in frame.iterrows():
        t=str(row.get('Ticker') or row.get('Yahoo Ticker') or '').upper().replace('-','.')
        if t not in by_symbol:
            if t in failed:client.errors.append({'ticker':t,**failed[t]})
            continue
        rows,meta=by_symbol[t]
        regular_close=row.get('Price')
        try:regular_close=float(regular_close)
        except (TypeError,ValueError):regular_close=None
        summary=summarize_sip_after_hours(rows,close.to_pydatetime(),end.to_pydatetime(),regular_close,True)
        for field,keyname,unit in [('After-Hours Volume','volume','shares'),('After-Hours Close','close','USD'),('After-Hours Change','change_pct','percentage_points')]:
            candidate=summary[keyname]
            if field!='After-Hours Volume' and candidate is None:continue
            definition='sip_postclose_extended_TU_volume_excluding_auction_v2' if field=='After-Hours Volume' else 'sip_last_extended_T_price_including_odd_lots_v1' if field=='After-Hours Close' else 'sip_last_extended_T_price_vs_regular_close_v1'
            client.replace(frame,index,t,field,candidate,{**meta,'unit':unit,'last_price_timestamp':summary['price_asof'],'regular_close':regular_close,'volume_components':{'closing_auction':summary['closing_auction_volume'],'extended':summary['extended_volume']}},definition,period_end=str(client.target))
        frame.loc[index,'After-Hours Source']='Alpaca historical SIP extended hours T/U trades (odd lots included; closing auction excluded)'
    return frame
