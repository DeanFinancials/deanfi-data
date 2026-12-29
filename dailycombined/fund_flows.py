"""Build the Market Pulse ``fund_flows`` block from the ETFIQ collector output.

Input: ``etf-fund-flows/etf_flows_latest.json`` (or ``daily/<as_of>.json``), whose schema
is documented in deanfi-collectors ``etffundflows/README.md``. Only the latest edition
is read; the history file is for the dashboard.

The block is compact because the Market Pulse writer has a token budget. It is
``included`` only when the edition is recent (``is_fresh_edition``) and at least one
newsworthy threshold in ``FUND_FLOW_THRESHOLDS`` is met; ``relevance.triggers`` says
which, in priority order, so the writer leads with the first.

Honesty rules the block carries for the writer: the total is a *covered* total (never
"US ETF flows"), a flow dated ``as_of`` holds orders of ``order_date``, null means no
data (never 0), and ETFIQ must be credited with a link.
"""
from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

# Every newsworthiness threshold for the Market Pulse flow paragraph lives here.
# Proposed starting points from the ETF flows research (Part C2), calibrated loosely on
# ~63 days of covered totals while coverage was changing: recalibrate after 60+ days of
# stable coverage.
FUND_FLOW_THRESHOLDS: Dict[str, Any] = {
    # |covered 1D total| or |covered 1W total|, USD
    'headline_1d_usd': 10e9,
    'headline_1w_usd': 30e9,
    # |1W flow_pct| for a category or desk; the volatile desks use the higher bar
    'group_1w_pct': 1.0,
    'volatile_group_1w_pct': 2.0,
    'volatile_desks': ('crypto', 'leverage', 'themes'),
    # |1W flow_pct| for a sector, region or bond-duration segment, with enough asset coverage
    'rotation_1w_pct': 1.5,
    'rotation_min_coverage_pct': 40.0,
    # a fund in ETFIQ's unusual list (top 1% against its own year) with |flow| at least this
    'unusual_fund_usd': 2e9,
    # crypto box: a current streak of at least this many days, or |1W crypto desk flow|
    'crypto_streak_days': 5,
    'crypto_1w_usd': 1e9,
    # an edition is fresh if its order_date is the market date or at most this many
    # NYSE sessions earlier (ETFIQ lags 1-2 sessions)
    'max_order_lag_sessions': 2,
}

TRIGGER_PRIORITY = ('headline', 'group', 'rotation', 'unusual_fund', 'crypto')

ROTATION_PANELS = ('sectors', 'regions', 'bond_duration')
TOP_N = 3
UNUSUAL_LIMIT = 5
TRIGGERS_PER_KIND = 2
# ETFIQ's 1W is "the last five trading days" (https://etfiq.com/methodology/flows); 1M is the
# trading days since the same date a month earlier.
SPAN_1W = 'over the past five trading days'

ETF_FLOWS_DIR = 'etf-fund-flows'
LATEST_FILE = 'etf_flows_latest.json'
PREVIOUS_INPUT = Path('dailycombined') / 'market_pulse_input.json'


def _num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def load_edition(data_dir: Path, market_date: Optional[str]) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Return (edition, relative source path) for the newest as_of on or before market_date."""
    flows_dir = data_dir / ETF_FLOWS_DIR
    latest_path = flows_dir / LATEST_FILE
    latest = _read_json(latest_path)
    latest_as_of = _dict(_dict(latest).get('meta')).get('as_of')
    if latest and (not market_date or (isinstance(latest_as_of, str) and latest_as_of <= market_date)):
        return latest, f'{ETF_FLOWS_DIR}/{LATEST_FILE}'

    if not market_date:
        return None, None
    daily_dir = flows_dir / 'daily'
    candidates = sorted(
        p for p in daily_dir.glob('*.json') if len(p.stem) == 10 and p.stem <= market_date
    ) if daily_dir.is_dir() else []
    for path in reversed(candidates):
        payload = _read_json(path)
        if payload:
            return payload, f'{ETF_FLOWS_DIR}/daily/{path.name}'
    return None, None


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


# NYSE full-day closures (checked against pandas_market_calendars) and 13:00 ET early closes
# (checked against https://www.nyse.com/markets/hours-calendars). The holidays back the
# freshness check when the ^GSPC trading-day history does not reach the market date; both sets
# back next_nyse_session and nyse_close_time_et. Add the next year to both, and to
# NYSE_CALENDAR_YEARS, before they run out.
NYSE_CALENDAR_YEARS = ('2026', '2027')
NYSE_HOLIDAYS = frozenset({
    '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03',
    '2026-09-07', '2026-11-26', '2026-12-25',
    '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05',
    '2027-09-06', '2027-11-25', '2027-12-24',
})
NYSE_EARLY_CLOSES = frozenset({
    '2026-11-27', '2026-12-24',
    '2027-11-26',
})
NYSE_REGULAR_CLOSE_ET = '16:00'
NYSE_EARLY_CLOSE_ET = '13:00'
# Warn (non-blocking) this many days before the NYSE calendar's last covered day.
NYSE_CALENDAR_EXPIRY_WARNING_DAYS = 60


class NyseCalendarYearMissing(ValueError):
    """Raised when a date falls in a year NYSE_HOLIDAYS / NYSE_EARLY_CLOSES do not cover."""


def iso_date(value: Any) -> Optional[str]:
    """The value if it is a real YYYY-MM-DD date (so '2026-11-00' is rejected), else None."""
    if not isinstance(value, str) or len(value) != 10 or value[4] != '-' or value[7] != '-':
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def nyse_sessions_ending(market_date: str, count: int) -> List[str]:
    """The last ``count`` NYSE sessions on or before market_date, from NYSE_HOLIDAYS."""
    out: List[str] = []
    day = date.fromisoformat(market_date)
    while len(out) < count:
        if day.weekday() < 5 and day.isoformat() not in NYSE_HOLIDAYS:
            out.append(day.isoformat())
        day -= timedelta(days=1)
    return sorted(out)


def next_nyse_session(market_date: str) -> str:
    """The first NYSE session after market_date (weekends and NYSE_HOLIDAYS skipped).

    Raises :class:`NyseCalendarYearMissing` when the search reaches a year outside
    NYSE_CALENDAR_YEARS, where an unknown holiday could be taken for a session.
    """
    day = date.fromisoformat(market_date) + timedelta(days=1)
    while True:
        if str(day.year) not in NYSE_CALENDAR_YEARS:
            raise NyseCalendarYearMissing(
                f"NYSE calendar covers {', '.join(NYSE_CALENDAR_YEARS)}; the session after {market_date} "
                f"falls in {day.year}: add its holidays and early closes to dailycombined/fund_flows.py"
            )
        if day.weekday() < 5 and day.isoformat() not in NYSE_HOLIDAYS:
            return day.isoformat()
        day += timedelta(days=1)


def nyse_calendar_expiry_warning(market_date: Optional[str]) -> Optional[str]:
    """A non-blocking warning when market_date is within NYSE_CALENDAR_EXPIRY_WARNING_DAYS
    of 31 December of the last year in NYSE_CALENDAR_YEARS, else None."""
    current = iso_date(market_date)
    if current is None:
        return None
    last_year = max(int(year) for year in NYSE_CALENDAR_YEARS)
    calendar_end = date(last_year, 12, 31)
    days_left = (calendar_end - date.fromisoformat(current)).days
    if 0 <= days_left <= NYSE_CALENDAR_EXPIRY_WARNING_DAYS:
        return (
            f"NYSE holiday calendar ends {calendar_end.isoformat()}; add {last_year + 1} holidays and "
            f"early closes to dailycombined/fund_flows.py"
        )
    return None


def nyse_close_time_et(session_date: str) -> str:
    """'13:00' on an NYSE early-close session, else '16:00' (America/New_York)."""
    return NYSE_EARLY_CLOSE_ET if session_date in NYSE_EARLY_CLOSES else NYSE_REGULAR_CLOSE_ET


def is_fresh_edition(order_date: Optional[str], market_date: Optional[str], sessions: Iterable[str]) -> bool:
    """True when order_date is the market date or one of the allowed earlier NYSE sessions.

    ``sessions`` are the NYSE sessions ending at market_date, at least
    ``max_order_lag_sessions + 1`` of them. order_date must be one of them, so a holiday or a
    malformed date is never fresh.
    """
    if not market_date:
        return True
    order_date = iso_date(order_date)
    if order_date is None or order_date > market_date:
        return False
    window = sorted(sessions)[-(FUND_FLOW_THRESHOLDS['max_order_lag_sessions'] + 1):]
    return order_date in window


def _window(win: Any, keys: Iterable[str] = ('flow_usd', 'flow_pct')) -> Optional[Dict[str, Any]]:
    win = _dict(win)
    if not win:
        return None
    return {key: win.get(key) for key in keys}


def _group_rows(groups: Any) -> List[Dict[str, Any]]:
    rows = []
    for group in _list(groups):
        windows = _dict(_dict(group).get('windows'))
        rows.append({
            'id': group.get('id'),
            'label': group.get('label'),
            '1D': _window(windows.get('1D')),
            '1W': _window(windows.get('1W'), ('flow_usd', 'flow_pct', 'coverage_assets_pct')),
        })
    return rows


def _rotation_candidates(rotation: Dict[str, Any]) -> List[Dict[str, Any]]:
    # A segment can sit in two panels (the US region bucket holds the US sector segments),
    # so each segment counts once, under the first panel that lists it.
    out = []
    seen: set[str] = set()
    for panel in ROTATION_PANELS:
        block = _dict(rotation.get(panel))
        for row in _list(block.get('rows')):
            segment = row.get('segment') if isinstance(row, dict) else None
            if segment in seen:
                continue
            if segment:
                seen.add(segment)
            win = _dict(_dict(row.get('windows')).get('1W'))
            pct = _num(win.get('flow_pct'))
            if pct is None or _num(win.get('flow_usd')) is None:
                continue
            out.append({
                'panel': panel,
                'label': row.get('label'),
                'bucket': row.get('bucket'),
                'flow_usd': win.get('flow_usd'),
                'flow_pct': pct,
                'coverage_assets_pct': win.get('coverage_assets_pct'),
            })
    out.sort(key=lambda r: abs(r['flow_pct']), reverse=True)
    return out


def _movers(top_movers: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for window in ('1D', '1W'):
        block = _dict(top_movers.get(window))
        out[window] = {
            side: [
                {key: row.get(key) for key in ('ticker', 'name', 'flow_usd', 'flow_pct', 'round_trip_usd')}
                for row in _list(block.get(side))[:TOP_N]
                if isinstance(row, dict)
            ]
            for side in ('inflows', 'outflows')
        }
    return out


def _unusual(signals: Dict[str, Any], well_known: set[str]) -> List[Dict[str, Any]]:
    unusual = _dict(signals.get('unusual'))
    rows = []
    for window in ('day', 'week'):
        for row in _list(unusual.get(window)):
            if not isinstance(row, dict) or _num(row.get('flow_usd')) is None:
                continue
            big = abs(row['flow_usd']) >= FUND_FLOW_THRESHOLDS['unusual_fund_usd']
            if row.get('ticker') not in well_known and not big:
                continue
            rows.append({
                'ticker': row.get('ticker'),
                'name': row.get('name'),
                'window': '1D' if window == 'day' else '1W',
                'flow_usd': row.get('flow_usd'),
                'rank': row.get('rank'),
                'of': row.get('of'),
            })
    rows.sort(key=lambda r: abs(r['flow_usd']), reverse=True)
    return rows[:UNUSUAL_LIMIT]


def _crypto(crypto: Dict[str, Any]) -> Dict[str, Any]:
    desk = _dict(_dict(crypto.get('desk_total')).get('windows'))
    funds = []
    for fund in _list(crypto.get('funds')):
        if not isinstance(fund, dict):
            continue
        streak = _dict(fund.get('streak'))
        week = _dict(_dict(fund.get('windows')).get('1W'))
        funds.append({
            'ticker': fund.get('ticker'),
            'status': fund.get('status'),
            '1D_flow_usd': _dict(fund.get('day')).get('flow_usd'),
            '1W_flow_usd': week.get('flow_usd') if week else None,
            'streak': {k: streak.get(k) for k in ('side', 'days', 'flow_usd')} if streak else None,
        })
    return {
        'label': crypto.get('label'),
        'desk_1D': _window(desk.get('1D')),
        'desk_1W': _window(desk.get('1W')),
        'funds': funds,
    }


def _fmt_usd(value: float) -> str:
    sign = '-' if value < 0 else '+'
    value = abs(value)
    if value >= 1e9:
        return f'{sign}${value / 1e9:.1f}B'
    return f'{sign}${value / 1e6:.0f}M'


def find_triggers(block: Dict[str, Any], rotation_all: List[Dict[str, Any]], unusual_all: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Thresholds the edition meets, in TRIGGER_PRIORITY order (the strongest TRIGGERS_PER_KIND of each kind)."""
    t = FUND_FLOW_THRESHOLDS
    triggers: List[Dict[str, Any]] = []
    headline = block['headline']
    for window, key, span in (('1D', 'headline_1d_usd', 'on the day'), ('1W', 'headline_1w_usd', SPAN_1W)):
        flow = _num(_dict(headline.get(window)).get('flow_usd'))
        if flow is not None and abs(flow) >= t[key]:
            triggers.append({'kind': 'headline', 'window': window, 'strength': abs(flow) / t[key],
                             'detail': f'covered net flow {_fmt_usd(flow)} {span}'})

    for kind, rows in (('category', block['categories']), ('desk', block['desks'])):
        for row in rows:
            pct = _num(_dict(row.get('1W')).get('flow_pct'))
            if pct is None:
                continue
            bar = t['volatile_group_1w_pct'] if kind == 'desk' and row.get('id') in t['volatile_desks'] else t['group_1w_pct']
            if abs(pct) >= bar:
                detail = f"{row.get('label')} {kind} flow {pct:+.2f}% of assets"
                flow = _num(row['1W'].get('flow_usd'))
                if flow is not None:
                    detail += f' ({_fmt_usd(flow)})'
                detail += f' {SPAN_1W}'
                triggers.append({'kind': 'group', 'window': '1W', 'strength': abs(pct) / bar, 'detail': detail})

    for row in rotation_all:
        coverage = _num(row.get('coverage_assets_pct'))
        if abs(row['flow_pct']) >= t['rotation_1w_pct'] and coverage is not None and coverage >= t['rotation_min_coverage_pct']:
            triggers.append({'kind': 'rotation', 'window': '1W', 'strength': abs(row['flow_pct']) / t['rotation_1w_pct'],
                             'detail': f"{row['label']} ({row['panel']}) flow {row['flow_pct']:+.2f}% of assets ({_fmt_usd(row['flow_usd'])}) {SPAN_1W}"})

    for row in unusual_all:
        if abs(row['flow_usd']) >= t['unusual_fund_usd']:
            triggers.append({'kind': 'unusual_fund', 'window': row['window'], 'strength': abs(row['flow_usd']) / t['unusual_fund_usd'],
                             'detail': f"{row['ticker']} flow {_fmt_usd(row['flow_usd'])} {'on the day' if row['window'] == '1D' else SPAN_1W}, "
                                       f"rank {row['rank']} of {row['of']} against its own year"})

    crypto = block['crypto']
    for fund in crypto['funds']:
        streak = fund.get('streak') or {}
        days = _num(streak.get('days'))
        if days is not None and days >= t['crypto_streak_days']:
            triggers.append({'kind': 'crypto', 'window': 'streak', 'strength': days / t['crypto_streak_days'],
                             'detail': f"{fund['ticker']} {int(days)}-day {streak.get('side')}flow streak"})
    desk_1w = _num(_dict(crypto.get('desk_1W')).get('flow_usd'))
    if desk_1w is not None and abs(desk_1w) >= t['crypto_1w_usd']:
        triggers.append({'kind': 'crypto', 'window': '1W', 'strength': abs(desk_1w) / t['crypto_1w_usd'],
                         'detail': f'covered crypto desk flow {_fmt_usd(desk_1w)} {SPAN_1W}'})

    # Priority order first, then how far past its bar each trigger is (strength = value / bar).
    triggers.sort(key=lambda trig: (TRIGGER_PRIORITY.index(trig['kind']), -trig['strength']))
    kept: List[Dict[str, Any]] = []
    for trig in triggers:
        if sum(1 for k in kept if k['kind'] == trig['kind']) < TRIGGERS_PER_KIND:
            trig['strength'] = round(trig['strength'], 2)
            kept.append(trig)
    return kept


def whole_pct(pct: float) -> int:
    """Nearest whole percent, halves rounded up (57.5 -> 58), as the website's coverage label."""
    return math.floor(pct + 0.5)


def coverage_short(coverage: Dict[str, Any]) -> str:
    """Short coverage caveat for prose, from the file's coverage block."""
    pct = _num(coverage.get('daily_assets_pct'))
    issuers = [row.get('issuer') for row in _list(coverage.get('excluded_issuers')) if isinstance(row, dict) and row.get('issuer')]
    named = ', '.join(issuers[:3]) if issuers else 'several issuers'
    share = f'~{whole_pct(pct)}% of US ETF assets' if pct is not None else 'part of US ETF assets'
    return f'flows across ETFs with daily data ({share}; {named} and others not included)'


def build_fund_flows_block(edition: Dict[str, Any], source_path: str) -> Dict[str, Any]:
    """Compact writer block from one ETFIQ edition (no freshness check here)."""
    meta = _dict(edition.get('meta'))
    source = _dict(edition.get('source'))
    coverage = _dict(edition.get('coverage'))
    headline = _dict(edition.get('headline'))
    windows = _dict(headline.get('windows'))
    well_known = {
        f.get('ticker') for f in _list(_dict(edition.get('barometer')).get('funds')) if isinstance(f, dict)
    } | {f.get('ticker') for f in _list(_dict(edition.get('crypto')).get('funds')) if isinstance(f, dict)}

    rotation_all = _rotation_candidates(_dict(edition.get('rotation')))
    unusual_all = _unusual(_dict(edition.get('signals')), well_known)

    block: Dict[str, Any] = {
        'as_of': meta.get('as_of'),
        'order_date': meta.get('order_date'),
        'source': {
            'publisher': source.get('publisher'),
            'url': source.get('url'),
            'license_url': source.get('license_url'),
            'cite_as': source.get('cite_as'),
            'file': source_path,
            # Other sources used for funds ETFIQ was late on; the article credits them.
            'fallbacks': [
                {key: row.get(key) for key in ('source', 'funds', 'sessions')}
                for row in _list(meta.get('fallbacks')) if isinstance(row, dict) and row.get('source')
            ],
        },
        'coverage': {
            'daily_assets_pct': coverage.get('daily_assets_pct'),
            'daily_funds': coverage.get('daily_funds'),
            'excluded_issuers': [
                row.get('issuer') for row in _list(coverage.get('excluded_issuers')) if isinstance(row, dict)
            ],
            'statement': coverage.get('statement'),
            'short': coverage_short(coverage),
        },
        'headline': {
            window: _window(windows.get(window), ('flow_usd', 'flow_pct', 'funds_with_flow', 'coverage_assets_pct', 'from', 'to', 'sessions'))
            for window in ('1D', '1W')
        },
        'categories': _group_rows(edition.get('categories')),
        'desks': _group_rows(edition.get('desks')),
        'rotation_top': [
            row for row in rotation_all
            if (_num(row.get('coverage_assets_pct')) or 0) >= FUND_FLOW_THRESHOLDS['rotation_min_coverage_pct']
        ][:TOP_N],
        'top_movers': _movers(_dict(edition.get('top_movers'))),
        'unusual': unusual_all,
        'crypto': _crypto(_dict(edition.get('crypto'))),
    }
    triggers = find_triggers(block, rotation_all, unusual_all)
    block['relevance'] = {
        'newsworthy': bool(triggers),
        'lead': triggers[0] if triggers else None,
        'triggers': triggers,
    }
    return block


def previous_last_reported(data_dir: Path) -> Optional[Dict[str, str]]:
    """The edition the last Market Pulse input says was last reported, and on which market date.

    Reads the committed ``dailycombined/market_pulse_input.json`` (the last run's output, read
    before this run overwrites it). An included block reports its own ``as_of``; an omitted one
    carries ``last_reported`` forward, so a rerun after a suppressed day still knows the edition
    was reported. ETFIQ can skip or lag editions, so without this consecutive articles would
    repeat the same flows.
    """
    previous = _read_json(data_dir / PREVIOUS_INPUT)
    if not previous:
        return None
    module = _dict(_dict(previous.get('optional_context')).get('fund_flows'))
    if module.get('status') == 'included':
        as_of = iso_date(_dict(module.get('data')).get('as_of'))
        market_date = iso_date(_dict(previous.get('metadata')).get('market_date'))
        if as_of and market_date:
            return {'as_of': as_of, 'market_date': market_date}
    carried = _dict(module.get('last_reported'))
    as_of, market_date = iso_date(carried.get('as_of')), iso_date(carried.get('market_date'))
    return {'as_of': as_of, 'market_date': market_date} if as_of and market_date else None


def evaluate(data_dir: Path, market_date: Optional[str], sessions: List[str]) -> Dict[str, Any]:
    """Load the edition for market_date and return status, reason and block.

    status: ``ok`` (fresh, not yet reported and newsworthy), ``stale``, ``low_relevance`` or ``missing``.
    """
    edition, source_path = load_edition(data_dir, market_date)
    if not edition or source_path is None:
        return {'status': 'missing', 'reason': 'No ETFIQ fund flow edition on or before the market date',
                'block': None, 'source': f'{ETF_FLOWS_DIR}/{LATEST_FILE}', 'last_updated': None,
                'last_reported': previous_last_reported(data_dir)}

    block = build_fund_flows_block(edition, source_path)
    last_updated = _dict(edition.get('meta')).get('generated_at')
    lag = FUND_FLOW_THRESHOLDS['max_order_lag_sessions']
    market_date = iso_date(market_date) if market_date else None
    if market_date and (len(sessions) < lag + 1 or sorted(sessions)[-1] != market_date):
        sessions = nyse_sessions_ending(market_date, lag + 1)
    last_reported = previous_last_reported(data_dir)
    as_of = iso_date(block['as_of'])
    if not is_fresh_edition(block['order_date'], market_date, sessions):
        status = 'stale'
        reason = (f"ETFIQ edition {block['as_of']} holds orders of {block['order_date']}, "
                  f"not one of the {lag + 1} NYSE sessions ending on the market date {market_date}")
    elif last_reported and market_date and last_reported['as_of'] == as_of and last_reported['market_date'] < market_date:
        status = 'low_relevance'
        reason = (f"edition already reported: ETFIQ edition {as_of} was in the "
                  f"{last_reported['market_date']} Market Pulse input")
    elif not block['relevance']['newsworthy']:
        status = 'low_relevance'
        reason = 'No fund flow threshold met (see dailycombined/fund_flows.py FUND_FLOW_THRESHOLDS)'
    else:
        status = 'ok'
        reason = None
    if status == 'ok' and as_of and market_date:
        last_reported = {'as_of': as_of, 'market_date': market_date}
    return {'status': status, 'reason': reason, 'block': block, 'source': source_path,
            'last_updated': last_updated, 'last_reported': last_reported}
