"""
portfolio_tools – reusable portfolio maths for the investment research project.

Conventions
-----------
* Prices are daily closes (pounds), indexed by date, one column per ticker.
* Returns are simple daily percentage returns.
* "Annualised" uses 252 trading days a year (volatility) and calendar time (CAGR).
* All percentages are fractions (0.15 == 15%), matching the candidate pack.

Simulator score (candidate pack, p.5):
    score = return points − ½ × yearly volatility points − ½ × largest-fall points
    e.g. 40% return, 16% volatility, 12% largest fall → 40 − 8 − 6 = 26.

Modern Portfolio Theory helpers use scipy's SLSQP solver for long-only,
fully-invested portfolios with per-holding bounds, group (sector) caps and
linear exposure (theme) caps.
"""
from __future__ import annotations

from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import minimize

TRADING_DAYS = 252
START_VALUE = 100_000.0

__all__ = [
    "load_prices", "daily_returns", "annualised_return", "annualised_vol", "max_drawdown",
    "simulator_score", "simulator_score_from_stats", "sharpe", "portfolio_value", "cov_matrix",
    "equal_weights", "inverse_vol_weights", "optimize", "efficient_frontier",
    "scores_to_expected_returns", "risk_contributions", "summarize",
]


# --------------------------------------------------------------------------- data
def load_prices(path: str = "output/prices_clean.csv") -> pd.DataFrame:
    """Load the cleaned daily price table (Date index, one column per ticker + BENCHMARK)."""
    return pd.read_csv(path, parse_dates=["Date"], index_col="Date").sort_index()


def daily_returns(prices: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Simple daily returns, first (empty) row dropped."""
    return prices.pct_change().iloc[1:]


# --------------------------------------------------------------------------- performance
def annualised_return(prices_or_series: pd.Series | pd.DataFrame) -> float | pd.Series:
    """Compound annual growth rate (CAGR) of a price/value path, using calendar time."""
    s = prices_or_series.dropna(how="all")
    years = (s.index[-1] - s.index[0]).days / 365.25
    total = s.iloc[-1] / s.iloc[0]
    return total ** (1 / years) - 1


def annualised_vol(returns: pd.Series | pd.DataFrame) -> float | pd.Series:
    """Standard deviation of daily returns scaled by √252."""
    return returns.std() * np.sqrt(TRADING_DAYS)


def max_drawdown(series: pd.Series) -> tuple[float, pd.Timestamp, pd.Timestamp]:
    """Largest fall from a previous high.

    Returns (depth, peak_date, trough_date); depth is negative, e.g. −0.25 for 120 → 90.
    """
    s = series.dropna()
    dd = s / s.cummax() - 1
    trough = dd.idxmin()
    peak = s.loc[:trough].idxmax()
    return float(dd.min()), peak, trough


def simulator_score_from_stats(total_return: float, vol: float, max_dd: float) -> float:
    """Pack formula in points: 100 × (total return − ½ vol − ½ |max drawdown|)."""
    return 100 * (total_return - 0.5 * vol - 0.5 * abs(max_dd))


def simulator_score(value_series: pd.Series) -> float:
    """Simulator score of a value path over its whole length (total return, not annualised)."""
    s = value_series.dropna()
    total = s.iloc[-1] / s.iloc[0] - 1
    vol = annualised_vol(daily_returns(s))
    mdd, _, _ = max_drawdown(s)
    return simulator_score_from_stats(total, vol, mdd)


def sharpe(returns: pd.Series | pd.DataFrame, rf: float = 0.03) -> float | pd.Series:
    """Annualised Sharpe ratio: (mean daily return × 252 − rf) ÷ annualised volatility.

    rf = 3% matches the cash assumption in the pack's glossary.
    """
    return (returns.mean() * TRADING_DAYS - rf) / annualised_vol(returns)


def portfolio_value(prices: pd.DataFrame, weights: Mapping[str, float] | pd.Series,
                    start=None, end=None, rebalance: str | None = None,
                    start_value: float = START_VALUE) -> pd.Series:
    """Value path of a portfolio.

    rebalance=None : buy-and-hold – buy at the first close, then weights drift with prices.
    rebalance='D'  : reset to target weights every day.
    rebalance='M'  : reset to target weights at each month end.
    """
    w = pd.Series(weights, dtype=float)
    w = w[w != 0]
    if not np.isclose(w.sum(), 1.0, atol=1e-6):
        raise ValueError(f"weights must sum to 1 (got {w.sum():.6f})")
    px = prices.loc[start:end, list(w.index)].dropna()
    if rebalance is None:
        shares = start_value * w / px.iloc[0]
        return (px * shares).sum(axis=1).rename("portfolio")
    if rebalance == "D":
        r = px.pct_change().fillna(0.0)
        return (start_value * (1 + r @ w).cumprod()).rename("portfolio")
    if rebalance == "M":
        values, value = [], start_value
        for _, seg in px.groupby(px.index.to_period("M")):
            shares = value * w / seg.iloc[0] if not values else value * w / prev_close
            seg_val = (seg * shares).sum(axis=1)
            values.append(seg_val)
            value, prev_close = seg_val.iloc[-1], seg.iloc[-1]
        out = pd.concat(values)
        return out.rename("portfolio")
    raise ValueError("rebalance must be None, 'D' or 'M'")


# --------------------------------------------------------------------------- risk model
def cov_matrix(returns: pd.DataFrame, method: str = "sample", shrink: float = 0.5) -> pd.DataFrame:
    """Annualised covariance matrix of daily returns.

    method='sample'               : plain sample covariance.
    method='constant_corr_shrink' : shrink toward a constant-correlation target
        F_ij = r̄ σ_i σ_j (F_ii = σ_i²), Σ = shrink·F + (1 − shrink)·S.
        This is the Ledoit–Wolf style target with a fixed (not estimated) intensity,
        which stabilises noisy pairwise correlations.
    """
    S = returns.cov() * TRADING_DAYS
    if method == "sample":
        return S
    if method != "constant_corr_shrink":
        raise ValueError("method must be 'sample' or 'constant_corr_shrink'")
    if not 0 <= shrink <= 1:
        raise ValueError("shrink must be in [0, 1]")
    sd = np.sqrt(np.diag(S.values))
    corr = S.values / np.outer(sd, sd)
    n = len(sd)
    rbar = (corr.sum() - n) / (n * (n - 1))
    F = rbar * np.outer(sd, sd)
    np.fill_diagonal(F, sd ** 2)
    return pd.DataFrame(shrink * F + (1 - shrink) * S.values, index=S.index, columns=S.columns)


def equal_weights(tickers: Iterable[str]) -> pd.Series:
    tickers = list(tickers)
    return pd.Series(1 / len(tickers), index=tickers)


def inverse_vol_weights(returns: pd.DataFrame) -> pd.Series:
    """Weights proportional to 1 / volatility (ignores correlations)."""
    inv = 1 / returns.std()
    return inv / inv.sum()


def risk_contributions(weights: pd.Series, cov: pd.DataFrame) -> pd.Series:
    """Share of portfolio variance contributed by each holding (sums to 1)."""
    w = pd.Series(weights, dtype=float).reindex(cov.index).fillna(0.0)
    sw = cov.values @ w.values
    var = float(w.values @ sw)
    return pd.Series(w.values * sw / var, index=cov.index)


# --------------------------------------------------------------------------- optimisation
def _build_constraints(tickers: Sequence[str], group_caps, linear_caps, extra=()):
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0}]
    checks = []
    idx = {t: i for i, t in enumerate(tickers)}
    for name, (members, cap) in (group_caps or {}).items():
        mask = np.array([t in set(members) for t in tickers], dtype=float)
        cons.append({"type": "ineq", "fun": lambda w, m=mask, c=cap: c - m @ w})
        checks.append((f"group {name}", mask, cap))
    for k, (exposure, cap) in enumerate(linear_caps or []):
        e = pd.Series(exposure, dtype=float).reindex(tickers).fillna(0.0).values
        cons.append({"type": "ineq", "fun": lambda w, e=e, c=cap: c - e @ w})
        checks.append((f"linear cap {k}", e, cap))
    cons.extend(extra)
    return cons, checks, idx


def _feasible(w, bounds, checks, extra_eq=(), tol=1e-6) -> bool:
    lo, hi = bounds
    if abs(w.sum() - 1) > tol or (w < lo - tol).any() or (w > hi + tol).any():
        return False
    if any(vec @ w > cap + tol for _, vec, cap in checks):
        return False
    return all(abs(f(w)) <= 1e-5 for f in extra_eq)


def optimize(mu: pd.Series, cov: pd.DataFrame, objective: str = "max_sharpe", rf: float = 0.03,
             target: float | None = None, bounds: tuple[float, float] = (0.02, 0.15),
             group_caps: Mapping[str, tuple[Sequence[str], float]] | None = None,
             linear_caps: Sequence[tuple[pd.Series, float]] | None = None,
             n_starts: int = 12, seed: int = 0) -> pd.Series:
    """Long-only, fully-invested mean–variance optimisation (scipy SLSQP).

    objective : 'max_sharpe' | 'min_variance' | 'target_return' (min variance with w·mu = target)
              | 'max_return' (used internally for the frontier's upper end)
    bounds    : (min, max) weight per holding, e.g. (0.02, 0.15).
    group_caps: {"Technology": (["NCL", "BFC", ...], 0.30), ...} – Σ weights in group ≤ cap.
    linear_caps: [(exposure Series in 0–1 units, cap), ...] – Σ w_i·exposure_i ≤ cap,
                 e.g. household-spending share of sales ≤ 0.35 of the portfolio.
    Several starting points are tried; the best feasible solution is returned.
    Raises ValueError if no feasible portfolio exists.
    """
    tickers = list(cov.index)
    mu = pd.Series(mu, dtype=float).reindex(tickers)
    if mu.isna().any() and objective != "min_variance":
        raise ValueError(f"mu missing for: {list(mu.index[mu.isna()])}")
    n = len(tickers)
    lo, hi = bounds
    if lo * n > 1 + 1e-12 or hi * n < 1 - 1e-12:
        raise ValueError(f"infeasible bounds {bounds} for {n} holdings (need lo·n ≤ 1 ≤ hi·n)")
    S, m = cov.values, mu.fillna(0.0).values

    extra, extra_eq = [], []
    if objective == "target_return":
        if target is None:
            raise ValueError("target required for objective='target_return'")
        f = lambda w: m @ w - target
        extra.append({"type": "eq", "fun": f}); extra_eq.append(f)
    cons, checks, _ = _build_constraints(tickers, group_caps, linear_caps, extra)

    if objective == "max_sharpe":
        fun = lambda w: -(m @ w - rf) / np.sqrt(w @ S @ w)
    elif objective in ("min_variance", "target_return"):
        fun = lambda w: w @ S @ w
    elif objective == "max_return":
        fun = lambda w: -(m @ w)
    else:
        raise ValueError("objective must be 'max_sharpe', 'min_variance', 'target_return' or 'max_return'")

    rng = np.random.default_rng(seed)
    starts = [np.full(n, 1 / n)]
    iv = 1 / np.sqrt(np.diag(S)); starts.append(iv / iv.sum())
    starts += [rng.dirichlet(np.ones(n)) for _ in range(max(0, n_starts - 2))]

    best, best_val = None, np.inf
    for x0 in starts:
        x0 = np.clip(x0, lo, hi); x0 = x0 / x0.sum()
        res = minimize(fun, x0, method="SLSQP", bounds=[(lo, hi)] * n, constraints=cons,
                       options={"maxiter": 500, "ftol": 1e-12})
        w = np.clip(res.x, lo, hi)
        if _feasible(w, bounds, checks, extra_eq) and res.fun < best_val - 1e-12:
            best, best_val = w, res.fun
    if best is None:
        raise ValueError("no feasible portfolio found – check bounds / caps / target")
    return pd.Series(best / best.sum(), index=tickers, name=objective)


def efficient_frontier(mu: pd.Series, cov: pd.DataFrame, n_points: int = 30, **constraints) -> pd.DataFrame:
    """Efficient frontier under the same constraints as `optimize`.

    Returns a DataFrame with columns 'return', 'vol' and one column per ticker (weights),
    from the minimum-variance portfolio up to the maximum attainable return.
    """
    mu = pd.Series(mu, dtype=float).reindex(cov.index)
    w_min = optimize(mu, cov, "min_variance", **constraints)
    w_max = optimize(mu, cov, "max_return", **constraints)
    r_lo, r_hi = float(mu @ w_min), float(mu @ w_max)
    rows = []
    for tgt in np.linspace(r_lo, r_hi, n_points):
        try:
            w = w_min if np.isclose(tgt, r_lo) else optimize(mu, cov, "target_return", target=tgt, **constraints)
        except ValueError:
            continue
        rows.append({"return": float(mu @ w), "vol": float(np.sqrt(w @ cov.values @ w)), **w.to_dict()})
    return pd.DataFrame(rows)


def scores_to_expected_returns(scores: pd.Series, center: float = 0.07, spread: float = 0.03,
                               prior_weight: float = 0.5) -> pd.Series:
    """Turn composite scores into modest expected returns (simplified Black–Litterman idea).

    1. Rank the scores and map ranks linearly onto [center − spread, center + spread]
       (best score → center + spread, worst → center − spread). Ranks, not raw scores,
       so one extreme score can't dominate.
    2. Blend with a neutral prior (everyone earns `center`):
           mu = prior_weight × center + (1 − prior_weight) × view
       The prior plays the role of the market equilibrium in Black–Litterman; the score
       is our "view". This avoids the error-maximising behaviour of historical means.
    """
    s = pd.Series(scores, dtype=float)
    if len(s) == 1:
        return pd.Series(center, index=s.index)
    pos = (s.rank(method="average") - 1) / (len(s) - 1)          # 0 … 1
    view = center + spread * (2 * pos - 1)
    return prior_weight * center + (1 - prior_weight) * view


def summarize(value_series: pd.Series, benchmark_series: pd.Series | None = None, rf: float = 0.03) -> dict:
    """Headline statistics of a value path (and optionally the benchmark over the same dates)."""
    s = value_series.dropna()
    r = daily_returns(s)
    mdd, peak, trough = max_drawdown(s)
    out = {
        "total_return": float(s.iloc[-1] / s.iloc[0] - 1),
        "cagr": float(annualised_return(s)),
        "vol": float(annualised_vol(r)),
        "max_drawdown": mdd, "dd_peak": peak, "dd_trough": trough,
        "simulator_score": float(simulator_score(s)),
        "sharpe": float(sharpe(r, rf)),
        "final_value": float(s.iloc[-1] / s.iloc[0] * START_VALUE),
    }
    if benchmark_series is not None:
        b = benchmark_series.loc[s.index[0]:s.index[-1]].dropna()
        out["benchmark"] = summarize(b, rf=rf)
        out["excess_total_return"] = out["total_return"] - out["benchmark"]["total_return"]
    return out
