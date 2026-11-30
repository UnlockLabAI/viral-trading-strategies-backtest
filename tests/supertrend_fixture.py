"""Synthetic-price acceptance fixture: Supertrend(10,3), Wilder ATR seeded by arithmetic mean of first 10 TRs.

First valid trend is initialized bullish; only subsequent flips trade. Final bands
follow previous close/band rules. Current close crosses the previous final band.
"""
from engine.api import Strategy, Intent


class Supertrend(Strategy):
    timeframes = ('1h',)

    def __init__(self, period=10, multiplier=3):
        self.period, self.multiplier = period,multiplier
        self.prev_close = None
        self.seed = []
        self.atr = None
        self.upper = self.lower = None
        self.direction = 1

    def on_close(self, ctx):
        b = ctx.history[self.timeframes[0]][-1]
        prior = self.prev_close
        tr = b.high-b.low if prior is None else max(b.high-b.low,abs(b.high-prior),abs(b.low-prior))
        self.prev_close = b.close
        if self.atr is None:
            self.seed.append(tr)
            if len(self.seed) < self.period:
                return None
            self.atr = sum(self.seed)/self.period
        else:
            self.atr = (self.atr*(self.period-1)+tr)/self.period
        upper = (b.high+b.low)/2+self.multiplier*self.atr
        lower = (b.high+b.low)/2-self.multiplier*self.atr
        if self.upper is None:
            self.upper,self.lower = upper,lower
            return None
        old_upper,old_lower = self.upper,self.lower
        self.upper = upper if upper < old_upper or prior > old_upper else old_upper
        self.lower = lower if lower > old_lower or prior < old_lower else old_lower
        old = self.direction
        if b.close > old_upper:
            self.direction = 1
        elif b.close < old_lower:
            self.direction = -1
        if old != self.direction:
            return Intent(target=self.direction,reason='supertrend_flip')
        return None


def create():
    return Supertrend()
