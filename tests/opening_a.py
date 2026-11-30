"""S14 hand-priced synthetic fixtures. No price sources."""
import json
import pandas as pd
from engine.api import Bar,Context,History,PositionView
from engine.core import run
from engine.safety import ROOT

def fixture(rows=None,day='2025-01-06',start='09:30'):
    rows=rows or [[95,100,90,95]]*5+[[99,103,99,102],[102,104,101,103],[103,104,102,103]]
    ts=pd.date_range(day+' '+start,periods=len(rows),freq='min',tz='America/New_York').tz_convert('UTC')
    return pd.DataFrame(dict(timestamp=ts,**{k:[float(r[j]) for r in rows] for j,k in enumerate(('open','high','low','close'))},signal_day=True))

def mirror(f):
    f=f.copy();o=f.open.copy();h=f.high.copy();l=f.low.copy();c=f.close.copy()
    f['open']=200-o;f['high']=200-l;f['low']=200-h;f['close']=200-c
    return f

def check_s14():
    from strategies.s14_opening_gap import OpeningGap
    checks=[]
    def record(name,condition,expected):
        assert condition,(name,expected)
        checks.append(dict(name=name,passed=True,manual_expected=expected))
    for day,hour in [('2025-01-06',14),('2025-07-07',13)]:
        for short in (False,True):
            f=fixture(day=day);f=mirror(f) if short else f
            s=OpeningGap();r=run(f,s,'NAS');t=r.trades.iloc[0]
            record(day+str(short)+' direct',len(r.trades)==1 and t.direction==(-1 if short else 1) and t.entry_price==(97 if short else 103) and t.initial_stop==(101 if short else 99), 'E103/SL99/TP111; mirror E97/SL101/TP89')
            record(day+' UTC',t.entry_time.hour==hour and t.entry_time.minute==37,'winter14:37 / summer13:37')
    f=fixture()
    for missing in range(5):
        record('opening_missing_'+str(missing),len(run(f.drop(index=missing).reset_index(drop=True),OpeningGap(),'NAS').trades)==0,'one missing opening minute => whole day no entry')
    for value in (100,99.999):
        z=f.copy();z.loc[5,'close']=value
        record('break_strict_'+str(value),len(run(z,OpeningGap(),'NAS').trades)==0,'C<=U: no b0')
    z=f.copy();z.loc[6,'low']=100
    record('gap_equal',len(run(z,OpeningGap(),'NAS').trades)==0,'a.H==c.L: no gap')
    z=f.copy();z.loc[6,'low']=100.000001
    record('tiny_gap',len(run(z,OpeningGap(),'NAS').trades)==1,'any strictly positive gap valid')
    z=f.copy();z.loc[6,['low','close']]=[99,100]
    record('third_C_equal',len(run(z,OpeningGap(),'NAS').trades)==0,'third C must strictly outside')
    record('third_not_closed',len(run(f.iloc[:6].copy(),OpeningGap(),'NAS').trades)==0,'b0 alone not enough')
    record('next_quote_missing',len(run(f.drop(index=7).reset_index(drop=True),OpeningGap(),'NAS').trades)==0,'no next minute O => no fill')
    z=pd.concat([fixture([[95,100,90,95]]*8,day='2025-01-03'),fixture(day='2025-01-04')],ignore_index=True)
    record('weekend',len(run(z,OpeningGap(),'NAS').trades)==0,'weekends blocked; include prior weekday so execution venue nonempty')
    # No direct FVG; first retest at09:37, later FVG third09:39. Original b0 SL99.
    rows=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,101],[101,102,100,101],[101,105,101,104],[104,106,103,105],[105,106,104,105]]
    z=fixture(rows);r=run(z,OpeningGap(),'NAS')
    record('retest_original_stop',len(r.trades)==1 and r.trades.initial_stop.iloc[0]==99 and r.trades.entry_time.iloc[0].minute==40,'E105/SL99/TP117; b0 preserved, not later m.L101')
    z=fixture(rows);z.loc[6,'close']=90
    record('opposite_equal_cancels',len(run(z,OpeningGap(),'NAS').trades)==0,'C==B invalidates original b0')
    # Failed direct; a rejected retest entry cannot consume the original b0.
    rows=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,101],[101,102,100,101],[101,105,101,104],[104,106,103,105],[98,102,98,101],[101,106,101,105],[105,107,103,106],[106,107,105,106]]
    s=OpeningGap();r=run(fixture(rows),s,'NAS')
    record('rejected_preserves',len(r.trades)==1 and r.trades.entry_time.iloc[0].minute==43 and s.entries==1,'first retest E98 rejected vsSL99; new FVG E106 fills09:43, daily count1')
    for short in (False,True):
        z=fixture();z.loc[7,['open','high','low','close']]=[103,112,98,103]
        z=mirror(z) if short else z;r=run(z,OpeningGap(),'NAS');t=r.trades.iloc[0]
        record('dual_'+str(short),t.exit_reason=='stop' and t.exit_price==(101 if short else 99),'entry minute both hit: SL99 / mirror101')
        z=fixture();z.loc[len(z)]=[z.timestamp.iloc[-1]+pd.Timedelta(minutes=1),112,113,98,110,True]
        z=mirror(z) if short else z;r=run(z,OpeningGap(),'NAS')
        record('gap_TP_dual_'+str(short),r.trades.exit_reason.iloc[0]=='stop','open beyondTP then SL => stop first')
    # The same setup moved to the final minutes: entry at16:00 must be cancelled.
    z=fixture([[95,100,90,95]]*390)
    z.loc[388,['open','high','low','close']]=[99,103,99,102]
    z.loc[389,['open','high','low','close']]=[102,104,101,103]
    record('cutoff_exclusive',len(run(z,OpeningGap(),'NAS').trades)==0,'signal closes16:00 => no entry')
    z=fixture([[95,100,90,95]]*92)
    z.loc[89,['open','high','low','close']]=[99,103,99,102]
    z.loc[90,['open','high','low','close']]=[102,104,101,103]
    z.loc[91,['open','high','low','close']]=[103,104,102,103]
    record('altA_only_cutoff',len(run(z,OpeningGap(variant='altA'),'NAS').trades)==0 and len(run(z,OpeningGap(),'NAS').trades)==1,'11:01 entry main allowed; altA blocked')
    z=fixture([[95,100,90,95]]*393)
    z.loc[5:7,['open','high','low','close']]=[[99,103,99,102],[102,104,101,103],[103,104,102,103]]
    z.loc[8:,['open','high','low','close']]=[103,104,102,103]
    r=run(z,OpeningGap(),'NAS')
    record('not_forced_at16',r.trades.exit_reason.iloc[0]=='end_data' and r.trades.exit_time.iloc[0].minute==3,'existing position continues past16; lastC exit16:03')
    return checks

def run_opening_tests():
    checks=check_s14()
    (ROOT/'tests'/'opening_a_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('OPENING_A_TESTS',len(checks),len(checks),flush=True)
    return True
