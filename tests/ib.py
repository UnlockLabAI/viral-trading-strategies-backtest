"""S16 synthetic hand oracles."""
import json
import pandas as pd
from engine.api import Strategy,Intent
from engine.core import run
from engine.safety import ROOT
from .opening_a import fixture,mirror

def cap_frame(day='2025-01-06'):
    f=fixture([[100,100,100,100]]*391,day=day)
    f.loc[329,['open','high','low','close']]=[101,104,100,103]
    f.loc[330,['open','high','low','close']]=[105,106,104,105]
    f.loc[389,['open','high','low','close']]=[104,105,103,104]
    f.loc[390,['open','high','low','close']]=[115,116,114,115]
    return f

class ClockScript(Strategy):
    strict_rules=True;timeframes=('1min',);day_mode='utc0'
    entry_session=dict(start='10:30',end='15:00',zone='America/New_York',weekdays=True)
    def __init__(self,d=1,clock=900,day='2025-01-06'):
        self.d=d;self.close_deadline_clock=clock;self.fills=0
        self.at=pd.Timestamp(day+' 10:40',tz='America/New_York').tz_convert('UTC')
    def on_close(self,ctx):
        if ctx.now==self.at:return Intent(self.d,stop=90 if self.d==1 else 110,take_profit=130 if self.d==1 else 70)
    def on_entry(self,when):self.fills+=1

def core_capabilities():
    checks=[]
    def rec(name,passed,expected,status='已决'):
        checks.append(dict(name='IB_core_'+name,passed=bool(passed),manual_expected=expected,status=status))
    for day,hour in [('2025-01-06',20),('2025-07-07',19)]:
        for short in (False,True):
            z=cap_frame(day);z=mirror(z) if short else z
            r=run(z,ClockScript(-1 if short else 1,day=day),'NAS')
            t=r.trades.iloc[0]
            rec('close_C_'+day+str(short),len(r.trades)==1 and t.exit_reason=='session_close' and t.exit_price==(97 if short else 103) and not t.exit_at_open and t.exit_time.hour==hour and t.exit_time.minute==0,'NY15:00 uses14:59 C103 / mirror97, not15:00 O105/95; winter20:00UTC/summer19:00UTC')
    for short in (False,True):
        z=cap_frame();z=mirror(z) if short else z
        t=run(z,ClockScript(-1 if short else 1,960),'NAS').trades.iloc[0]
        rec('hold16_'+str(short),t.exit_reason=='session_close' and t.exit_price==(96 if short else 104) and t.exit_time.tz_convert('America/New_York').hour==16,'hold16 uses15:59 C104/96; next16:00 O115/85 cannot substitute')
        z=cap_frame();z.loc[73,['open','high','low','close']]=[102,103,101,102];z=z.drop(index=72).reset_index(drop=True);z=mirror(z) if short else z
        t=run(z,ClockScript(-1 if short else 1),'NAS').trades.iloc[0]
        rec('gap_first_O_'+str(short),t.exit_reason=='data_gap_administrative' and t.exit_price==(98 if short else 102) and t.exit_at_open and t.exit_time.tz_convert('America/New_York').strftime('%H:%M')=='10:43','10:42 quote absent: existing position exits at first restored10:43 O102/98')
        z=cap_frame().drop(index=329).reset_index(drop=True);z=mirror(z) if short else z
        s=ClockScript(-1 if short else 1);r=run(z,s,'NAS')
        rec('missing_deadline_'+str(short),len(r.trades)==0 and s.fills==0,'missing14:59 => offline day exclusion, no earlier new fill')
        z=cap_frame();z.loc[329,['open','high','low','close']]=[100,131,89,103];z=mirror(z) if short else z
        t=run(z,ClockScript(-1 if short else 1),'NAS').trades.iloc[0]
        rec('protection_before_C_'+str(short),t.exit_reason=='stop' and t.exit_price==(110 if short else 90),'deadline minute touches SL/TP: SL90/110 precedes session C')
        for dual in (False,True):
            z=cap_frame();z.loc[73,['open','high','low','close']]=[131,132,89 if dual else 99,131];z=z.drop(index=72).reset_index(drop=True);z=mirror(z) if short else z
            r=run(z,ClockScript(-1 if short else 1),'NAS');t=r.trades.iloc[0]
            why='take_profit';price=70 if short else 130
            key='IB_gap_openTP_dual' if dual else 'IB_gap_openTP_only'
            rec('old13_'+str(short)+str(dual),t.exit_reason==why and t.exit_price==price and r.correction_counts.get(key,0)==1,'reuse original shared02 opening-exit priority; rulings2/3: target wins at opening exit, retaining existing close stamp','裁决2及裁决3已定')
    class WindowProbe(Strategy):
        strict_rules=True;timeframes=('5min',);day_mode='utc0'
        entry_session=dict(start='10:30',end='15:00',zone='America/New_York',weekdays=True)
        decision_window=dict(start='09:30',end='15:00',zone='America/New_York',weekdays=True)
        def __init__(self):self.opens=[]
        def on_close(self,ctx):
            b=ctx.history['5min'][-1];assert b.close_time<=ctx.now;self.opens.append(b.open_time.tz_convert('America/New_York').strftime('%H:%M'))
    s=WindowProbe();run(fixture([[100,100,100,100]]*420,start='09:00'),s,'NAS')
    rec('separate_decision_window',len(s.opens)==66 and s.opens[0]=='09:30' and s.opens[-1]=='14:55','66 completed M5 in decision[09:30,15:00), entry window separately[10:30,15:00)')
    return checks

def ib_fixture(after,day='2025-01-06',flat=False,endpoint_close=None):
    ib=[[95,100,90,95] if flat else [91,100,90,99]]*12
    rows=[]
    for o,h,l,c in ib+after:rows += [[o,h,l,c]]+[[c,c,c,c]]*4
    last=rows[-1][3]
    rows += [[last,last,last,last]]*max(0,391-len(rows))
    f=fixture(rows,day=day)
    if endpoint_close is not None:
        c=endpoint_close;o=f.open.iloc[329]
        f.loc[329,['high','low','close']]=[max(o,c),min(o,c),c]
    return f

def run_ib_tests():
    checks=core_capabilities();assert all(x['passed'] for x in checks),'IB new capabilities failed'
    from strategies.s16_initial_balance import InitialBalance
    def rec(name,passed,expected):
        assert passed,(name,expected)
        checks.append(dict(name='S16_'+name,passed=True,manual_expected=expected))
    a_after=[[91,92,88,89],[92,94,91,93],[93,94,92,93],[93,96,92,95]]
    b_after=[[97,99,93,98],[98,99,95,97],[97,98,96,97],[97,101,96,100]]
    for short in (False,True):
        side=lambda f:mirror(f) if short else f;d=-1 if short else 1;tag=str(short)
        for day,hour in [('2025-01-06',15),('2025-07-07',14)]:
            z=side(ib_fixture(a_after,day=day));r=run(z,InitialBalance(family='A'),'NAS');t=r.trades.iloc[0]
            sl=112+107*.000001 if short else 88-93*.000001
            rec('A_main_'+day+tag,len(r.trades)==1 and t.direction==d and abs(t.initial_stop-sl)<1e-10 and t.entry_time.hour==hour and t.entry_time.minute==40 and t.exit_price==(105 if short else 95),'IB100/90/M95; excursion low88 through returnC93: SL88-.000093, E93 target95 at10:40; mirror buffers use its own C107')
            z=side(ib_fixture(b_after,day=day));r=run(z,InitialBalance(family='B'),'NAS');t=r.trades.iloc[0]
            sl=107+103*.000001 if short else 93-97*.000001
            rec('B_main_'+day+tag,len(r.trades)==1 and t.direction==d and abs(t.initial_stop-sl)<1e-10 and t.entry_time.hour==hour and t.entry_time.minute==40 and t.exit_price==(100 if short else 100),'IB up; first post-IB completed bucket arms; red long rejection allowed; previous+signal low93-.000097, target100, no fixed2R')
        z=side(ib_fixture(a_after));a=run(z,InitialBalance(family='A'),'NAS');b=run(z,InitialBalance(family='A',variant='stop'),'NAS')
        sl=109+107*.000001 if short else 91-93*.000001
        rec('A_stop_'+tag,a.trades.entry_time.iloc[0]==b.trades.entry_time.iloc[0] and abs(b.trades.initial_stop.iloc[0]-sl)<1e-10,'only stop uses recovery bucket extreme91/109; buffer/target/entry unchanged')
        z=side(ib_fixture(b_after));a=run(z,InitialBalance(family='B'),'NAS');b=run(z,InitialBalance(family='B',variant='stop'),'NAS')
        sl=105+103*.000001 if short else 95-97*.000001
        rec('B_stop_'+tag,a.trades.entry_time.iloc[0]==b.trades.entry_time.iloc[0] and abs(b.trades.initial_stop.iloc[0]-sl)<1e-10,'only stop uses signal bucket95/105 instead of two-bucket93/107')
        for close in (95.,95.000001):
            after=[[91,92,88,89],[92,96,91,close],[94,94,94,94]]
            rec('A_mid_invalid_'+str(close)+tag,len(run(side(ib_fixture(after)),InitialBalance(family='A'),'NAS').trades)==0,'recovery C==M or beyond M consumes excursion without entry; later inside bucket cannot reuse it')
        after=[[91,92,88,89],[91,92,89,90],[92,94,91,93],[93,94,92,93],[93,96,92,95]]
        r=run(side(ib_fixture(after)),InitialBalance(family='A'),'NAS')
        rec('A_boundary_wait_'+tag,len(r.trades)==1 and r.trades.entry_time.iloc[0].minute==45,'C==IB low continues excursion; only strict-inside recovery enters10:45')
        wick=[[93,94,89,93],[93,96,92,95]];z=side(ib_fixture(wick))
        rec('A_wick_only_'+tag,len(run(z,InitialBalance(family='A'),'NAS').trades)==0 and len(run(z,InitialBalance(family='A',variant='wick'),'NAS').trades)==1,'single wick belowIB then inside close: main waits for prior external close; wick alternate enters')
        double=[[91,92,88,89],[95,101,89,93],[93,94,92,93]]
        rec('A_double_wick_clears_'+tag,len(run(side(ib_fixture(double)),InitialBalance(family='A',variant='wick'),'NAS').trades)==0,'both IB sides exceeded in same bucket => skip and clear old excursion')
        z=ib_fixture(b_after);z.loc[65,'low']=95.000001
        rec('B_touch_strict_miss_'+tag,len(run(side(z),InitialBalance(family='B'),'NAS').trades)==0,'L=M+1e-6 misses midpoint; mirror H=M-1e-6 misses')
        after=[[97,99,96,98],[98,99,94,95],[97,99,96,97]]
        rec('B_close_equal_mid_'+tag,len(run(side(ib_fixture(after)),InitialBalance(family='B'),'NAS').trades)==0,'C==M is not same-side rejection and consumes armed touch')
        first_touch=[[98,99,95,97],[97,99,96,98]]
        rec('B_no_first_post_entry_'+tag,len(run(side(ib_fixture(first_touch)),InitialBalance(family='B'),'NAS').trades)==0,'IB last C cannot replace a completed post-IB arming bucket')
        rec('B_neutral_IB_'+tag,len(run(side(ib_fixture(b_after,flat=True)),InitialBalance(family='B'),'NAS').trades)==0,'C_IB==O_IB => no main directional bias')
        repeated=[[97,99,96,98],[98,99,95,97],[101,102,95,97],[97,99,95,97],[97,98,96,97]]
        s=InitialBalance(family='B');r=run(side(ib_fixture(repeated)),s,'NAS')
        rec('B_reject_needs_clean_'+tag,len(r.trades)==0 and s.entries==0,'first E101 beyond target100 rejected; repeated touches cannot rearm without a clean same-side bucket')
        fresh=[[97,99,96,98],[98,99,95,97],[101,102,95,97],[97,99,96,98],[98,99,95,97],[97,98,96,97],[97,101,96,100]]
        s=InitialBalance(family='B');r=run(side(ib_fixture(fresh)),s,'NAS')
        rec('B_reject_new_setup_'+tag,len(r.trades)==1 and s.entries==1 and r.trades.entry_time.iloc[0].minute==55,'invalid first E does not use daily quota; clean bucket rearms, next fresh touch fills10:55')
        rejected_a=[[91,92,88,89],[92,94,91,93],[96,97,92,93],[93,94,92,93]]
        s=InitialBalance(family='A');r=run(side(ib_fixture(rejected_a)),s,'NAS')
        rec('A_return_consumed_not_daily_'+tag,len(r.trades)==0 and s.entries==0,'recovery consumed excursion before invalid E96>=M95; later inside close cannot reuse old excursion; daily count stays0')
        crossed=[[97,99,96,98],[98,99,93,94],[94,99,94,97],[97,99,96,98]]
        rec('B_cross_clears_'+tag,len(run(side(ib_fixture(crossed)),InitialBalance(family='B'),'NAS').trades)==0,'cross belowM clears long arm; return crossing bucket cannot immediately reuse it')
    # Check all60 required opening minutes independently, not only missing whole M5.
    for missing in range(60):
        z=ib_fixture(a_after).drop(index=missing).reset_index(drop=True)
        rec('IB_missing_'+str(missing),len(run(z,InitialBalance(family='A'),'NAS').trades)==0,'any one missing opening minute forbids the whole day')
    for family,after in [('A',a_after),('B',b_after)]:
        z=ib_fixture(after).drop(index=66).reset_index(drop=True)
        rec(family+'_incomplete_signal',len(run(z,InitialBalance(family=family),'NAS').trades)==0,'one missing signal-bucket minute discards that entire M5')
        z=ib_fixture(after).drop(index=70).reset_index(drop=True)
        rec(family+'_next_first_missing',len(run(z,InitialBalance(family=family),'NAS').trades)==0,'entry10:40 minute absent;10:41 exists but cannot chase old order')
        z=ib_fixture(after).drop(index=329).reset_index(drop=True)
        rec(family+'_deadline_missing',len(run(z,InitialBalance(family=family),'NAS').trades)==0,'missing14:59 cancels this day before any new fill')
    # A first opposite-side outside close flips the excursion; no same-bar trade.
    opposite=[[91,92,88,89],[99,102,98,101],[99,100,97,98],[98,99,97,98],[98,99,94,95]]
    r=run(ib_fixture(opposite),InitialBalance(family='A'),'NAS')
    rec('A_opposite_flip',len(r.trades)==1 and r.trades.direction.iloc[0]==-1 and r.trades.entry_time.iloc[0].minute==45 and abs(r.trades.initial_stop.iloc[0]-(102+.000098))<1e-10,'down excursion jumps aboveU: no trade on jump; start new upper excursion, recover short with new high102')
    # Before-entry target touch is never an already-filled profit.
    prior_touch=[[91,92,88,89],[92,96,91,93],[93,94,92,93]]
    r=run(ib_fixture(prior_touch),InitialBalance(family='A'),'NAS')
    rec('no_target_backfill',len(r.trades)==1 and r.trades.exit_reason.iloc[0]=='session_close','recovery bucket H96 touchedM95 before entry; later prices stay93, so only session-close exit')
    for family,after in [('A',[[91,92,88,89],[92,94,91,93],[93,94,92,93]]),('B',b_after[:3])]:
        z=ib_fixture(after,endpoint_close=94 if family=='A' else 98)
        # Preserve a quiet final hour; hold only changes existing-position deadline.
        end=94 if family=='A' else 98
        z.loc[330:,['open','high','low','close']]=[end,end,end,end]
        z.loc[389,['high','close']]=[end+.25,end+.25]
        a=run(z,InitialBalance(family=family),'NAS');b=run(z,InitialBalance(family=family,variant='hold'),'NAS')
        rec(family+'_hold_only',len(a.trades)==len(b.trades)==1 and a.trades.exit_reason.iloc[0]=='session_close' and b.trades.exit_reason.iloc[0]=='session_close' and a.trades.exit_time.iloc[0].tz_convert('America/New_York').hour==15 and b.trades.exit_time.iloc[0].tz_convert('America/New_York').hour==16,'main closes15 using14:59 C; hold closes16 using15:59 C; entry unchanged')
        z=ib_fixture([])
        z.loc[330:334,['open','high','low','close']]=[91,92,88,89] if family=='A' else [97,99,96,98]
        z.loc[335:339,['open','high','low','close']]=[92,94,91,93] if family=='A' else [98,99,95,97]
        z.loc[340:344,['open','high','low','close']]=[93,94,92,93] if family=='A' else [97,98,96,97]
        rec(family+'_hold_no_new_after15',len(run(z,InitialBalance(family=family,variant='hold'),'NAS').trades)==0,'hold alternate still has no new entry at/after15; no night window')
    # Alternate direction uses twenty COMPLETE H1 available at M5 START, not its end.
    day='2025-01-07';z=ib_fixture(b_after,day=day)
    prefix=fixture([[120,120,120,120]]*(33*60+30),day='2025-01-06',start='00:00')
    f=pd.concat([prefix,z],ignore_index=True)
    rec('B_dir_changed_only',len(run(f,InitialBalance(family='B'),'NAS').trades)==1 and len(run(f,InitialBalance(family='B',variant='dir'),'NAS').trades)==0,'prior19 H1 closes120 plus latest99 giveSMA118.95: alternate bearish while IB main bullish')
    z=ib_fixture(b_after[:2]+[[97,98,96,97]],day=day)
    for index in range(85,100):z.loc[index,['open','high','low','close']]=[98,99,95,97]
    prefix=fixture([[80,80,80,80]]*(18*60+30),day='2025-01-06',start='15:00')
    f=pd.concat([prefix,z],ignore_index=True);r=run(f,InitialBalance(family='B',variant='dir'),'NAS')
    rec('B_dir_warmup_and_start_time',len(r.trades)==1 and r.trades.entry_time.iloc[0].tz_convert('America/New_York').strftime('%H:%M')=='11:10','19 complete H1 at10:00 blocks10:40; H1 close11:00 cannot affect10:55 M5; first new same-side completed bucket then touch gives11:10')
    (ROOT/'tests'/'ib_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('IB_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_ib_tests()
