"""Strategy API. Context owns past, immutable bars only, never the source dataframe."""
from dataclasses import dataclass
from collections.abc import Sequence
from typing import Mapping
from types import MappingProxyType
import pandas as pd


@dataclass(frozen=True, slots=True)
class Bar:
    open_time: pd.Timestamp
    close_time: pd.Timestamp
    open: float
    high: float
    low: float
    close: float
    minute_count: int
    complete_coverage: bool


class History(Sequence):
    """Engine appends only when a bar closes; indexes beyond the past raise IndexError."""
    __slots__ = ('__past',)

    def __init__(self):
        self.__past = []

    def _append_closed(self, bar):
        self.__past.append(bar)

    def __len__(self):
        return len(self.__past)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self.__past[index])
        return self.__past[index]


@dataclass(frozen=True, slots=True)
class PositionView:
    direction: int
    entry_time: pd.Timestamp
    entry_price: float
    stop: float | None
    take_profit: float | None


@dataclass(frozen=True, slots=True)
class Context:
    now: pd.Timestamp
    history: Mapping[str, History]
    position: PositionView | None
    allow_entry: bool = True
    discontinuity: bool = False
    reset_required: bool = False


@dataclass(frozen=True, slots=True)
class Intent:
    """target=None manages an existing position; 0 exits; +/-1 enters/reverses.

    Prices/distances are absolute price units, not percentages. stop_distance is
    measured from actual fill. An entry order becomes active at next primary open.
    """
    target: int | None = None
    order_type: str = 'market'
    price: float | None = None
    stop: float | None = None
    stop_distance: float | None = None
    rr: float | None = None
    take_profit: float | None = None
    trail_distance: float | None = None
    exit_at: pd.Timestamp | None = None
    max_bars: int | None = None
    max_hold_minutes: int | None = None
    expires_at: pd.Timestamp | None = None
    cancel_pending: bool = False
    reason: str = 'indicator'


class Strategy:
    timeframes = ('1h',)  # First timeframe drives decisions.
    day_mode = 'ny17'
    entry_session = None  # {'start':'09:30','end':'16:00','zone':NY,'weekdays':True}
    author_symbol = None
    roundtrip_cost_bps = None  # None uses instrument default; pipeline also reports 0x/2x.

    def on_close(self, ctx: Context) -> Intent | None:
        raise NotImplementedError


def context(now, histories, position):
    return Context(now, MappingProxyType(histories), position)
