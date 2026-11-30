"""Minute execution, close-confirmed decisions, one position, pessimistic OHLC paths."""
from dataclasses import asdict, dataclass
import math
import time
import numpy as np
import pandas as pd
from .api import Bar, History, Intent, PositionView, Context, context
from types import MappingProxyType
from .bars import resample, utc_index, session_mask, MINUTE

BASE_COST_BPS = {'XAU':2.0,'BTC':8.0,'EURUSD':1.0,'GBPUSD':1.0,'USDJPY':1.0,'NAS':1.0,'SPY':1.0}
BASE_COST_BPS.update({s:1. for s in ('TSLA','NVDA','QQQ','AAPL','MSFT','AMZN','AUDUSD')})
BASE_COST_BPS.update(ETH=8.,EURGBP=2.,GBPJPY=2.,AUDJPY=2.)
TRADE_COLUMNS = ['entry_time','exit_time','entry_price','exit_price','direction','exit_reason',
    'initial_stop','stop_distance','gross_return','cost_bps','net_return','gross_r','net_r',
    'hold_minutes','entry_index','exit_index','exit_at_open']


@dataclass
class Result:
    trades: pd.DataFrame
    signals: pd.DataFrame
    events: pd.DataFrame
    seconds: float
    primary_bars: pd.DataFrame
    correction_counts: dict = None
    correction_impacts: dict = None
    ruling_counts: dict = None
    ruling_events: list = None


def _timestamp(value):
    if value is None:
        return None
    t = pd.Timestamp(value)
    if t.tzinfo is None:
        raise ValueError('Use timezone-aware times')
    return t.tz_convert('UTC')


def reprice(trades, cost_bps):
    t = trades.copy()
    t['cost_bps'] = float(cost_bps)
    t['net_return'] = t.gross_return - cost_bps/10000
    risk = t.stop_distance/t.entry_price
    t['gross_r'] = t.gross_return/risk
    t['net_r'] = t.net_return/risk
    return t


def run(minutes, strategy, symbol='XAU', cost_bps=None, delay_bars=0, intraday_minimum=None):
    """delay_bars is solely for the explicit extra-lag experiment. Default is zero."""
    started = time.perf_counter()
    if delay_bars < 0 or int(delay_bars) != delay_bars:
        raise ValueError('Negative/noninteger lag forbidden')
    configured = strategy.roundtrip_cost_bps
    cost = (BASE_COST_BPS[symbol] if configured is None else float(configured)) if cost_bps is None else float(cost_bps)
    if cost < 0:
        raise ValueError('cost must be nonnegative')
    # BEGIN BATCH_A S16_PREPARE
    if getattr(strategy, 'close_deadline_clock', None) is not None and 'ib_gap_restore' not in minutes:
        from .ib_support import prepare_ib_minutes
        minutes = prepare_ib_minutes(minutes, strategy.close_deadline_clock)
    # END BATCH_A S16_PREPARE
    decision_minutes=minutes
    if getattr(strategy,'decision_session_only',False):
        decision_minutes=minutes.loc[session_mask(minutes.timestamp,**strategy.entry_session)]
    # BEGIN BATCH_A S16_DECISION_WINDOW
    if getattr(strategy, 'decision_window', None) is not None:
        decision_mask = minutes.ib_decision_window.to_numpy(bool) if getattr(strategy, 'ib_decision_cache', False) and 'ib_decision_window' in minutes else session_mask(minutes.timestamp, **strategy.decision_window)
        decision_minutes = minutes.loc[decision_mask]
    # END BATCH_A S16_DECISION_WINDOW
    frames = {tf:resample(decision_minutes, tf, strategy.day_mode) for tf in strategy.timeframes}
    # Batch C opt-in only; the historical resampling path above is preserved.
    if hasattr(strategy,'build_frames'):
        frames = strategy.build_frames(decision_minutes)
    if intraday_minimum is None:intraday_minimum=getattr(strategy,'intraday_minimum',None)
    if intraday_minimum is not None:
        assert strategy.timeframes==('4h_utc01',) and symbol=='AUDJPY' and intraday_minimum==228
    strict = getattr(strategy,'strict_rules',False)
    sampled = strict and symbol in ('EURGBP','GBPJPY','AUDJPY')
    if strict:
        for tf in frames:
            if tf != '1D':
                eligible=frames[tf].complete_coverage if intraday_minimum is None else frames[tf].minute_count>=intraday_minimum
                frames[tf] = frames[tf].loc[eligible].reset_index(drop=True)
            if getattr(strategy,'decision_session_only',False):
                frames[tf]=frames[tf].loc[session_mask(frames[tf].open_time,**strategy.entry_session)].reset_index(drop=True)
    primary_tf = strategy.timeframes[0]
    primary = frames[primary_tf]
    daily_observed_start=utc_index(primary.first_minute).asi8 if primary_tf=='1D' and getattr(strategy,'exact_daily_entry',False) else None
    # An unclosed final bar is still an execution venue. It must never enter history.
    execution_bars = primary if strict else resample(minutes, primary_tf, strategy.day_mode, completed_only=False)
    ts = utc_index(minutes.timestamp)
    ns = ts.asi8
    n = len(ns)
    signal_days = minutes.signal_day.to_numpy(dtype=bool) if 'signal_day' in minutes else np.ones(n,dtype=bool)
    from .gaps import gap_after
    long_gap_after = gap_after(minutes,symbol) if strict else set()
    reset_times = sorted(ns[j+1] for j in long_gap_after)
    reset_cursor=0
    last_signal_close = None
    last_exit_time = None
    op, hi, lo, cl = (minutes[c].to_numpy(dtype=float) for c in ('open','high','low','close'))
    allowed = np.ones(n, dtype=bool) if strategy.entry_session is None else session_mask(ts, **strategy.entry_session)
    if hasattr(strategy,'entry_mask'):
        allowed &= strategy.entry_mask(ts)
        # M02: execution window belongs to this result, never to the input frame.
    closes = {tf:utc_index(f.close_time).asi8 for tf, f in frames.items()}
    bars = {tf:[Bar(r.open_time, r.close_time, r.open, r.high, r.low, r.close,
                       r.minute_count, r.complete_coverage) for r in f.itertuples(index=False)]
            for tf, f in frames.items()}
    histories = {tf:History() for tf in frames}
    cursors = {tf:0 for tf in frames}
    p_first = np.searchsorted(ns, utc_index(execution_bars.first_minute).asi8)
    signals, events, trades = [], [], []
    actions = {}
    pos = None
    pending = None
    correction_counts={c:0 for c in ('C1','C2','C3','C4','C5','C6','E5','E6','E7')}
    correction_impacts=correction_counts.copy()
    ruling_counts=dict(opening_exit_combinations=0,changed_exit_price=0,reason_only=0,time_only=0,unchanged=0,s17_daily_recovery_reset=0,side95_incomplete_qualified_buckets=int((primary.minute_count<240).sum()) if intraday_minimum is not None else 0,by_exit={},by_walk={})
    ruling_events=[]
    c5_positions=set()
    delayed_management=set()

    def event(t, kind, **kw):
        events.append({'time':t, 'kind':kind, **kw})

    def view():
        return None if pos is None else PositionView(pos['d'],pos['time'],pos['price'],pos['stop'],pos['tp'])

    def finish(i, price, why, at_open=True):
        nonlocal pos, last_exit_time
        if pos is None:
            return
        when = ts[i] if at_open and not sampled else ts[i]+pd.Timedelta(minutes=1)
        last_exit_time = when
        gross = pos['d']*(price/pos['price']-1)
        distance = pos['risk']
        risk_pct = distance/pos['price'] if distance is not None else float('nan')
        trades.append({'entry_time':pos['time'],'exit_time':when,
            'entry_price':pos['price'],'exit_price':float(price),'direction':pos['d'],
            'exit_reason':why,'initial_stop':pos['initial_stop'],'stop_distance':distance,
            'gross_return':gross,'cost_bps':cost,'net_return':gross-cost/10000,
            'gross_r':gross/risk_pct,'net_r':(gross-cost/10000)/risk_pct,
            'hold_minutes':(when-pos['time']).total_seconds()/60,
            'entry_index':pos['index'],'exit_index':i,'exit_at_open':at_open})
        event(when, 'exit', direction=pos['d'], price=float(price), reason=why)
        if hasattr(strategy,'on_exit'):
            strategy.on_exit(MappingProxyType(trades[-1]))
        pos = None

    def check_intent(q):
        if not isinstance(q, Intent) or q.target not in (None,-1,0,1):
            raise ValueError('strategy must return Intent or None')
        if q.order_type not in ('market','stop','limit'):
            raise ValueError('unknown order type')
        if q.order_type != 'market' and (q.price is None or not math.isfinite(q.price) or q.price <= 0):
            raise ValueError('pending order requires positive price')
        for field in ('stop','take_profit','stop_distance','trail_distance','rr'):
            value = getattr(q, field)
            if value is not None and (not math.isfinite(value) or value <= 0):
                raise ValueError(field+' must be positive finite')
        if q.stop is not None and q.stop_distance is not None:
            raise ValueError('choose stop or stop_distance')
        if q.rr is not None and q.take_profit is not None:
            raise ValueError('choose rr or take_profit')
        for field in ('max_bars','max_hold_minutes'):
            value = getattr(q, field)
            if value is not None and (value <= 0 or int(value) != value):
                raise ValueError(field+' must be positive integer')
        for field in ('exit_at','expires_at'):
            _timestamp(getattr(q, field))

    def enter(i, price, q, intrabar=False):
        nonlocal pos
        d = q.target
        fill_time = ts[i]+pd.Timedelta(minutes=1) if intrabar or sampled else ts[i]
        stop = q.stop
        if q.stop_distance is not None:
            stop = price-d*q.stop_distance
        if stop is None and q.trail_distance is not None:
            stop = price-d*q.trail_distance
        risk = None if stop is None else d*(price-stop)
        tp = q.take_profit
        if q.rr is not None:
            if risk is None:
                raise ValueError('RR requires initial stop')
            tp = price+d*risk*q.rr
        # BEGIN BATCH_A S15_MIN_TARGET_R
        minimum_target_rr = getattr(strategy, 'minimum_target_rr', None)
        if minimum_target_rr is not None and risk is not None and risk > 0 and tp is not None and d*(tp-price) < minimum_target_rr*risk:
            event(ts[i], 'rejected', reason='target below required actual-fill R multiple')
            if getattr(strategy, 'qual', 0):
                correction_counts['C6'] += 1; strategy.qualification_rejected = True
            return False
        # END BATCH_A S15_MIN_TARGET_R
        if (stop is not None and stop <= 0) or (risk is not None and risk <= 0) or (tp is not None and d*(tp-price) <= 0):
            event(ts[i], 'rejected', reason='fill beyond initial stop/target')
            if getattr(strategy,'qual',0):
                correction_counts['C6']+=1;strategy.qualification_rejected=True
            return False
        if q.exit_at is not None and _timestamp(q.exit_at) <= fill_time:
            event(ts[i], 'rejected', reason='exit deadline already passed')
            return False
        if pos is not None:
            finish(i,price,'reverse', not intrabar)
        p_bar = int(np.searchsorted(p_first, i, side='right')-1)
        due_index = n
        if q.max_bars is not None and p_bar+q.max_bars < len(p_first):
            due_index = int(p_first[p_bar+q.max_bars])
        deadline = _timestamp(q.exit_at)
        if q.max_hold_minutes is not None:
            hold_deadline = fill_time+pd.Timedelta(minutes=q.max_hold_minutes)
            deadline = hold_deadline if deadline is None else min(deadline,hold_deadline)
        pos = {'d':d,'time':fill_time,
            'price':float(price),'index':i,'stop':stop,'initial_stop':stop,'risk':risk,
            'tp':tp,'trail':q.trail_distance,'best':float(price),'deadline':deadline,
            'due_index':due_index,'intrabar_entry':intrabar}
        # BEGIN BATCH_A S16_FILL_DEADLINE
        if getattr(strategy, 'close_deadline_clock', None) is not None:
            from .bars import NY
            local_day = str(pos['time'].tz_convert(NY).date())
            close_hour, close_minute = divmod(strategy.close_deadline_clock, 60)
            pos['close_deadline'] = pd.Timestamp(f'{local_day} {close_hour:02d}:{close_minute:02d}', tz=NY).tz_convert('UTC')
        # END BATCH_A S16_FILL_DEADLINE
        if hasattr(q,'channel_exit'):
            pos['channel_exit']=q.channel_exit
        # Intraminute event time is conservatively stamped at minute-close; exact tick time is unknown.
        event(pos['time'], 'entry', direction=d, price=float(price), reason=q.order_type)
        if hasattr(strategy,'on_entry'):
            strategy.on_entry(pos['time'])
        return True

    # BEGIN BATCH_A S16_EXECUTION_STATE
    ib_restore = minutes.ib_gap_restore.to_numpy(bool) if getattr(strategy, 'close_deadline_clock', None) is not None else None
    if ib_restore is not None:
        correction_counts.update(IB_gap_openTP_only=0, IB_gap_openTP_dual=0)
    # END BATCH_A S16_EXECUTION_STATE
    for i in range(n):
        # Multiple primary bars can close across a quote gap. Process each at its true close.
        while cursors[primary_tf] < len(primary) and closes[primary_tf][cursors[primary_tf]] <= ns[i]:
            k = cursors[primary_tf]
            now_ns = closes[primary_tf][k]
            for tf in frames:
                while cursors[tf] < len(bars[tf]) and closes[tf][cursors[tf]] <= now_ns:
                    histories[tf]._append_closed(bars[tf][cursors[tf]])
                    cursors[tf] += 1
            now = pd.Timestamp(now_ns, tz='UTC')
            if strict:
                bar=bars[primary_tf][k]
                reset=False
                while reset_cursor<len(reset_times) and (bar.open_time.value if daily_observed_start is None else daily_observed_start[k])>=reset_times[reset_cursor]:
                    if daily_observed_start is not None and bar.open_time.value<reset_times[reset_cursor]:ruling_counts['s17_daily_recovery_reset']+=1
                    reset=True;reset_cursor+=1
                broken=last_signal_close is not None and bar.open_time > last_signal_close
                day_ok=signal_days[max(0,int(np.searchsorted(ns,now_ns)-1))]
                # Daily quotes span scheduled closures; daily shape uses consecutive valid days.
                permission=bool(day_ok and (primary_tf=='1D' or not broken))
                q = strategy.on_close(Context(now,MappingProxyType(histories),view(),permission,broken,reset))
                last_signal_close=bar.close_time
                if q is not None and q.target in (-1,1) and (not permission or last_exit_time==now):
                    q=None
            else:
                q = strategy.on_close(context(now,histories,view()))
            if q is not None:
                if strict and any(getattr(q,f) is not None and getattr(q,f)<=0 for f in ('stop','take_profit')):
                    event(now,'rejected',reason='nonpositive protective price')
                    continue
                check_intent(q)
                if strict:
                    execute_index=int(np.searchsorted(ns,now_ns))
                    if primary_tf!='1D' and (execute_index==n or ns[execute_index]!=now_ns):
                        if q.target in (-1,1):execute_index=n
                        elif q.target is None and execute_index<n:
                            # C5: confirmed management survives a missing first quote.
                            correction_counts['C5']+=1
                            delayed_management.add(id(q))
                            if pos is not None:c5_positions.add(pos['index'])
                    # C3: never execute an old decision across a reset boundary.
                    if getattr(strategy,'exact_daily_entry',False) and q.target in (-1,1) and (execute_index==n or ns[execute_index]!=now_ns):
                        execute_index=n
                    if q.target in (-1,1) and execute_index<n:
                        cut=int(np.searchsorted(reset_times,bar.open_time.value,side='right'))
                        if cut<len(reset_times) and reset_times[cut]<=ns[execute_index]:
                            correction_counts['C3']+=1;correction_impacts['C3']+=1
                            event(now,'correction_C3',reason='stale entry cancelled at gap/segment boundary')
                            execute_index=n
                else:
                    execute_bar = k+1+delay_bars
                    execute_index = int(p_first[execute_bar]) if execute_bar < len(p_first) else n
                if execute_index < i:
                    raise RuntimeError('Execution before signal availability')
                record = asdict(q)
                record.update(signal_time=now, decision_bar=k,
                    execution_time=ts[execute_index] if execute_index < n else pd.NaT)
                signals.append(record)
                if execute_index < n:
                    actions.setdefault(execute_index,[]).append(q)
        # BEGIN BATCH_A S16_RESTORE_EXIT
        if ib_restore is not None and ib_restore[i] and pos is not None:
            if pos['tp'] is not None and pos['d']*(op[i]-pos['tp']) >= 0:
                hit_sl = pos['stop'] is not None and (lo[i] <= pos['stop'] if pos['d'] == 1 else hi[i] >= pos['stop'])
                key = 'IB_gap_openTP_dual' if hit_sl else 'IB_gap_openTP_only'
                correction_counts[key] += 1
            actions.setdefault(i, []).insert(0, Intent(0, reason='data_gap_administrative'))
        # END BATCH_A S16_RESTORE_EXIT
        deadline_reason=None
        if pos is not None and ((pos['deadline'] is not None and ts[i]>=pos['deadline']) or i>=pos['due_index']):
            deadline_reason='time' if pos['deadline'] is not None and ts[i]>=pos['deadline'] else 'max_bars'
            if not strict:finish(i,op[i],deadline_reason)
        opening_exit_reason=deadline_reason or next((q.reason for q in actions.get(i,[]) if q.target==0),None)
        if strict and pos is not None:
            # The newly completed daily middle band is the active S01 target
            # for the next quoted minute, including an opening gap.
            for management in actions.get(i,[]):
                if management.target is None:
                    if management.take_profit is not None:pos['tp']=management.take_profit
                    # R4-11 / shared 02: every confirmed stop is effective
                    # before this minute's protection, including on-time updates.
                    if management.stop is not None and (pos['stop'] is None or pos['d']*(management.stop-pos['stop'])>=0):
                        pos['stop']=management.stop
            d=pos['d'];stop=pos['stop'];tp=pos['tp']
            dual=(stop is not None and tp is not None and d*(op[i]-tp)>=0 and
                ((d==1 and lo[i]<=stop) or (d==-1 and hi[i]>=stop)))
            if opening_exit_reason is not None:
                stop_gap=stop is not None and d*(op[i]-stop)<=0
                target_gap=tp is not None and d*(op[i]-tp)>=0
                new_price=op[i] if stop_gap or not target_gap or sampled else tp
                new_reason='stop_gap' if stop_gap else 'take_profit' if target_gap else opening_exit_reason
                new_at_open=not (target_gap and not stop_gap)
                legacy_price=op[i];legacy_reason=opening_exit_reason;legacy_at_open=True
                if deadline_reason is None:
                    if stop_gap:legacy_reason='stop_gap'
                    elif target_gap and not dual:
                        legacy_price=op[i] if sampled else tp;legacy_reason='take_profit';legacy_at_open=False
                price_changed=bool(new_price!=legacy_price)
                reason_only=bool(not price_changed and new_reason!=legacy_reason)
                time_changed=bool(not sampled and new_at_open!=legacy_at_open)
                category='administrative_restore' if opening_exit_reason=='data_gap_administrative' else 'deadline' if deadline_reason else 'active'
                walk='open_sl' if stop_gap else 'open_tp_then_sl' if target_gap and dual else 'open_tp_only' if target_gap else 'neither'
                ruling_counts['opening_exit_combinations']+=1
                ruling_counts['changed_exit_price']+=int(price_changed)
                ruling_counts['reason_only']+=int(reason_only)
                ruling_counts['time_only']+=int(time_changed and not price_changed and new_reason==legacy_reason)
                ruling_counts['unchanged']+=int(not price_changed and not reason_only and not time_changed)
                for key,value in [('by_exit',category),('by_walk',walk)]:ruling_counts[key][value]=ruling_counts[key].get(value,0)+1
                ruling_events.append(dict(minute_index=i,entry_index=pos['index'],time=str(ts[i]),exit_category=category,exit_instruction=opening_exit_reason,walk=walk,direction=d,sampled=sampled,legacy_exit_price=float(legacy_price),legacy_exit_reason=legacy_reason,legacy_exit_at_open=legacy_at_open,new_exit_price=float(new_price),new_exit_reason=new_reason,new_exit_at_open=new_at_open,changed_price=price_changed,reason_only=reason_only,changed_time=time_changed))
            if dual and opening_exit_reason is None and d*(op[i]-stop)>0:
                correction_counts['C4']+=1;correction_impacts['C4']+=1
                event(ts[i],'correction_C4',reason='open-over-TP dual touch; SL first')
            if stop is not None and d*(op[i]-stop)<=0:
                finish(i,op[i],'stop_gap')
            elif tp is not None and d*(op[i]-tp)>=0 and (not dual or opening_exit_reason is not None):
                finish(i,op[i] if sampled else tp,'take_profit',False)
        if strict and deadline_reason is not None and pos is not None:finish(i,op[i],deadline_reason)
        for q in actions.pop(i,[]):
            # C5: consume even if a deadline/protection already closed the
            # position, so a later Intent can never inherit a recycled id.
            delayed_management.discard(id(q))
            if q.cancel_pending or q.target is not None:
                pending = None
            if q.target == 0:
                finish(i,op[i],q.reason)
            elif q.target in (-1,1):
                if strict and last_exit_time is not None and last_exit_time >= ts[i]:
                    continue
                if pos is not None and pos['d'] == q.target:
                    continue  # No pyramiding.
                if q.order_type == 'market':
                    if allowed[i] and (not strict or signal_days[i]) and (q.expires_at is None or ts[i] < _timestamp(q.expires_at)):
                        enter(i,op[i],q)
                    else:
                        event(ts[i],'rejected',reason='entry outside session')
                else:
                    pending = q
            else:
                if pos is not None:
                    if q.stop is not None:
                        if pos['stop'] is None or pos['d']*(q.stop-pos['stop']) >= 0:
                            pos['stop'] = q.stop  # Management cannot loosen a protective stop.
                    if q.take_profit is not None:
                        pos['tp'] = q.take_profit
                    if hasattr(q,'channel_exit'):
                        pos['channel_exit']=q.channel_exit
                    if q.trail_distance is not None:
                        pos['trail'] = q.trail_distance
                    if q.exit_at is not None:
                        pos['deadline'] = _timestamp(q.exit_at)
        # Existing protective orders have priority over a new intraminute pending fill.
        def protect(allow_profit=True):
            if pos is None:
                return
            d, stop, tp = pos['d'],pos['stop'],pos['tp']
            if stop is not None and ((d==1 and lo[i] <= stop) or (d==-1 and hi[i] >= stop)):
                gap = (d==1 and op[i] <= stop) or (d==-1 and op[i] >= stop)
                finish(i,op[i] if gap or sampled else stop,'stop_gap' if gap else 'stop',at_open=gap)
            elif allow_profit and tp is not None and ((d==1 and hi[i] >= tp) or (d==-1 and lo[i] <= tp)):
                # Limit target: never assume price improvement on a favorable opening gap.
                finish(i,cl[i] if sampled else tp,'take_profit',at_open=False)
        protect()
        # Separate strict channel order. Unlike SL it may move either way.
        # Full-minute protective SL has already run, so simultaneous SL wins.
        if pos is not None and pos.get('channel_exit') is not None:
            level=pos['channel_exit'];d=pos['d']
            if (lo[i]<level if d==1 else hi[i]>level):
                crossed_open=d*(op[i]-level)<0
                finish(i,op[i] if crossed_open else level,'channel_gap' if crossed_open else 'channel',crossed_open)
        if pending is not None:
            q = pending
            if q.expires_at is not None and ts[i] >= _timestamp(q.expires_at):
                event(ts[i],'expired',reason='pending expiry')
                pending = None
            elif allowed[i]:
                d, level = q.target,q.price
                if q.order_type == 'stop':
                    opening = d*(op[i]-level) >= 0
                    touched = hi[i] >= level if d==1 else lo[i] <= level
                else:
                    opening = d*(op[i]-level) <= 0
                    touched = lo[i] <= level if d==1 else hi[i] >= level
                if opening or touched:
                    pending = None
                    if enter(i,op[i] if opening else level,q,intrabar=not opening):
                        protect(allow_profit=opening)
        if pos is not None and pos['trail'] is not None:
            d = pos['d']
            pos['best'] = max(pos['best'],hi[i]) if d==1 else min(pos['best'],lo[i])
            new_stop = pos['best']-d*pos['trail']
            if pos['stop'] is None or d*(new_stop-pos['stop']) > 0:
                pos['stop'] = new_stop  # Updated AFTER minute's stops; effective next minute.
        # BEGIN BATCH_A S16_CLOSE_C
        if ib_restore is not None and pos is not None and ts[i]+pd.Timedelta(minutes=1) == pos['close_deadline']:
            finish(i, cl[i], 'session_close', False)
        # END BATCH_A S16_CLOSE_C
        if i in long_gap_after:
            finish(i,cl[i],'gap_administrative',False)
            if pending is not None:
                correction_counts['C3']+=1;correction_impacts['C3']+=1
                event(ts[i]+pd.Timedelta(minutes=1),'correction_C3',reason='pending entry cancelled at boundary')
                pending=None
    # Expose the final completed bar too, even though no next bar exists to trade it.
    while cursors[primary_tf] < len(primary) and closes[primary_tf][cursors[primary_tf]] <= ns[-1]+MINUTE:
        k = cursors[primary_tf]
        now_ns = closes[primary_tf][k]
        for tf in frames:
            while cursors[tf] < len(bars[tf]) and closes[tf][cursors[tf]] <= now_ns:
                histories[tf]._append_closed(bars[tf][cursors[tf]])
                cursors[tf] += 1
        if strict:
            bar=bars[primary_tf][k]
            reset=False
            while reset_cursor<len(reset_times) and (bar.open_time.value if daily_observed_start is None else daily_observed_start[k])>=reset_times[reset_cursor]:
                if daily_observed_start is not None and bar.open_time.value<reset_times[reset_cursor]:ruling_counts['s17_daily_recovery_reset']+=1
                reset=True;reset_cursor+=1
            broken=last_signal_close is not None and bar.open_time>last_signal_close
            q=strategy.on_close(Context(pd.Timestamp(now_ns,tz='UTC'),MappingProxyType(histories),view(),
                bool(signal_days[-1] and (primary_tf=='1D' or not broken)),broken,reset))
            last_signal_close=bar.close_time
        else:
            q = strategy.on_close(context(pd.Timestamp(now_ns,tz='UTC'),histories,view()))
        if q is not None:
            check_intent(q)
            signals.append({**asdict(q),'signal_time':pd.Timestamp(now_ns,tz='UTC'),
                'decision_bar':k,'execution_time':pd.NaT})
    finish(n-1,cl[-1],'end_data',False)
    for key,value in getattr(strategy,'correction_counts',{}).items():correction_counts[key]+=value
    for key,value in getattr(strategy,'correction_impacts',{}).items():correction_impacts[key]+=value
    correction_impacts['C5']=len(c5_positions)
    trade_frame=pd.DataFrame(trades,columns=TRADE_COLUMNS)
    if hasattr(strategy,'entry_mask'):trade_frame.attrs['batch_c_entry_mask']=allowed.copy()
    return Result(trade_frame,pd.DataFrame(signals),
        pd.DataFrame(events),time.perf_counter()-started,primary,correction_counts,correction_impacts,ruling_counts,ruling_events)
