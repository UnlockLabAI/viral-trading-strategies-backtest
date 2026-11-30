"""strategy group arithmetic, finite closed-bar inputs; shared SMA seed implementation."""
from .common import Smooth

class DEMA:
    def __init__(self,n):
        self.first=Smooth(n,2/(n+1));self.second=Smooth(n,2/(n+1))
    def add(self,x):
        a=self.first.add(x);b=self.second.add(a)
        return None if b is None else 2*a-b

class SuperTrend:
    def __init__(self,n=12,multiple=3,sma=False):
        self.avg=Smooth(n,None if sma else 1/n);self.multiple=multiple
        self.prev_close=None;self.lower=self.upper=None;self.trend=None
    def add(self,b):
        pc=self.prev_close
        tr=b.high-b.low if pc is None else max(b.high-b.low,abs(b.high-pc),abs(b.low-pc))
        atr=self.avg.add(tr);self.prev_close=b.close
        if atr is None:return None
        lower=(b.high+b.low)/2-self.multiple*atr
        upper=(b.high+b.low)/2+self.multiple*atr
        if self.trend is None:trend=1
        else:
            if pc>self.lower:lower=max(lower,self.lower)
            if pc<self.upper:upper=min(upper,self.upper)
            trend=1 if self.trend==-1 and b.close>self.upper else -1 if self.trend==1 and b.close<self.lower else self.trend
        self.lower=lower;self.upper=upper;self.trend=trend
        return trend,lower if trend==1 else upper,lower,upper,atr

from collections import deque
from dataclasses import dataclass

@dataclass(frozen=True)
class HAValue:
    open:float
    high:float
    low:float
    close:float

class HeikinAshi:
    def __init__(self):self.previous=None
    def add(self,b):
        close=(b.open+b.high+b.low+b.close)/4
        op=(b.open+b.close)/2 if self.previous is None else (self.previous.open+self.previous.close)/2
        self.previous=HAValue(op,max(b.high,op,close),min(b.low,op,close),close)
        return self.previous

class Stochastic:
    def __init__(self,n=14,k=1,d=3):
        self.n=n;self.highs=deque(maxlen=n);self.lows=deque(maxlen=n)
        self.k=Smooth(k);self.d=Smooth(d)
    def add(self,b):
        self.highs.append(b.high);self.lows.append(b.low)
        raw=None
        if len(self.highs)==self.n:
            hi=max(self.highs);lo=min(self.lows)
            raw=50. if hi==lo else 100*(b.close-lo)/(hi-lo)
        k=self.k.add(raw);return k,self.d.add(k)
