"""Frozen rule implementation. Always verify hash before using it."""
from .safety import verify_rule


def instrument_label(base_mean,zero_total,rank,first_mean,second_mean,count):
    verify_rule()
    if count == 0:
        return '说不清'
    if base_mean <= 0 or zero_total <= 0:
        return '死'
    if base_mean > 0 and rank > 95 and first_mean > 0 and second_mean > 0 and count >= 100:
        return '活'
    return '说不清'


def strategy_label(labels,author_symbol):
    verify_rule()
    if author_symbol is None:
        return '半死不活（作者品种未声明）'
    if labels.get(author_symbol) == '死':
        return '死'
    if labels.get(author_symbol) == '活' and sum(v=='活' for v in labels.values()) > len(labels)/2:
        return '活'
    return '半死不活'
