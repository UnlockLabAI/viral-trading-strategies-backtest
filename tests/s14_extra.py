"""Additional S14 synthetic hand cases.

Imported by the public test command.
"""
import json
import pandas as pd
from tests.opening_a import fixture,mirror
from strategies.s14_opening_gap import OpeningGap
from engine.core import run
from engine.oracle_opening import enumerate_opening
from engine.safety import ROOT

def run_extra_s14():
    checks=[]
    def record(name,passed,expected):
        assert passed,(name,expected)
        checks.append(dict(name='S14_extra_'+name,passed=True,manual_expected=expected))
    for short in (False,True):
        def side(f):return mirror(f) if short else f
        tag='_short' if short else '_long'
        z=fixture();z.loc[5,['open','high']]=[104,105]
        r=run(side(z),OpeningGap(),'NAS')
        record('no_extra_color'+tag,len(r.trades)==1,'b0 may be red for long / green for short; no unsaid color threshold')
        z=fixture();z.loc[4,'high']=99;z.loc[6,'low']=100
        record('gap_endpoint_equal_boundary'+tag,len(run(side(z),OpeningGap(),'NAS').trades)==0,'strict gap99<100 exists, but ghi==U100 not partially outside')
        z.loc[6,'low']=100.000001
        record('gap_endpoint_just_outside'+tag,len(run(side(z),OpeningGap(),'NAS').trades)==1,'ghi>U by1e-6 => eligible; mirror glo<B')
        z=fixture();z.loc[7,['open','high','low','close']]=[104,115,103,114]
        r=run(side(z),OpeningGap(),'NAS');t=r.trades.iloc[0]
        record('actual_E_anchor'+tag,t.entry_price==(96 if short else 104) and t.exit_price==(86 if short else 114) and abs(t.gross_r-2)<1e-10,'signalC103 differs fromE104; SL99; TP114=E+2*(E-SL); mirror E96/SL101/TP86')
        z=fixture();z.loc[7,['open','high','low','close']]=[99,100,98,99]
        s=OpeningGap();r=run(side(z),s,'NAS')
        record('zero_risk_reject'+tag,len(r.trades)==0 and s.entries==0,'E==SL rejects without consuming actual-fill count')
        rows=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,101],[99,101,98,99],[101,105,101,104],[104,106,103,105],[105,106,104,105]]
        z=fixture(rows);r=run(side(z),OpeningGap(),'NAS')
        record('inside_near_boundary_retest'+tag,len(r.trades)==1 and r.trades.initial_stop.iloc[0]==(101 if short else 99),'retest C99<U100 but >B90 does not cancel; original b0 remains SL99')
        # Put a non-breaking wick before b0 so direct failure can occur without
        # accidentally touching U on that direct candidate's third candle.
        miss=[[95,100,90,95]]*5+[[99,104,99,100],[101,106,101,105],[105,106,103,104],[101,102,100.000001,101],[101,105,101,104],[104,106,103,105],[105,106,104,105]]
        record('retest_misses_boundary'+tag,len(run(side(fixture(miss)),OpeningGap(),'NAS').trades)==0,'a wick104 blocks direct gap; L100+1e-6 misses U; laterFVG has no retest')
        rows=[[95,100,90,95]]*5+[[99,103,99,102],[102,104,101,103],[103,104,98,100],[104,108,103,107],[107,109,105,108],[108,109,107,108]]
        z=side(fixture(rows));main=OpeningGap();alt=OpeningGap(variant='altB')
        a=run(z,main,'NAS');b=run(z,alt,'NAS')
        record('fill_not_position_snapshot'+tag,len(a.trades)==1 and main.entries==1 and len(b.trades)==2 and alt.entries==2,'first entry stops in its own minute; main count1 blocks second; altB permits second fresh b0/FVG')
        # Compare the independent raw-minute ledger against the same hand geometry.
        oracle,_=enumerate_opening(z,'S14','NAS','altB')
        record('independent_two_fills'+tag,len(oracle)==2 and list(oracle.entry_time)==list(b.trades.entry_time),'independent state starts from zero, including intraminute first exit')
    z=fixture([[95,100,90,95]]*93)
    z.loc[5:7,['open','high','low','close']]=[[99,103,99,102],[102,104,101,103],[103,104,102,103]]
    z.loc[8:,['open','high','low','close']]=[103,104,102,103]
    z.loc[91,['open','high','low','close']]=[103,112,102,111]
    r=run(z,OpeningGap(variant='altA'),'NAS')
    record('altA_no_liquidation_at11',len(r.trades)==1 and r.trades.exit_reason.iloc[0]=='take_profit' and r.trades.exit_time.iloc[0].tz_convert('America/New_York').time()==pd.Timestamp('11:02').time(),'after11 entry cutoff, an existing position still exits byTP111 at11:02')
    pre=fixture([[95,999,90,95]],start='09:29')
    z=pd.concat([pre,fixture()],ignore_index=True);r=run(z,OpeningGap(),'NAS')
    record('exclude_0929',len(r.trades)==1 and r.trades.entry_price.iloc[0]==103,'09:29 high999 is not in opening[09:30,09:35) range')
    z=fixture();late=z.iloc[[-1]].copy();late['timestamp']=late.timestamp+pd.Timedelta(minutes=1)
    z=pd.concat([z.drop(index=7),late],ignore_index=True)
    record('no_late_quote_chase',len(run(z,OpeningGap(),'NAS').trades)==0,'09:37 missing,09:38 quote exists; old09:37 order cancelled')
    for dates,hours in [(('2025-03-07','2025-03-10'),[14,13]),(('2025-10-31','2025-11-03'),[13,14])]:
        parts=[]
        for d in dates:
            z=fixture(day=d);z.loc[7,['high','close']]=[112,111];parts.append(z)
        r=run(pd.concat(parts,ignore_index=True),OpeningGap(),'NAS')
        record('DST_pair_'+dates[0],len(r.trades)==2 and list(r.trades.entry_time.dt.hour)==hours,'each NY09:37 individually converts across spring/autumn DST')
    class WrongRefresh(OpeningGap):
        def on_close(self,ctx):
            b=ctx.history['1min'][-1]
            if self.b0 is not None and b.open_time>self.b0.open_time and ((self.qual==1 and b.close>self.upper) or (self.qual==-1 and b.close<self.lower)):
                self.b0=b
            return super().on_close(ctx)
    record('old_refresh_bug_detected',len(run(fixture(),WrongRefresh(),'NAS').trades)==0 and len(run(fixture(),OpeningGap(),'NAS').trades)==1,'wrongly refreshing b0 loses the hand-priced direct entry; expected1 cannot pass this mutant')
    class WrongConsume(OpeningGap):
        def on_close(self,ctx):
            q=super().on_close(ctx)
            if q is not None and q.target in (-1,1):self.on_entry(ctx.now)
            return q
    rejected=[[95,100,90,95]]*5+[[99,103,99,102],[102,103,99,101],[101,102,100,101],[101,105,101,104],[104,106,103,105],[98,102,98,101],[101,106,101,105],[105,107,103,106],[106,107,105,106]]
    record('old_rejection_consumption_detected',len(run(fixture(rejected),WrongConsume(),'NAS').trades)==0 and len(run(fixture(rejected),OpeningGap(),'NAS').trades)==1,'wrongly consuming at Intent loses later valid entry after rejected E98; expected1 cannot pass mutant')
    (ROOT/'tests'/'opening_extra_evidence.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('S14_EXTRA_TESTS',len(checks),'passed',flush=True)
    return True

if __name__=='__main__':run_extra_s14()
