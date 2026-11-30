"""Pilot A: SMA(20)/SMA(50), one-hour close cross; reverse at next bar open."""
from collections import deque
from engine.api import Strategy, Intent


class SMACross(Strategy):
    timeframes = ('1h',)

    def __init__(self, fast=20, slow=50):
        if not 0 < fast < slow:
            raise ValueError('0 < fast < slow')
        self.fast, self.slow = fast, slow
        self.window = deque(maxlen=slow)
        self.previous = None

    def on_close(self, ctx):
        self.window.append(ctx.history[self.timeframes[0]][-1].close)
        if len(self.window) < self.slow:
            return None
        v = tuple(self.window)
        difference = sum(v[-self.fast:])/self.fast-sum(v)/self.slow
        prior, self.previous = self.previous,difference
        if prior is None:
            return None  # Warm-up does not invent a cross.
        if difference > 0 and prior <= 0:
            return Intent(target=1,reason='sma_cross')
        if difference < 0 and prior >= 0:
            return Intent(target=-1,reason='sma_cross')
        return None


def create():
    return SMACross()
