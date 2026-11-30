# Explicit rule crosswalk: rule ID -> implementing function(s).
# | rule | code |
# | S02-R1 | MACross.reset: fixed MA20/50 |
# | S02-R2 | MACross.on_close; common.cross |
# | S02-R3 | MACross.on_close: ATR14 close trailing, no cross exit |
# | S02-R4 | engine.batch.plan/factory: fixed markets; no manual selection |
# | S02-V1 | engine.batch.factory: EURGBP H3 row |
# | S02-V2 | engine.batch.factory: EURGBP H1 row |
# | S02-V3 | engine.batch.factory: GBPJPY H1; unsupported legs not fabricated |
# | S02-D02 | MACross.reset: SMA or altA EMA |
# | S02-D03 | MACross.on_close: multiplier3 or altB2 |
# | S02-D04 | engine.batch.plan: no historical market selection |
# | S02-D06 | engine.core.run strict next-bucket scheduling |
# | S02-D07 | engine.core.run protect/finish |
# | S02-D08 | engine.core.run enter/protect |
# | S02-D09 | on_close flat check; engine.core.run single position/on_entry |
# | S02-D10 | engine.core.finish/reprice; engine.metrics.score_tables |
# | S02-D11 | engine.expansion.prepare_minutes; engine.core.run complete bars/gap reset |
# | S02-D12 | reset/on_close; strategies.common.Smooth/ATR |
# | S02-D13 | engine.core.BASE_COST_BPS/reprice; engine.batch.run_row |
# | S02-D14 | engine.bars.session_mask; engine.core.run deadline/end_data |
# | S02-D82 | engine.expansion.synthesize; engine.core.run sampled execution |
# Rule map (v2/specs/02):
# S02-R1,R2,V1,V2,V3,D02,D12 -> reset/on_close SMA20/50 or altA EMA20/50.
# S02-R3,D03 -> ATR14 Wilder, E-relative initial stop and close-relative tightening.
# S02-R4,D04 -> no manual historical market selection.
# S02-D06,D07,D08,D09,D14 -> core.run strict mode; no reverse-cross exit.
# S02-D10,D13 -> core.reprice/metrics/cost constants; D11 -> strict bars/quality/reset.
# S02-D82 -> expansion.synthesize + core sampled fills stamped at minute close.
from engine.api import Intent
from .common import V2,Smooth,ATR,cross

class MACross(V2):
    timeframes=('1h',)
    def reset(self):
        self.fast=Smooth(20,2/21 if self.variant=='altA' else None)
        self.slow=Smooth(50,2/51 if self.variant=='altA' else None)
        self.atr=ATR();self.pa=self.pb=None
    def on_close(self,ctx):
        b=self.begin(ctx);a=self.fast.add(b.close);slow=self.slow.add(b.close);atr=self.atr.add(b)
        direction=cross(a,slow,self.pa,self.pb);self.pa=a;self.pb=slow
        mult=2 if self.variant=='altB' else 3
        self.log(ctx,close=b.close,fast=a,slow=slow,atr=atr,trigger=direction,multiple=mult)
        if atr is None:return None
        if ctx.position:
            return Intent(stop=b.close-ctx.position.direction*mult*atr)
        if direction and ctx.allow_entry:return Intent(direction,stop_distance=mult*atr)

def create(**kwargs):return MACross(**kwargs)
