"""
The system forecast: room nights and room revenue per property, stay date and standard segment for
the next 365 days, as of each property's last business date loaded.

Methods
-------
* ML (LightGBM, gradient-boosted trees): one global model for every property, trained on the
  booking history rebuilt at 17 lead times (0 .. 365 days before the stay). It predicts the pickup
  still to come (final nights - on the books), scaled by the property's rooms so properties share
  what they learn. Features: lead time, on the books (segment and whole property), the classic pickup
  reference (average pickup at that lead over the last 91 stay dates), recent level (last 28 days),
  last year (same weekday, 364 days before: final and on the books at the same lead), recent ADR,
  day of week, month, day of year, the Special days and Special events calendars (by category,
  standard day / event, day inside Ramadan, eve / day after a holiday), property and segment.
  Revenue: a second model predicts revenue pickup, scaled by the property's recent ADR.
  Range: two quantile models (10% and 90%) of the nights pickup.
* Pickup (additive): on the books + the average pickup at that lead over the last 91 stay dates.
* Pickup (multiplicative): on the books x (finals / on the books at that lead) over the same window.
* Last year: the actual of the same weekday 364 days before.

Choosing: a rolling-origin backtest (the forecast made 28, 63, 119 and 182 days ago, against what
happened) gives each method's WAPE (sum |error| / sum actual, on property-day room nights) per
horizon bucket; each property uses, per bucket, the method with the lowest WAPE (ML when a bucket
could not be tested). Room nights never go below 0, and the property's total stays within its
rooms (only the pickup is scaled back).

Disruptions: dates of the Special days category DIS, DISRUPTION before the short codes (closure, renovation, market disruption)
are left out of learning: no training rows, and they count as missing in last year and in the
pickup and level windows. A future CLOSURE gets no pickup (the forecast is what is on the books).
Months whose occupancy is far below the property's usual level are reported (`suspect_months`) so
the team can mark them.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from apps.planning.forecast import data as fdata
from apps.planning.forecast.calendar import calendar_frame

log = logging.getLogger(__name__)

MODEL_VERSION = 'lgbm-pickup-1'
LEADS = (0, 1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60, 90, 120, 180, 270, 365)
HORIZON = 365
BUCKETS = ((1, 7, '1-7'), (8, 30, '8-30'), (31, 90, '31-90'), (91, 365, '91-365'))
ORIGINS_BACK = (28, 63, 119, 182)
REF_DAYS, REF_MIN, LEVEL_DAYS, LEVEL_MIN, LY = 91, 28, 28, 14, 364
METHODS = ('ml', 'pickup', 'pickup_mult', 'last_year')
METHOD_LABELS = {'ml': 'Machine learning', 'pickup': 'Pickup (additive)', 'pickup_mult': 'Pickup (multiplicative)', 'last_year': 'Last year'}

PARAMS = dict(n_estimators=500, learning_rate=0.05, num_leaves=63, min_child_samples=40, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbosity=-1, n_jobs=-1)
QUANTILE_TREES = 250
BACKTEST_TREES = 250

BASE_FEATURES = ['lead', 'otb_n', 'otb_r', 'otb_adr', 'prop_otb', 'ref', 'ref_mult', 'level', 'ly', 'ly_otb', 'ly_prop',
                 'seg_adr', 'dow', 'month', 'dom', 'doy', 'woy', 'rooms_log', 'resort_id', 'seg_id']
CATEGORICAL = ['resort_id', 'seg_id', 'sd_code', 'ev_code', 'dow']


def bucket_of(lead: int) -> str:
    for lo, hi, name in BUCKETS:
        if lo <= lead <= hi:
            return name
    return BUCKETS[-1][2]


# ---------------------------------------------------------------------- history per property

@dataclass
class Prop:
    resort: str
    T: pd.Timestamp                      # last business date loaded (as of)
    first: pd.Timestamp                  # first stay date with data
    dates: pd.DatetimeIndex              # first .. T, daily
    segs: list[str]
    rooms: float
    R: pd.DataFrame                      # bookings (seg, stay_date, b, c, n, rev)
    FN: pd.DataFrame = None              # final nights, dates x segs
    FR: pd.DataFrame = None              # final revenue
    cap: pd.Series = None                # rooms available by date
    bad: pd.DatetimeIndex = None         # disrupted dates (not learned from)
    closed: pd.DatetimeIndex = None      # closure dates (no pickup)

    def masked(self, frame):
        """The frame with disrupted dates as missing."""
        return frame.where(~frame.index.isin(self.bad)) if len(self.bad) else frame


@dataclass
class History:
    props: dict[str, Prop]
    calendar: pd.DataFrame
    cal_features: list[str]
    seg_ids: dict[str, int]
    resort_ids: dict[str, int]
    info: dict = field(default_factory=dict)


def _disruptions(props) -> dict[str, tuple[set, set]]:
    """{RESORT: (disrupted dates, closure dates)} from the Special days category DIS (DISRUPTION before the short codes)."""
    from django.db.models import Q

    from apps.settings.mappings.data.calendars import canonical
    from apps.settings.mappings.models import SpecialDayDetail
    ids = {p.pk: p.resort.upper() for p in props}
    out: dict[str, tuple[set, set]] = {}
    is_dis = Q(mapping__group__code__iexact='DIS') | Q(mapping__group__code__iexact='DISRUPTION')
    for pid, f, t, code in (SpecialDayDetail.objects.filter(is_dis, property_id__in=list(ids), is_active=True, effective_from__isnull=False)
                            .values_list('property_id', 'effective_from', 'effective_to', 'mapping__code')):
        days = set(pd.date_range(f, t or f, freq='D'))
        bad, closed = out.setdefault(ids[pid], (set(), set()))
        bad |= days
        if canonical(code) == 'CLS':
            closed |= days
    return out


def suspect_months(p: Prop, share: float = 0.4) -> list[str]:
    """Complete months (not marked as disrupted) whose occupancy is below `share` of the property's median month."""
    tot = p.masked(p.FN).sum(axis=1, min_count=1).dropna()
    if tot.empty:
        return []
    months = tot.groupby(tot.index.to_period('M')).agg(['sum', 'count'])
    full = months[months['count'] >= 25]
    occ = full['sum'] / full['count']
    if len(occ) < 4:
        return []
    med = occ.median()
    return [str(m) for m, v in occ.items() if med > 0 and v < share * med]


def load_history(properties) -> History:
    """Everything the engine needs, for these properties (Property objects with a resort)."""
    props = [p for p in properties if p.resort]
    resorts = sorted({p.resort.upper() for p in props})
    t0 = time.monotonic()
    raw = fdata.load_bookings(resorts)
    R = fdata.by_market_code(raw)
    asof = fdata.data_dates(resorts)
    capdf, rooms = fdata.capacity(resorts)
    disrupted = _disruptions(props)
    out: dict[str, Prop] = {}
    for r in resorts:
        Rr = R[R['resort'] == r].drop(columns='resort')
        if Rr.empty or r not in asof:
            continue
        T = pd.Timestamp(asof[r])
        first = Rr['stay_date'].min()
        if first >= T:
            continue
        dates = pd.date_range(first, T, freq='D')
        recent = Rr[(Rr['stay_date'] > T - pd.Timedelta(days=365)) & (Rr['n'] > 0)]
        segs = sorted(recent['seg'].unique()) or sorted(Rr['seg'].unique())
        Rr = Rr[Rr['seg'].isin(segs)]
        past = Rr[Rr['stay_date'] <= T]
        FN = past.pivot_table(index='stay_date', columns='seg', values='an', aggfunc='sum').reindex(index=dates, columns=segs).fillna(0.0)
        FR = past.pivot_table(index='stay_date', columns='seg', values='arev', aggfunc='sum').reindex(index=dates, columns=segs).fillna(0.0)
        cr = capdf[capdf['resort'] == r].set_index('stay_date')['capacity']
        n_rooms = float(rooms.get(r) or (cr.max() if len(cr) else 0) or FN.sum(axis=1).max() or 1.0)
        bad, closed = disrupted.get(r, (set(), set()))
        out[r] = Prop(resort=r, T=T, first=first, dates=dates, segs=segs, rooms=n_rooms, R=Rr, FN=FN, FR=FR, cap=cr,
                      bad=pd.DatetimeIndex(sorted(bad)), closed=pd.DatetimeIndex(sorted(closed)))
    if not out:
        return History({}, pd.DataFrame(), [], {}, {})
    start = min(p.first for p in out.values()) - pd.Timedelta(days=LY + 1)
    end = max(p.T for p in out.values()) + pd.Timedelta(days=HORIZON + 1)
    cal, cal_names = calendar_frame([p for p in props if p.resort.upper() in out], start.date(), end.date())
    seg_ids = {s: i for i, s in enumerate(sorted({s for p in out.values() for s in p.segs}))}
    resort_ids = {r: i for i, r in enumerate(sorted(out))}
    info = {'bookings_rows': int(len(raw)), 'load_seconds': round(time.monotonic() - t0, 1),
            'properties': {r: {'as_of': p.T.date().isoformat(), 'first_stay': p.first.date().isoformat(), 'segments': len(p.segs),
                               'rooms': p.rooms, 'disrupted_days': int(len(p.bad)), 'suspect_months': suspect_months(p)}
                           for r, p in out.items()}}
    return History(out, cal.set_index(['resort', 'stay_date']), cal_names, seg_ids, resort_ids, info)


# ---------------------------------------------------------------------- features

def _otb_pivot(R, L, dates, segs, value='n'):
    m = R[(R['b'] >= L) & (R['c'] < L) & (R['stay_date'] <= dates[-1])]
    return (m.pivot_table(index='stay_date', columns='seg', values=value, aggfunc='sum')
            .reindex(index=dates, columns=segs).fillna(0.0))


def _long(frames: dict[str, pd.DataFrame], dates, segs) -> pd.DataFrame:
    """Stack dates x segs frames (and dates-only Series) into one row per (stay_date, seg)."""
    n_d, n_s = len(dates), len(segs)
    out = {'stay_date': np.repeat(dates.values, n_s), 'seg': np.tile(np.array(segs, dtype=object), n_d)}
    for k, f in frames.items():
        v = f.values if isinstance(f, pd.DataFrame) else np.repeat(np.asarray(f, dtype=float), n_s)
        out[k] = v.reshape(-1) if isinstance(f, pd.DataFrame) else v
    return pd.DataFrame(out)


def _finish(df: pd.DataFrame, p: Prop, hist: History) -> pd.DataFrame:
    """Scale by rooms, add the date and calendar features and the ids."""
    rooms = p.rooms
    for k in ('otb_n', 'prop_otb', 'ref', 'level', 'ly', 'ly_otb', 'ly_prop'):
        df[k] = df[k] / rooms
    padr = df['padr'].where(df['padr'] > 0)
    df['otb_r'] = df['otb_rev'] / (rooms * padr)
    df['otb_adr'] = (df['otb_rev'] / df['otb_n'].where(df['otb_n'] > 0) / rooms) / padr
    df['seg_adr'] = df['radr'] / padr
    sd = pd.DatetimeIndex(df['stay_date'])
    df['dow'], df['month'], df['dom'], df['doy'] = sd.dayofweek, sd.month, sd.day, sd.dayofyear
    df['woy'] = sd.isocalendar().week.values.astype(int)
    df['rooms_log'] = np.log1p(rooms)
    df['resort_id'] = hist.resort_ids[p.resort]
    df['seg_id'] = df['seg'].map(hist.seg_ids).astype(int)
    cal = hist.calendar.loc[p.resort].reindex(sd)
    for c in hist.cal_features:
        df[c] = cal[c].fillna(0).values
    return df


def training_frame(p: Prop, hist: History, until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Rows (stay date, segment, lead) of the property's history with known finals (stays up to `until`)."""
    end = min(until, p.T) if until is not None else p.T
    dates = p.dates[p.dates <= end]
    if len(dates) < REF_MIN + 10:
        return pd.DataFrame()
    FN, FR = p.masked(p.FN.loc[dates]), p.masked(p.FR.loc[dates])
    fsum_n, fsum_r = FN.rolling(REF_DAYS, min_periods=REF_MIN).sum(), FR.rolling(REF_DAYS, min_periods=REF_MIN).sum()
    tot_n, tot_r = FN.sum(axis=1, min_count=1), FR.sum(axis=1, min_count=1)
    padr_all = tot_r.rolling(REF_DAYS, min_periods=REF_MIN).sum() / tot_n.rolling(REF_DAYS, min_periods=REF_MIN).sum()
    radr_all = fsum_r / fsum_n.where(fsum_n > 0)
    level_all = FN.rolling(LEVEL_DAYS, min_periods=LEVEL_MIN).mean()
    parts = []
    for L in LEADS:
        O_true = _otb_pivot(p.R, L, dates, p.segs)
        OR = _otb_pivot(p.R, L, dates, p.segs, 'rev')
        O = p.masked(O_true)
        P = FN - O
        ref = P.rolling(REF_DAYS, min_periods=REF_MIN).mean().shift(L + 1)
        osum = O.rolling(REF_DAYS, min_periods=REF_MIN).sum()
        ref_mult = (fsum_n / osum.where(osum > 0)).clip(upper=5).shift(L + 1)
        ly_ok = L <= LY - 1
        frames = {
            'otb_n': O_true, 'otb_rev': OR, 'prop_otb': O_true.sum(axis=1), 'ref': ref, 'ref_mult': ref_mult,
            'level': level_all.shift(L + 1), 'radr': radr_all.shift(L + 1), 'padr': padr_all.shift(L + 1),
            'ly': FN.shift(LY) if ly_ok else FN * np.nan, 'ly_otb': O.shift(LY),
            'ly_prop': tot_n.shift(LY) if ly_ok else tot_n * np.nan,
            'y_n': FN - O_true, 'y_r': FR - OR,          # disrupted days are missing: dropped below
        }
        df = _long(frames, dates, p.segs)
        df['lead'] = L
        parts.append(df[df['padr'].notna() & (df['padr'] > 0) & df['y_n'].notna()])
    df = pd.concat(parts, ignore_index=True)
    df = _finish(df, p, hist)
    df['y_n'] = df['y_n'] / p.rooms
    df['y_r'] = df['y_r'] / (p.rooms * df['padr'])
    return df


def _interval_sum(rows: pd.DataFrame, segs: list[str], H: int) -> np.ndarray:
    """On the books summed over the rows, for every lead 1..H at once: a row counts for the leads L
    with c < L <= b. Returns an (H + 1) x segs array (index = lead)."""
    out = np.zeros((H + 2, len(segs)))
    if rows.empty:
        return out[:H + 1]
    si = rows['seg'].map({s: i for i, s in enumerate(segs)}).values
    lo = np.clip(rows['c'].values + 1, 1, H + 1)
    hi = np.clip(rows['b'].values, 0, H) + 1
    ok = hi > lo
    np.add.at(out, (lo[ok], si[ok]), rows['n'].values[ok])
    np.add.at(out, (hi[ok], si[ok]), -rows['n'].values[ok])
    return np.cumsum(out, axis=0)[:H + 1]


def asof_frame(p: Prop, hist: History, A: pd.Timestamp, H: int = HORIZON, last: pd.Timestamp | None = None) -> pd.DataFrame:
    """Rows (stay date, segment) for stays A+1 .. A+H (not after `last`), with features known as of A."""
    stays = pd.date_range(A + pd.Timedelta(days=1), A + pd.Timedelta(days=H), freq='D')
    if last is not None:
        stays = stays[stays <= last]
    if not len(stays):
        return pd.DataFrame()
    segs, R = p.segs, p.R
    L = np.asarray((stays - A).days)

    def otb(shift_days, value):
        lo, hi = stays[0] - pd.Timedelta(days=shift_days), stays[-1] - pd.Timedelta(days=shift_days)
        m = R[(R['stay_date'] >= lo) & (R['stay_date'] <= hi)]
        lead = (m['stay_date'] + pd.Timedelta(days=shift_days) - A).dt.days.values
        m = m[(m['b'].values >= lead) & (m['c'].values < lead)]
        idx = m['stay_date'] + pd.Timedelta(days=shift_days)
        return (m.assign(stay_date=idx).pivot_table(index='stay_date', columns='seg', values=value, aggfunc='sum')
                .reindex(index=stays, columns=segs).fillna(0.0))

    O, OR, LYO = otb(0, 'n'), otb(0, 'rev'), otb(LY, 'n')
    # windows before A (finals known): the reference pickup per lead, recent level and ADR
    known = p.dates[(p.dates <= A) & ~p.dates.isin(p.bad)]
    w = known[known >= A - pd.Timedelta(days=REF_DAYS)]
    lw = known[known >= A - pd.Timedelta(days=LEVEL_DAYS)]
    FNw, FRw = p.FN.loc[w], p.FR.loc[w]
    if len(w) >= REF_MIN:
        Rw = R[R['stay_date'].isin(w)]
        otb_w = _interval_sum(Rw, segs, H)                       # (H+1) x segs: on the books over the window per lead
        fin_w = FNw.sum(axis=0).values
        ref = (fin_w[None, :] - otb_w[L]) / len(w)
        with np.errstate(divide='ignore', invalid='ignore'):
            ref_mult = np.where(otb_w[L] > 0, np.minimum(fin_w[None, :] / otb_w[L], 5), np.nan)
        tot_r, tot_n = FRw.values.sum(), FNw.values.sum()
        padr = tot_r / tot_n if tot_n > 0 else np.nan
        sn, sr = FNw.sum(axis=0).values, FRw.sum(axis=0).values
        radr = np.where(sn > 0, sr / np.where(sn > 0, sn, 1), np.nan)
    else:
        ref = ref_mult = np.full((len(stays), len(segs)), np.nan)
        padr, radr = np.nan, np.full(len(segs), np.nan)
    level = p.FN.loc[lw].mean(axis=0).values if len(lw) >= LEVEL_MIN else np.full(len(segs), np.nan)
    ly_dates = stays - pd.Timedelta(days=LY)
    ly = p.FN.reindex(ly_dates).values
    ly[L > LY - 1] = np.nan
    ly[np.asarray(ly_dates > A)] = np.nan
    ly[np.asarray(ly_dates.isin(p.bad))] = np.nan
    if len(p.bad):
        LYO = LYO.where(~np.asarray(ly_dates.isin(p.bad))[:, None])
    n_s = len(segs)
    frames = {
        'otb_n': O, 'otb_rev': OR, 'prop_otb': O.sum(axis=1).values, 'ref': pd.DataFrame(ref), 'ref_mult': pd.DataFrame(ref_mult),
        'level': pd.DataFrame(np.tile(level, (len(stays), 1))), 'radr': pd.DataFrame(np.tile(radr, (len(stays), 1))),
        'padr': np.full(len(stays), padr), 'ly': pd.DataFrame(ly), 'ly_otb': LYO, 'ly_prop': np.nansum(ly, axis=1) * np.where(np.isnan(ly).all(axis=1), np.nan, 1),
    }
    df = _long(frames, stays, segs)
    df['lead'] = np.repeat(L, n_s)
    df = _finish(df, p, hist)
    # actuals, when known (backtest)
    act = p.FN.reindex(stays)
    df['actual_n'] = act.values.reshape(-1) if act.notna().any().any() else np.nan
    df['actual_r'] = p.FR.reindex(stays).values.reshape(-1)
    df['cap'] = p.cap.reindex(stays).replace(0, np.nan).fillna(p.rooms).values.repeat(n_s) if len(p.cap) else p.rooms
    return df


def features(hist: History) -> list[str]:
    return BASE_FEATURES + hist.cal_features


# ---------------------------------------------------------------------- models

def _fit(X, y, objective='regression', alpha=None, trees=None):
    import lightgbm as lgb
    params = dict(PARAMS, objective=objective)
    if alpha is not None:
        params['alpha'] = alpha
    if trees:
        params['n_estimators'] = trees
    model = lgb.LGBMRegressor(**params)
    model.fit(X, y, categorical_feature=[c for c in CATEGORICAL if c in X.columns])
    return model


def _X(df, feats):
    X = df[feats].astype(float)
    for c in CATEGORICAL:
        if c in X.columns:
            X[c] = X[c].fillna(-1).astype(int)
    return X


def predict(df: pd.DataFrame, p: Prop, models: dict, feats) -> pd.DataFrame:
    """Add every method's nights (and revenue) to an as-of frame."""
    rooms = p.rooms
    otb_n = df['otb_n'] * rooms                                  # back to room nights
    X = _X(df, feats)
    df = df.assign(otb_nights=otb_n)
    df['n_ml'] = (otb_n + models['n'].predict(X) * rooms).clip(lower=0)
    if 'lo' in models:
        lo = (otb_n + models['lo'].predict(X) * rooms).clip(lower=0)
        hi = (otb_n + models['hi'].predict(X) * rooms).clip(lower=0)
        df['n_low'], df['n_high'] = np.minimum(lo, df['n_ml']), np.maximum(hi, df['n_ml'])
    padr = df['padr']
    if 'r' in models:
        df['r_ml'] = (df['otb_rev'] + models['r'].predict(X) * rooms * padr.fillna(0)).clip(lower=0)
    df['n_pickup'] = (otb_n + df['ref'].fillna(0) * rooms).clip(lower=0)
    mult = df['ref_mult']
    df['n_pickup_mult'] = np.where(mult.notna() & (otb_n > 0), otb_n * mult.fillna(1), df['n_pickup'])
    df['n_last_year'] = (df['ly'] * rooms).where(df['ly'].notna(), df['n_ml'])
    return df


def _cap(df: pd.DataFrame, cols) -> pd.DataFrame:
    """Keep each day's total within the rooms available: only the pickup is scaled back."""
    otb = df.groupby('stay_date')['otb_nights'].transform('sum')
    limit = np.maximum(df['cap'], otb)
    for c in cols:
        tot = df.groupby('stay_date')[c].transform('sum')
        pick = tot - otb
        scale = ((limit - otb) / pick.where(pick > 0)).clip(lower=0, upper=1).fillna(1)
        df[c] = np.where(tot > limit, df['otb_nights'] + (df[c] - df['otb_nights']) * scale, df[c])
    return df


def _revenue_for(df: pd.DataFrame, col: str) -> pd.Series:
    """Revenue for a nights method without its own revenue model: on the books + pickup at the segment's recent ADR."""
    rooms_adr = (df['radr'].where(df['radr'] > 0)).fillna(df['padr']).fillna(0)
    pick = df[col] - df['otb_nights']
    up = df['otb_rev'] + pick.clip(lower=0) * rooms_adr
    down = df['otb_rev'] * (df[col] / df['otb_nights'].where(df['otb_nights'] > 0)).fillna(0)
    return pd.Series(np.where(pick >= 0, up, down), index=df.index).clip(lower=0)


# ---------------------------------------------------------------------- backtest and run

def _wape(err, act):
    a = float(np.sum(act))
    return float(np.sum(np.abs(err)) / a) if a > 0 else None


def backtest(hist: History, feats, progress=None) -> dict:
    """{resort: {bucket: {method: WAPE}}, '_all': {...}} on property-day room nights, plus revenue WAPE of ML."""
    T = max(p.T for p in hist.props.values())
    errs: dict = {}
    for k, back in enumerate(ORIGINS_BACK, 1):
        O = T - pd.Timedelta(days=back)
        train = [training_frame(p, hist, until=O) for p in hist.props.values() if O - p.first > pd.Timedelta(days=REF_DAYS)]
        train = [t for t in train if len(t)]
        if not train:
            continue
        tr = pd.concat(train, ignore_index=True)
        models = {'n': _fit(_X(tr, feats), tr['y_n'], trees=BACKTEST_TREES),
                  'r': _fit(_X(tr, feats), tr['y_r'].replace([np.inf, -np.inf], np.nan).fillna(0), trees=BACKTEST_TREES)}
        for p in hist.props.values():
            if O <= p.first + pd.Timedelta(days=REF_DAYS) or O >= p.T:
                continue
            df = asof_frame(p, hist, O, last=p.T)
            if df.empty:
                continue
            df = predict(df, p, models, feats)
            day = df.groupby('stay_date').agg(lead=('lead', 'first'), actual=('actual_n', 'sum'), actual_r=('actual_r', 'sum'),
                                              r_ml=('r_ml', 'sum'), **{m: (f'n_{m}', 'sum') for m in METHODS})
            day['bucket'] = day['lead'].map(bucket_of)
            for b, part in day.groupby('bucket'):
                e = errs.setdefault(p.resort, {}).setdefault(b, {m: [[], []] for m in METHODS + ('revenue_ml',)})
                for m in METHODS:
                    e[m][0].extend(part[m] - part['actual']); e[m][1].extend(part['actual'])
                e['revenue_ml'][0].extend(part['r_ml'] - part['actual_r']); e['revenue_ml'][1].extend(part['actual_r'])
        if progress:
            progress(k, len(ORIGINS_BACK))
    out = {}
    for r, buckets in errs.items():
        out[r] = {b: {m: _wape(*v) for m, v in ms.items()} for b, ms in buckets.items()}
    return out


def choose(metrics: dict) -> dict:
    """{bucket: method} with the lowest room-nights WAPE (ML when a bucket was not tested)."""
    chosen = {}
    for _, _, b in BUCKETS:
        scores = {m: w for m, w in (metrics.get(b) or {}).items() if m in METHODS and w is not None}
        chosen[b] = min(scores, key=scores.get) if scores else 'ml'
    return chosen


@dataclass
class Result:
    resort: str
    as_of: date
    lines: pd.DataFrame
    methods: dict
    metrics: dict
    importance: list
    info: dict


def run(properties, *, progress=None, do_backtest=True) -> tuple[dict[str, Result], dict]:
    """Train on every given property's history, backtest, and forecast each of them. ({resort: Result}, info)."""
    say = progress or (lambda *a, **k: None)
    t0 = time.monotonic()
    say('Reading the booking history')
    hist = load_history(properties)
    if not hist.props:
        return {}, {'message': 'No booking history for these properties.'}
    feats = features(hist)
    metrics = {}
    if do_backtest:
        say('Backtest: forecasting the past')
        metrics = backtest(hist, feats, progress=lambda i, n: say(f'Backtest {i} of {n}'))
    say('Training the models')
    tr = pd.concat([t for t in (training_frame(p, hist) for p in hist.props.values()) if len(t)], ignore_index=True)
    X = _X(tr, feats)
    y_r = tr['y_r'].replace([np.inf, -np.inf], np.nan).fillna(0)
    models = {'n': _fit(X, tr['y_n']), 'r': _fit(X, y_r),
              'lo': _fit(X, tr['y_n'], 'quantile', 0.1, QUANTILE_TREES), 'hi': _fit(X, tr['y_n'], 'quantile', 0.9, QUANTILE_TREES)}
    gain = models['n'].booster_.feature_importance('gain')
    total = float(gain.sum()) or 1.0
    importance = sorted(({'feature': f, 'share': round(float(g) / total, 4)} for f, g in zip(feats, gain)), key=lambda x: -x['share'])[:15]
    info = {**hist.info, 'model': MODEL_VERSION, 'training_rows': int(len(tr)), 'features': len(feats),
            'seconds': None}
    results = {}
    say('Forecasting')
    for p in hist.props.values():
        df = asof_frame(p, hist, p.T)
        if df.empty:
            continue
        df = predict(df, p, models, feats)
        df = _cap(df, ['n_ml', 'n_pickup', 'n_pickup_mult', 'n_last_year', 'n_high'])
        if len(p.closed):                     # a closure: no pickup
            shut = df['stay_date'].isin(p.closed)
            for c in ('n_ml', 'n_pickup', 'n_pickup_mult', 'n_last_year', 'n_low', 'n_high'):
                df.loc[shut, c] = df.loc[shut, 'otb_nights']
            df.loc[shut, 'r_ml'] = df.loc[shut, 'otb_rev']
        chosen = choose(metrics.get(p.resort, {}))
        df['bucket'] = df['lead'].map(bucket_of)
        df['method'] = df['bucket'].map(chosen)
        df['nights'] = 0.0
        for m in METHODS:
            sel = df['method'] == m
            df.loc[sel, 'nights'] = df.loc[sel, f'n_{m}']
        df['revenue'] = np.where(df['method'] == 'ml', df['r_ml'], 0.0)
        for m in ('pickup', 'pickup_mult', 'last_year'):
            sel = df['method'] == m
            if sel.any():
                df.loc[sel, 'revenue'] = _revenue_for(df.loc[sel], f'n_{m}')
        df['n_low'] = np.minimum(df['n_low'], df['nights'])
        df['n_high'] = np.maximum(df['n_high'], df['nights'])
        df['ly_nights'] = df['ly'] * p.rooms
        results[p.resort] = Result(p.resort, p.T.date(), df[[
            'stay_date', 'seg', 'lead', 'otb_nights', 'otb_rev', 'nights', 'revenue', 'n_low', 'n_high', 'n_ml', 'n_pickup',
            'ly_nights', 'method']].copy(), chosen, metrics.get(p.resort, {}), importance,
            {**info, 'property': hist.info['properties'].get(p.resort, {})})
    info['seconds'] = round(time.monotonic() - t0, 1)
    for r in results.values():
        r.info['seconds'] = info['seconds']
    return results, info
