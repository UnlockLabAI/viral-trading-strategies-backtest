"""S15 synthetic hand cases for the minimum-target-R guard."""
import json
import pandas as pd
from engine.api import Strategy,Intent
from engine.core import run
from engine.safety import ROOT
from .opening_a import fixture,mirror

def min_rr_cases():
    class Once(Strategy):
        strict_rules=True;timeframes=('1min',);day_mode='utc0';minimum_target_rr=2
        def __init__(self,d):self.d=d;self.fills=0
        def on_close(self,ctx):
            if len(ctx.history['1min'])==1:return Intent(self.d,stop=90 if self.d==1 else 110,take_profit=120 if self.d==1 else 80)
        def on_entry(self,when):self.fills+=1
    checks=[]
    for short in (False,True):
        for ep,expected in [(100.,1),(100.000001,0)]:
            f=fixture([[100,100,100,100]]*4,start='10:00')
            f.loc[1,['open','high','low','close']]=ep
            if short:f=mirror(f)
            s=Once(-1 if short else 1);r=run(f,s,'NAS')
            ok=len(r.trades)==expected and s.fills==expected
            checks.append(dict(name=f'S15_min_rr_{short}_{ep}',passed=ok,manual_expected='E100 SL90 TP120 =>2R allowed; E100+1e-6 => below2R rejected; mirror; reject has no fill callback'))
    return checks

def run_s15_tests():
    from strategies.s15_opening_retest import OpeningRetest
    checks=min_rr_cases()
    assert all(c['passed'] for c in checks),'new minimum-target-R path must pass before strategy use'
    def record(name,passed,expected):
        assert passed,(name,expected)
        checks.append(dict(name='S15_'+name,passed=True,manual_expected=expected))
    base=[[95,100,90,95]]*5+[[99,103,99,102],[101,104,100,103],[103,104,102,103]]
    for short in (False,True):
        side=lambda f:mirror(f) if short else f
        tag='_short' if short else '_long'
        for day,hour in [('2025-01-06',14),('2025-07-07',13)]:
            s=OpeningRetest();r=run(side(fixture(base,day=day)),s,'NAS');t=r.trades.iloc[0]
            record('normal_'+day+tag,len(r.trades)==1 and t.direction==(-1 if short else 1) and t.initial_stop==(100 if short else 100) and t.entry_price==(97 if short else 103) and t.entry_time.hour==hour and t.entry_time.minute==37,'touch equality is valid; E103 SL100 TP109 at NY09:37; mirror E97 SL100 TP91')
        for k in range(5):
            z=side(fixture(base).drop(index=k).reset_index(drop=True))
            record('missing_open_'+str(k)+tag,len(run(z,OpeningRetest(),'NAS').trades)==0,'any missing one of NY09:30..09:34 => no entry')
        for value in (100.,99.999999):
            z=fixture(base);z.loc[5,'close']=value
            record('break_strict_'+str(value)+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'C<=U does not qualify; short mirror C>=B')
        z=fixture(base);z.loc[6,'low']=100.000001
        record('touch_miss'+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'L100+1e-6 misses U100')
        for o in (103.,104.):
            z=fixture(base);z.loc[6,'open']=o
            record('strict_color_'+str(o)+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'flat/red long rejection is not green; mirror flat/green short not red')
        z=fixture(base);z.loc[6,'close']=100
        record('reject_close_equal'+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'C==U is not rejection; immediate return arms two-close reconfirm only')
        record('b0_is_not_retest'+tag,len(run(side(fixture(base[:6])),OpeningRetest(),'NAS').trades)==0,'b0 itself touched boundary but j must be later')
        rec=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,100],[103,104,101,102],[104,105,102,103],[103,104,102.5,103]]
        r=run(side(fixture(rec)),OpeningRetest(),'NAS')
        record('two_reconfirm_no_color'+tag,len(r.trades)==1 and r.trades.entry_time.iloc[0].minute==39 and r.trades.initial_stop.iloc[0]==(98 if short else 102),'two red candles close>U; enter immediately on second pair confirmation, SL second low102; mirror98')
        z=fixture(rec);z.loc[7,'close']=100
        record('reconfirm_strict_above'+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'first reconfirm C==U does not count; no executable completed pair')
        z=fixture(rec);z.loc[6,'close']=90
        record('opposite_equal_resets'+tag,len(run(side(z),OpeningRetest(),'NAS').trades)==0,'C==B cancels long; later two external closes are not the old reconfirm setup')
        interrupted=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,100],[103,104,101,102],[102,103,99,100],[104,105,102,103],[103,104,102.5,103]]
        record('two_must_be_consecutive'+tag,len(run(side(fixture(interrupted)),OpeningRetest(),'NAS').trades)==0,'an inside close between external closes resets pair count; two separated external closes cannot enter')
        retry=rec[:9]+[[101,104,101,103],[103,104,102,103]]
        s=OpeningRetest();r=run(side(fixture(retry)),s,'NAS')
        record('reconfirm_reject_new_pair'+tag,len(r.trades)==1 and r.trades.entry_time.iloc[0].minute==40 and s.entries==1,'first pair SL102 rejects nextE101; a new completed overlapping pair usesSL101 and fillsE103 at09:40')
        late=[[95,100,90,95]]*5+[[99,103,99,102],[101,103,101,102],[102,103,98,99],[99,104,99,103],[103,104,102,103]]
        record('aggressive_only_immediate'+tag,len(run(side(fixture(late)),OpeningRetest(),'NAS').trades)==1,'later return inside does not create immediate-next-bar aggressive exception; following green boundary rejection can enter')
        z=fixture(base);z.loc[7,['open','high','low','close']]=[104,113,103,112]
        r=run(side(z),OpeningRetest(),'NAS');t=r.trades.iloc[0]
        record('actual_E_2R'+tag,t.entry_price==(96 if short else 104) and t.exit_price==(88 if short else 112),'E104 not signalC103; SL100 =>TP112; mirror E96/SL100/TP88')
        z=fixture(base);z.loc[7,['open','high','low','close']]=[103,110,99,103]
        r=run(side(z),OpeningRetest(),'NAS')
        record('both_touch'+tag,r.trades.exit_reason.iloc[0]=='stop' and r.trades.exit_price.iloc[0]==100,'entry minute SL100 and TP109 both touched => SL100')
        z=fixture(base);extra=z.iloc[[-1]].copy();extra.timestamp=extra.timestamp+pd.Timedelta(minutes=1);extra.loc[:,['open','high','low','close']]=[110,111,99,110]
        r=run(side(pd.concat([z,extra],ignore_index=True)),OpeningRetest(),'NAS')
        record('open_TP_then_SL'+tag,r.trades.exit_reason.iloc[0]=='stop','existing position opens beyondTP then SL => SL first')
        rejected=[[95,100,90,95]]*5+[[99,103,99,102],[101,104,100,103],[99,100,98,99],[99,104,99,103],[103,104,102,103]]
        s=OpeningRetest();r=run(side(fixture(rejected)),s,'NAS')
        record('rejected_keeps_setup'+tag,len(r.trades)==1 and r.trades.entry_time.iloc[0].minute==39 and s.entries==1,'09:37 E99<=SL100 rejects; new rejection signal fills09:39 usingSL99; count1')
        z=fixture(base);a=run(side(z),OpeningRetest(),'NAS');b=run(side(z),OpeningRetest(variant='altA'),'NAS')
        record('altA_only_stop'+tag,a.trades.entry_time.iloc[0]==b.trades.entry_time.iloc[0] and b.trades.initial_stop.iloc[0]==(101 if short else 99),'altA only original b0 extreme99/101 instead of rejection extreme100')
        z=fixture(base);z.loc[6,'high']=110;z.loc[7,['open','high','low','close']]=[103,120,102,119]
        r=run(side(z),OpeningRetest(variant='altB'),'NAS')
        record('altB_known_extreme'+tag,len(r.trades)==1 and r.trades.exit_price.iloc[0]==(90 if short else 110),'signal-time HOD110/LOD90 target, never future120/80; SL unchanged100')
        record('altB_insufficient_2R'+tag,len(run(side(fixture(base)),OpeningRetest(variant='altB'),'NAS').trades)==0,'knownHOD104 vs E103/SL100 reward1<2R6 => skip')
        z=fixture(base);z.loc[6,['high','close']]=[109,102]
        r=run(side(z),OpeningRetest(variant='altB'),'NAS')
        record('altB_equal_2R'+tag,len(r.trades)==1,'knownHOD109, actualE103 SL100 gives exact2R accepted')
        z.loc[7,['open','high','low','close']]=[103.000001,104,102,103]
        record('altB_actual_E_threshold'+tag,len(run(side(z),OpeningRetest(variant='altB'),'NAS').trades)==0,'actualE103+1e-6 makes reward<2R, though signalC102 looked sufficient')
    opposite=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,88,89],[89,90,87,88],[88,89,87,88]]
    r=run(fixture(opposite),OpeningRetest(),'NAS')
    record('opposite_new_break',len(r.trades)==1 and r.trades.direction.iloc[0]==-1 and r.trades.initial_stop.iloc[0]==90,'opposite C89 resets long and becomes new short b0; next rejection H90 stop')
    z=fixture([[95,100,90,95]]*91);z.loc[88:90,['open','high','low','close']]=[[99,103,99,102],[101,104,100,103],[103,104,102,103]]
    record('cutoff_11_exclusive',len(run(z,OpeningRetest(),'NAS').trades)==0,'10:59 signal closes11:00: entry cancelled')
    z=fixture([[95,100,90,95]]*93);z.loc[5:7,['open','high','low','close']]=base[5:8];z.loc[8:,['open','high','low','close']]=[103,104,102,103];z.loc[91,['high','close']]=[110,109]
    r=run(z,OpeningRetest(),'NAS')
    record('cutoff_not_liquidation',r.trades.exit_reason.iloc[0]=='take_profit' and r.trades.exit_time.iloc[0].tz_convert('America/New_York').minute==2,'11:00 stops new entries; existingTP109 exits11:02')
    z=fixture(base);late=z.iloc[[-1]].copy();late.timestamp=late.timestamp+pd.Timedelta(minutes=1);z=pd.concat([z.drop(index=7),late],ignore_index=True)
    record('missing_next_not_late',len(run(z,OpeningRetest(),'NAS').trades)==0,'09:37 missing,09:38 exists; old order not chased')
    z=pd.concat([fixture([[95,100,90,95]]*8,day='2025-01-03'),fixture(base,day='2025-01-04')],ignore_index=True)
    record('weekend',len(run(z,OpeningRetest(),'NAS').trades)==0,'no Saturday new entry')
    (ROOT/'tests'/'opening15_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('S15_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_s15_tests()
