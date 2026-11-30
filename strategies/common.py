"""Shared V2 arithmetic; SMA seeds, finite-prefix updates, no price-file access."""
from collections import deque
import math
import numpy as np
from engine.api import Strategy

class Smooth:
    def __init__(self,n,alpha=None):
        self.n=n;self.alpha=alpha;self.values=deque(maxlen=n);self.value=None
    def add(self,x):
        if x is None:return None
        self.values.append(float(x))
        if self.alpha is None:
            self.value=sum(self.values)/self.n if len(self.values)==self.n else None
        elif self.value is None:
            if len(self.values)==self.n:self.value=sum(self.values)/self.n
        else:self.value+=self.alpha*(x-self.value)
        return self.value

class ATR:
    def __init__(self,n=14):self.avg=Smooth(n,1/n);self.prev=None
    def add(self,b):
        tr=b.high-b.low if self.prev is None else max(b.high-b.low,abs(b.high-self.prev),abs(b.low-self.prev))
        self.prev=b.close;return self.avg.add(tr)

class V2(Strategy):
    strict_rules=True
    day_mode='utc0'
    def __init__(self,variant='main',timeframe=None,symbol='XAU'):
        self.variant=variant;self.symbol=symbol
        if timeframe:self.timeframes=(timeframe,)
        self.audit=[];self.trace=False;self.reset()
    def reset(self):pass
    def begin(self,ctx):
        if ctx.reset_required:self.reset()
        return ctx.history[self.timeframes[0]][-1]
    def log(self,ctx,**values):
        if self.trace:self.audit.append(dict(time=ctx.now,allow_entry=ctx.allow_entry,
            position=0 if ctx.position is None else ctx.position.direction,**values))

def cross(a,b,pa,pb):
    if any(x is None for x in (a,b,pa,pb)):return 0
    return 1 if pa<=pb and a>b else -1 if pa>=pb and a<b else 0
