"""Synthetic execution-priority fixtures. The minute oracle below imports no execution code.

Shared 02/03/04/06/09 and C5 are the only expected-behavior sources.
All applicable matrix rows are checked separately; no early stop on failure.
"""
import json
import sys
import traceback
from itertools import product
import pandas as pd
from engine.api import Strategy, Intent
from engine.core import run
from engine.safety import ROOT


def minute_oracle(direction, old_stop, old_tp, o, h, l, c,
                  new_stop=None, new_tp=None, active_exit=False, administrative=False):
    """Deliberately literal, independent arithmetic; returns price/reason/open flag.

    Confirmed management is effective before this quote (C5 also covers delay).
    An active exit fills at O after an opening stop gap check.
    Opening TP combinations follow the frozen protection convention.
    Without active exit, both touches => SL; TP gets target only.
    Shared 06/09: remaining position liquidates at last C.
    """
    sl = old_stop
    if new_stop is not None:
        if sl is None or (direction == 1 and new_stop >= sl) or (direction == -1 and new_stop <= sl):
            sl = new_stop
    tp = old_tp if new_tp is None else new_tp
    if direction == 1:
        stop_hit = sl is not None and l <= sl
        stop_gap = sl is not None and o <= sl
        target_hit = tp is not None and h >= tp
    else:
        stop_hit = sl is not None and h >= sl
        stop_gap = sl is not None and o >= sl
        target_hit = tp is not None and l <= tp
    if active_exit:
        if stop_gap:
            return (float(o), 'stop_gap', True)
        target_gap = tp is not None and direction * (o - tp) >= 0
        if target_gap:
            return (float(tp), 'take_profit', False)
        return (float(o), 'indicator', True)
    if stop_hit:
        return (float(o if stop_gap else sl), 'stop_gap' if stop_gap else 'stop', bool(stop_gap))
    if target_hit:
        return (float(tp), 'take_profit', False)
    if active_exit:
        return (float(o), 'indicator', True)
    return (float(c), 'gap_administrative' if administrative else 'end_data', False)


class Script(Strategy):
    strict_rules = True
    timeframes = ('1min',)
    day_mode = 'utc0'
    def __init__(self, plan):
        self.plan = plan
        self.callbacks = []
    def on_close(self, ctx):
        self.callbacks.append(dict(now=str(ctx.now), reset=ctx.reset_required,
                                   discontinuity=ctx.discontinuity))
        return self.plan.get(ctx.now)


def frame(times):
    return pd.DataFrame({'timestamp': times, **{c:100. for c in ('open','high','low','close')}})


def terminal_reset():
    # Two synthetic timestamps and flat prices exercise the reset boundary.
    f = frame(pd.to_datetime(['2025-01-06 00:00Z','2025-01-10 00:00Z']))
    s = Script({})
    run(f, s, 'XAU', cost_bps=0)
    assert s.callbacks[-1]['discontinuity'] and s.callbacks[-1]['reset'], s.callbacks
    return s.callbacks


WALKS = ['open_sl','open_tp_only','open_tp_then_sl','middle_both','only_sl','only_tp','neither']


def walk_values(walk, sl, tp):
    # Construct long geometry first; mirror around 100 for shorts.
    return {
        'open_sl': (sl-1,100,sl-2,100),
        'open_tp_only': (tp+1,tp+2,99,tp+1),
        'open_tp_then_sl': (tp+1,tp+2,sl-1,100),
        'middle_both': (100,tp+1,sl-1,100),
        'only_sl': (100,101,sl-1,100),
        'only_tp': (100,tp+1,99,100),
        'neither': (100,101,99,100),
    }[walk]


def matrix_case(d, management, target, walk, active_exit=False, boundary=None):
    changed = management != 'fixed'
    sl = 98. if changed else 90.
    tp = 108. if target == 'modified' else 110.
    vals = walk_values(walk, sl, tp)
    old_sl = 90.
    old_tp = None if target == 'none' else 110.
    new_sl = 98. if changed else None
    new_tp = 108. if target == 'modified' else None
    if d == -1:
        o,h,l,c = vals
        vals = (200-o,200-l,200-h,200-c)
        old_sl = 200-old_sl
        old_tp = None if old_tp is None else 200-old_tp
        new_sl = None if new_sl is None else 200-new_sl
        new_tp = None if new_tp is None else 200-new_tp
    times = pd.date_range('2025-01-06', periods=3, freq='min', tz='UTC')
    if management == 'missing_first':
        times = times[:2].append(pd.DatetimeIndex([times[2]+pd.Timedelta(minutes=1)]))
    f = frame(times)
    f.loc[2, ['open','high','low','close']] = vals
    if boundary == 'gap':
        f = pd.concat([f,frame(pd.to_datetime(['2025-01-10 00:00Z']))], ignore_index=True)
    elif boundary == 'segment':
        f = pd.concat([f,frame(pd.DatetimeIndex([times[2]+pd.Timedelta(minutes=1)]))],ignore_index=True)
        f['segment'] = [0,0,0,1]
    plan = {times[1]: Intent(d, stop=old_sl, take_profit=old_tp)}
    if active_exit:
        plan[times[1]+pd.Timedelta(minutes=1)] = Intent(0)
    elif changed or new_tp is not None:
        plan[times[1]+pd.Timedelta(minutes=1)] = Intent(stop=new_sl, take_profit=new_tp)
    s = Script(plan)
    r = run(f,s,'XAU',cost_bps=0)
    expected = minute_oracle(d,old_sl,old_tp,*vals,new_sl if not active_exit else None,
                             new_tp if not active_exit else None,active_exit,boundary is not None)
    assert len(r.trades) == 1, r.trades.to_dict('records')
    t = r.trades.iloc[0]
    actual = (float(t.exit_price),t.exit_reason,bool(t.exit_at_open))
    expected_time = times[2] + (pd.Timedelta(0) if expected[2] else pd.Timedelta(minutes=1))
    return dict(expected=list(expected), actual=list(actual), ohlc=list(vals),
                old_stop=old_sl,old_tp=old_tp,new_stop=new_sl,new_tp=new_tp,
                expected_time=str(expected_time),actual_time=str(t.exit_time),
                passed=actual==expected and t.exit_time==expected_time,
                callbacks=s.callbacks)


def registered_update(d):
    row = matrix_case(d,'on_time','fixed','open_tp_then_sl')
    assert row['passed'],row
    assert row['expected'][0] == (98. if d==1 else 102.)
    return row


def boundary_stale_management(d, boundary):
    times=pd.to_datetime(['2025-01-06 00:00Z','2025-01-06 00:01Z',
                         '2025-01-10 00:00Z','2025-01-10 00:01Z']) if boundary=='gap' else pd.date_range('2025-01-06',periods=4,freq='min',tz='UTC')
    f=frame(times)
    if boundary=='segment':f['segment']=[0,0,1,1]
    # Existing position is liquidated at minute 1 C. Its management callback,
    # available at minute 1 close, must not resurrect a position across boundary.
    s=Script({times[1]:Intent(d,stop=90 if d==1 else 110,take_profit=110 if d==1 else 90),
              times[1]+pd.Timedelta(minutes=1):Intent(stop=98 if d==1 else 102)})
    r=run(f,s,'XAU',cost_bps=0)
    t=r.trades.iloc[0]
    ok=len(r.trades)==1 and t.exit_reason=='gap_administrative' and t.exit_price==100 and t.exit_index==1 and any(x['reset'] for x in s.callbacks)
    return dict(passed=bool(ok),expected=[100.,'gap_administrative',False],
                actual=[float(t.exit_price),t.exit_reason,bool(t.exit_at_open)],callbacks=s.callbacks)


def priority_rows():
    rows=[]
    for d,m,tp,w in product((1,-1),('fixed','on_time','missing_first'),('none','fixed','modified'),WALKS):
        name=f'{"L" if d==1 else "S"}_{m}_{tp}_{w}'
        row=dict(name=name,direction=d,management=m,target=tp,walk=w,kind='matrix')
        if tp=='none' and w in ('open_tp_only','open_tp_then_sl','middle_both','only_tp'):
            row.update(applicable=False,passed=None,reason='没有止盈，不存在越过/触及止盈或双碰；单边SL另有三种走法覆盖')
        else:
            row.update(applicable=True,**matrix_case(d,m,tp,w))
        rows.append(row)
    # Opening execution versus later minute extrema.
    for d,w in product((1,-1),WALKS):
        rows.append(dict(name=f'{d}_active_exit_{w}',kind='active_exit',applicable=True,
                         status='裁决2第一节及裁决3第二节已定' if w in ('open_tp_only','open_tp_then_sl') else '已决',
                         **matrix_case(d,'fixed','fixed',w,active_exit=True)))
    for d,b in product((1,-1),('gap','segment')):
        rows.append(dict(name=f'{d}_{b}_update_on_boundary',kind='boundary',applicable=True,
                         **matrix_case(d,'on_time','fixed','neither',boundary=b)))
        rows.append(dict(name=f'{d}_{b}_stale_management',kind='boundary',applicable=True,
                         **boundary_stale_management(d,b)))
    rows.append(dict(name='management_and_active_exit_one_callback',kind='api',applicable=False,passed=None,
                     reason='on_close只能返回一条Intent；target=None为管理，target=0为退出，不能同一次同时返回两条。主动退出与已有保护的14例另列。'))
    return rows


def run_round4(old=False):
    groups=[]
    for name,fn in [('R4_terminal_reset',terminal_reset),
                    ('R4_update_long',lambda:registered_update(1)),
                    ('R4_update_short',lambda:registered_update(-1))]:
        try:detail=fn();passed=True
        except Exception:detail={'error':traceback.format_exc()};passed=False
        groups.append(dict(name=name,passed=passed,detail=detail))
        print('ROUND4_TEST',name,passed,detail,flush=True)
    rows=priority_rows()
    failed=[x['name'] for x in rows if x['applicable'] and not x['passed']]
    groups.append(dict(name='R4_priority_table',passed=not failed,detail=dict(
        total=len(rows),applicable=sum(x['applicable'] for x in rows),failed=failed)))
    stem='round4_old' if old else 'round4'
    (ROOT/'tests'/f'{stem}_evidence.json').write_text(json.dumps(groups,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    (ROOT/'tests'/f'{stem}_priority.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    flat=[{k:(json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v) for k,v in row.items() if k!='callbacks'} for row in rows]
    pd.DataFrame(flat).to_csv(ROOT/'tests'/f'{stem}_priority.csv',index=False,encoding='utf-8-sig')
    print('ROUND4_PRIORITY',len(rows),'rows;',sum(x['applicable'] for x in rows),'applicable;',len(failed),'failed',failed,flush=True)
    return all(x['passed'] for x in groups)


if __name__=='__main__':
    sys.exit(0 if run_round4('--old' in sys.argv) else 1)
