"""Opt-in strict channel exits, separate from protective SL (which cannot loosen)."""
from dataclasses import dataclass
from .api import Intent

@dataclass(frozen=True, slots=True)
class ChannelIntent(Intent):
    channel_exit: float | None = None

