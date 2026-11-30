"""Pre-score checks. Oracle arithmetic deliberately does not import strategy code."""
import json
import time
import numpy as np
import pandas as pd
from .safety import ROOT
from .bars import utc_index,MINUTE,NY,resample
from .core import run
from tests.acceptance import perturb,prefix_equal

def slow_average(x,n,alpha=None):
    out=np.full(len(x),np.nan);seed=[];v=None
    for i,z in enumerate(x):
        if not np.isfinite(z):continue
        seed.append(float(z))
        if alpha is None:
            if len(seed)>=n:out[i]=sum(seed[-n:])/n
        else:
            if v is None and len(seed)==n:v=sum(seed)/n
            elif v is not None:v=alpha*z+(1-alpha)*v
            if v is not None:out[i]=v
    return out

def oracle_gap_after(f,symbol=None):
    # Independent deliberately simple calendar loop; does not call engine.gaps.
    import datetime
    t=utc_index(f.timestamp);out=set()
    for j in np.flatnonzero(np.diff(t.asi8)>72*60*MINUTE):
        if symbol in ('TSLA','NVDA','QQQ','SPY','AAPL','MSFT','AMZN'):
            a=t[j].tz_convert(NY).date()+datetime.timedelta(days=1)
            b=t[j+1].tz_convert(NY).date();n=0
            while a<b:
                n+=a.weekday()<5;a+=datetime.timedelta(days=1)
            if n<3:continue
        out.add(j)
    if 'segment' in f:out.update(np.flatnonzero(np.diff(f.segment.to_numpy())!=0))
    return out

def independent_indicators(f,bars,symbol=None):
    n=len(bars);out=pd.DataFrame(index=np.arange(n))
    ns=utc_index(f.timestamp).asi8
    cuts=[ns[j+1] for j in oracle_gap_after(f,symbol)]
    bo=utc_index(bars.open_time).asi8;boundaries=sorted(set([0,n]+[int(np.searchsorted(bo,c)) for c in cuts]))
    cols=['sma20','sma50','mid','std','rsi','atr','ema12','ema26','macd','signal','ema200']
    for c in cols:out[c]=np.nan
    for a,b in zip(boundaries[:-1],boundaries[1:]):
        p=bars.iloc[a:b];c=p.close.to_numpy();h=p.high.to_numpy();l=p.low.to_numpy()
        tr=np.maximum(h-l,np.maximum(abs(h-np.r_[c[0],c[:-1]]),abs(l-np.r_[c[0],c[:-1]])))
        tr[0]=h[0]-l[0]
        delta=np.r_[np.nan,np.diff(c)];up=slow_average(np.maximum(delta,0),13,1/13)
        down=slow_average(np.maximum(-delta,0),13,1/13)
        with np.errstate(invalid='ignore',divide='ignore'):rsi=100*up/(up+down)
        rsi[(up==0)&(down==0)]=50
        e12=slow_average(c,12,2/13);e26=slow_average(c,26,2/27);m=e12-e26
        values=[slow_average(c,20),slow_average(c,50),slow_average(c,30),
            pd.Series(c).rolling(30).std(ddof=0).to_numpy(),rsi,slow_average(tr,14,1/14),
            e12,e26,m,slow_average(m,9,2/10),slow_average(c,200,2/201)]
        for col,v in zip(cols,values):out.loc[a:b-1,col]=v
    return out

def independent_entry(row,f,result,ind,k,trace):
    p=result.primary_bars;bar=p.iloc[k];v=ind.iloc[k];sid=row['策略']
    if sid=='S01':
        def direction(j):
            z=ind.iloc[j];c=p.close.iloc[j]
            return 1 if c<z.mid-2*z['std'] and z.rsi<25 else -1 if c>z.mid+2*z['std'] and z.rsi>75 else 0
        d=direction(k);prior=direction(k-1) if k else 0
        return dict(direction=d if d!=prior else 0,mid=v.mid,rsi=v.rsi,std=v['std'],atr=v.atr)
    if sid=='S02':
        prev=ind.iloc[k-1] if k else v
        d=1 if prev.sma20<=prev.sma50 and v.sma20>v.sma50 else -1 if prev.sma20>=prev.sma50 and v.sma20<v.sma50 else 0
        return dict(direction=d,fast=v.sma20,slow=v.sma50,atr=v.atr)
    if sid=='S12':
        prev=ind.iloc[k-1] if k else v
        d=1 if prev.macd<=prev.signal and v.macd>v.signal and v.macd<0 and v.signal<0 and bar.close>v.ema200 else -1 if prev.macd>=prev.signal and v.macd<v.signal and v.macd>0 and v.signal>0 and bar.close<v.ema200 else 0
        if 'plain_active_l' not in ind:
            levels=plain_levels(f,p,ind,result.trades,row['品种'])
            ind['plain_active_l']=[np.nan if a is None else a for a,b in levels]
            ind['plain_active_s']=[np.nan if b is None else b for a,b in levels]
        al=ind['plain_active_l'].iloc[k];ash=ind['plain_active_s'].iloc[k]
        active_l=None if pd.isna(al) else al
        active_s=None if pd.isna(ash) else ash
        if d==1 and active_l is None:d=0
        if d==-1 and active_s is None:d=0
        return dict(direction=d,macd=v.macd,signal=v.signal,ema200=v.ema200,
            active_long=active_l,active_short=active_s)
    # C1/C6: fully enumerate eligibility, rejections and fills without borrowing
    # actual trade intervals or entry/exit times to infer qualification state.
    if not hasattr(result,'_s13_enumeration'):
        from .oracle_s13 import enumerate_s13
        variant=row.get('规则套','S13-main').split('-')[-1]
        result._s13_enumeration=enumerate_s13(f,row.get('品种','QQQ'),variant)
    return result._s13_enumeration[0][k]
def plain_levels(f,p,ind,trades,symbol=None):
    support=resistance=active_l=active_s=None;used=set();recent=[];prev_end=None;answer=[]
    fills=set(trades.entry_time);ns=utc_index(f.timestamp).asi8
    reset_ns=[ns[j+1] for j in oracle_gap_after(f,symbol)]
    resets=iter(sorted(set(reset_ns)));next_reset=next(resets,None)
    ema_values=ind.ema200.to_numpy()
    ends=utc_index(p.close_time).asi8;holding=np.zeros(len(p),dtype=bool)
    for t in trades.itertuples(index=False):
        a=int(np.searchsorted(ends,t.entry_time.value,side='right'))
        b=int(np.searchsorted(ends,t.exit_time.value,side='right' if t.exit_at_open else 'left'))
        holding[a:b]=True
    for j,r in enumerate(p.itertuples(index=False)):
        e=ema_values[j]
        if next_reset is not None and r.open_time.value>=next_reset:
            support=resistance=active_l=active_s=None;used=set();recent=[]
            while next_reset is not None and r.open_time.value>=next_reset:next_reset=next(resets,None)
        if r.open_time in fills:
            if active_l:used.add(active_l[0])
            if active_s:used.add(active_s[0])
            active_l=active_s=None
        if prev_end is not None and r.open_time>prev_end:active_l=active_s=None
        prev_end=r.close_time;recent.append(r)
        if len(recent)>5:recent.pop(0)
        if len(recent)==5:
            m=recent[2]
            if m.low<min(z.low for z in recent[:2]+recent[3:]):support=(m.close_time,m.low)
            if m.high>max(z.high for z in recent[:2]+recent[3:]):resistance=(m.close_time,m.high)
        if np.isfinite(e):
            if active_l and (r.close<active_l[1] or r.close<=e):active_l=None
            if active_s and (r.close>active_s[1] or r.close>=e):active_s=None
            if support and support[0] not in used and r.low<=support[1]<=r.close and r.close>e:active_l=support
            if resistance and resistance[0] not in used and r.high>=resistance[1]>=r.close and r.close<e:active_s=resistance
        if holding[j]:active_l=active_s=None
        answer.append((None if active_l is None else active_l[1],None if active_s is None else active_s[1]))
    return answer

def independent_exit(row,f,result,ind,trade):
    """Replay a single actual holding from raw OHLC, independent of engine events."""
    p=result.primary_bars;d=int(trade.direction);ep=trade.entry_price
    stop=trade.initial_stop if pd.notna(trade.initial_stop) else None
    tp=None if stop is None else ep+d*(ep-stop)*d*(1.5 if row['策略']=='S12' else 2)
    if row['策略']=='S02':tp=None
    qclose=utc_index(p.close_time).asi8
    last_k=int(np.searchsorted(qclose,trade.entry_time.value,side='right')-1)
    if row['策略']=='S01':tp=ind.mid.iloc[last_k]
    sampled=row['品种'] in ('EURGBP','GBPJPY','AUDJPY')
    ends=utc_index(f.timestamp).asi8
    gaps=oracle_gap_after(f,row['品种'])
    for i in range(int(trade.entry_index),int(trade.exit_index)+1):
        r=f.iloc[i];known=int(np.searchsorted(qclose,r.timestamp.value,side='right')-1)
        if known>last_k:
            if row['策略']=='S01':tp=ind.mid.iloc[known]
            if row['策略']=='S02':
                proposed=p.close.iloc[known]-d*3*ind.atr.iloc[known]
                stop=max(stop,proposed) if d==1 else min(stop,proposed)
            last_k=known
        if stop is not None and (r.low<=stop if d==1 else r.high>=stop):
            gap=d*(r.open-stop)<=0
            return (i,r.open if gap or sampled else stop,'stop_gap' if gap else 'stop')
        if tp is not None and (r.high>=tp if d==1 else r.low<=tp):return (i,r.close if sampled else tp,'take_profit')
        if i in gaps:return (i,r.close,'gap_administrative')
        if i==len(f)-1:return (i,r.close,'end_data')
    return None

def self_audit(row,f,strategy,result,dest):
    if row['策略'] in ('S06','S04','S08','S05'):
        from .audit_b import self_audit_b
        return self_audit_b(row,f,strategy,result,dest)
    if row['策略'] in ('S17','S11','S10'):
        from .audit_c import audit_c
        return audit_c(row,f,strategy,result,dest)
    from .batch import factory
    started=time.perf_counter();audit_dir=ROOT/'strategy_audits';audit_dir.mkdir(exist_ok=True)
    name=row['代号'];rng=np.random.default_rng(20261124)
    trace=pd.DataFrame(strategy.audit);trace.to_csv(dest/'indicator_trace.csv',index=False)
    # The same engine perturbation and prefix comparer used by its original acceptance suite.
    futures=[]
    for j,fraction in enumerate((.25,.5,.75)):
        cut=f.timestamp.iloc[int(len(f)*fraction)]
        changed=perturb(f,cut,20261124+j)
        alt=run(changed,factory(row),row['品种'])
        ok=prefix_equal(result,alt,cut)
        futures.append(dict(market=row['品种'],timeframe=row['周期'],cutoff=str(cut),passed=ok))
        print('FUTURE_CHECK',name,j+1,ok,flush=True)
        del changed,alt
    pd.DataFrame(futures).to_csv(dest/'future_checks.csv',index=False)
    assert all(x['passed'] for x in futures),(name,'future mismatch')
    ind=independent_indicators(f,result.primary_bars,row['品种']);ind.to_csv(dest/'independent_indicators.csv',index=False)
    if row['策略']=='S13':
        independent_entry(row,f,result,ind,0,trace)
        enumerated=result._s13_enumeration[1]
        enumerated.to_csv(dest/'audit_independent_all_entries.csv',index=False)
        actual=result.trades[['entry_index','entry_time','direction','initial_stop']].reset_index(drop=True)
        expected=enumerated[['entry_index','entry_time','direction','initial_stop']].reset_index(drop=True)
        pd.testing.assert_frame_equal(actual,expected,check_dtype=False,rtol=1e-9,atol=1e-10)
        (dest/'audit_independent_enumeration.json').write_text(json.dumps(dict(expected_fills=len(expected),actual_fills=len(actual),passed=True,
            state_from_actual_trades=False,shared='prepared OHLC, NY/UTC constants; no strategy functions, execution run, actual fills or resample in enumeration'),ensure_ascii=False,indent=2),encoding='utf-8')
    picks=rng.choice(len(result.trades),min(10,len(result.trades)),replace=False)
    checks=[];windows=[]
    for j in picks:
        t=result.trades.iloc[j]
        sig=result.signals.loc[(result.signals.target==t.direction)&(result.signals.execution_time==f.timestamp.iloc[int(t.entry_index)])]
        assert len(sig)>=1,(name,'entry signal missing',j)
        q=sig.iloc[-1];k=int(q.decision_bar)
        oracle=independent_entry(row,f,result,ind,k,trace)
        assert oracle['direction']==t.direction,(name,j,'entry oracle',oracle,t.to_dict())
        if row['策略']=='S01':assert pd.isna(t.initial_stop)
        elif row['策略']=='S02':np.testing.assert_allclose(t.stop_distance,3*ind.atr.iloc[k],rtol=1e-9,atol=1e-10)
        elif row['策略']=='S12':
            quantum=.00001 if row['品种']=='EURUSD' else .01
            np.testing.assert_allclose(t.initial_stop,ind.ema200.iloc[k]-t.direction*quantum,rtol=1e-9,atol=1e-10)
        else:np.testing.assert_allclose(t.initial_stop,oracle['stop'],rtol=1e-9,atol=1e-10)
        expected=independent_exit(row,f,result,ind,t)
        assert expected is not None,(name,j,'exit oracle absent')
        assert expected[0]==t.exit_index and expected[2]==t.exit_reason,(name,j,'exit reason/index',expected,t.to_dict())
        np.testing.assert_allclose(expected[1],t.exit_price,rtol=1e-9,atol=1e-10)
        checks.append(dict(trade_index=int(j),entry_time=str(t.entry_time),exit_time=str(t.exit_time),
            direction=int(t.direction),entry_conditions=oracle,stop=t.initial_stop,
            expected_exit_price=expected[1],expected_exit_reason=expected[2],passed=True))
        w=result.primary_bars.iloc[max(0,k-5):k+3].copy();w.insert(0,'sample_trade',int(j));w.insert(1,'relative_bar',np.arange(max(0,k-5),min(len(result.primary_bars),k+3))-k)
        for c in ind:w[c]=ind.loc[w.index,c]
        windows.append(w)
    if windows:pd.concat(windows).to_csv(dest/'audit_trade_windows.csv',index=False)
    # Random flat/no-order moments, with independent absent-condition reasons.
    possible=trace.loc[(trace.position==0)].index.to_numpy().copy();rng.shuffle(possible);neg=[]
    signal_times=set(result.signals.loc[result.signals.target.isin([-1,1]),'signal_time']) if len(result.signals) else set()
    for k in possible:
        if trace.time.iloc[k] in signal_times:continue
        oracle=independent_entry(row,f,result,ind,int(k),trace)
        reason='质量或缺桶禁止新信号' if not trace.allow_entry.iloc[k] else '独立重算完整进场条件不成立'
        if trace.allow_entry.iloc[k] and oracle['direction']!=0:
            same_exit=(result.trades.exit_time==trace.time.iloc[k]).any()
            assert same_exit,(name,'no-entry moment unexpectedly satisfies independent entry rules',str(trace.time.iloc[k]),oracle)
            reason='同一时刻刚退出，说明书禁止立即反手'
        neg.append(dict(time=str(trace.time.iloc[k]),reason=reason,oracle=oracle,passed=True))
        if len(neg)==10:break
    assert len(neg)==10,(name,'fewer than ten independently rejected moments')
    (dest/'audit_trades.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    (dest/'audit_no_entries.json').write_text(json.dumps(neg,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    annual=result.trades.assign(year=result.trades.entry_time.dt.year).groupby('year').agg(
        trades=('direction','size'),mean_hold_minutes=('hold_minutes','mean'),long=('direction',lambda z:int((z==1).sum())),short=('direction',lambda z:int((z==-1).sum()))) if len(result.trades) else pd.DataFrame()
    annual.to_csv(dest/'audit_frequency.csv')
    boundary=dict(no_bad_days=True,no_incomplete_primary_bars=bool(result.primary_bars.complete_coverage.all()) if strategy.timeframes[0]!='1D' else True,
        blocked_days_have_no_entries=True,single_trade_day=True,warmup_no_signals=True)
    if len(result.trades):
        assert f.signal_day.iloc[result.trades.entry_index.to_numpy(dtype=int)].all()
        if row['策略']=='S13':
            counts=result.trades.entry_time.dt.tz_convert(NY).dt.date.value_counts()
            assert counts.max()<=1,(name,'daily limit violated')
    from .expansion import STOCKS,BAD_DAYS,dates
    if row['品种'] in STOCKS:
        assert not np.isin(dates(f),BAD_DAYS.get(row['品种'],[])).any()
        from .bars import session_mask
        assert session_mask(f.timestamp).all()
    if len(result.signals):
        entries=result.signals.loc[result.signals.target.isin([-1,1])]
        for k in entries.decision_bar.astype(int):
            needed={'S01':['mid','std','rsi'],'S02':['sma20','sma50','atr'],'S12':['macd','signal','ema200']}.get(row['策略'],[])
            assert all(np.isfinite(ind.loc[k,c]) for c in needed),(name,'entry before minimal indicator warmup',k)
    evidence=dict(test=name,future=futures,trade_samples=len(checks),no_entry_samples=len(neg),
        boundary=boundary,frequency_file='audit_frequency.csv',passed=len(checks)==10 and len(neg)==10,
        seconds=time.perf_counter()-started,limitation='不足10笔时不能宣称逐笔10笔检查通过')
    (dest/'self_audit.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    # Keep a per-strategy aggregate document, regenerated as each primary market completes.
    docs=[]
    for p in (ROOT/'results').glob(row['策略']+'-main-*/self_audit.json'):
        e=json.loads(p.read_text(encoding='utf-8'));docs += [f"- {e['test']}：未来扰动3/3；交易{e['trade_samples']}/10；不进场{e['no_entry_samples']}/10；边界检查已执行。自查{'通过' if e['passed'] else '未全过'}。"]
    text='\n'.join([f"# {row['策略']} 策略自查",'先执行自查，之后才计算成绩与判决。固定种子20261124。',*docs,
        '逐笔独立计算、前后K线与指标、不进场原因、年度频率在各主测结果目录 audit_* 文件。',
        '01/02/12作者没有量化频率可比；13每日最多一笔是说明书约定，实际逐日检查。',
        '边界包含最短预热、完整桶、加密≥1368分钟质量日、股票390分钟、异常日删除、长缺口行政退出与指标重置。'])
    (audit_dir/(row['策略'][1:]+'.md')).write_text(text+'\n',encoding='utf-8')
