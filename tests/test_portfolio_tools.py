import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import portfolio_tools as pt  # noqa: E402

SHORTLIST = ["BFC", "LNP", "ORP", "MGS", "FFF", "CRM", "CDB", "NCL", "APR", "CSE"]


@pytest.fixture(scope="module")
def real():
    prices = pt.load_prices(ROOT / "output" / "prices_clean.csv")
    r = pt.daily_returns(prices.loc["2023-01-01":"2025-12-31", SHORTLIST])
    return prices, r, pt.cov_matrix(r)


def test_simulator_score_pack_example():
    assert pt.simulator_score_from_stats(0.40, 0.16, -0.12) == pytest.approx(26.0)
    assert pt.simulator_score_from_stats(0.40, 0.16, 0.12) == pytest.approx(26.0)


def test_simulator_score_on_path_matches_components():
    idx = pd.bdate_range("2023-01-02", periods=300)
    rng = np.random.default_rng(1)
    s = pd.Series(100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 300)), index=idx)
    mdd, _, _ = pt.max_drawdown(s)
    expected = 100 * ((s.iloc[-1] / s.iloc[0] - 1) - 0.5 * pt.annualised_vol(s.pct_change().dropna()) - 0.5 * abs(mdd))
    assert pt.simulator_score(s) == pytest.approx(expected)


def test_max_drawdown_120_to_90():
    s = pd.Series([100, 120, 90, 130], index=pd.bdate_range("2024-01-01", periods=4))
    depth, peak, trough = pt.max_drawdown(s)
    assert depth == pytest.approx(-0.25)
    assert peak == s.index[1] and trough == s.index[2]


def test_constraints_respected(real):
    _, r, cov = real
    mu = pd.Series(np.linspace(0.04, 0.10, len(SHORTLIST)), index=SHORTLIST)
    tech = ["BFC", "MGS", "NCL"]
    household = pd.Series({"LNP": 0.40, "FFF": 0.10, "CRM": 0.10})
    w = pt.optimize(mu, cov, "max_sharpe", bounds=(0.02, 0.15),
                    group_caps={"Technology": (tech, 0.30)}, linear_caps=[(household, 0.03)])
    assert w.sum() == pytest.approx(1.0)
    assert (w >= 0.02 - 1e-6).all() and (w <= 0.15 + 1e-6).all()
    assert w[tech].sum() <= 0.30 + 1e-6
    assert (household.reindex(w.index).fillna(0) * w).sum() <= 0.03 + 1e-6


def test_min_variance_beats_equal_weight(real):
    _, _, cov = real
    w_mv = pt.optimize(None, cov, "min_variance", bounds=(0.0, 1.0))
    ew = pt.equal_weights(SHORTLIST)
    vol = lambda w: np.sqrt(w.values @ cov.values @ w.values)
    assert vol(w_mv) <= vol(ew) + 1e-9


def test_max_sharpe_equal_mu_at_least_equal_weight(real):
    _, _, cov = real
    mu = pd.Series(0.07, index=SHORTLIST)
    w = pt.optimize(mu, cov, "max_sharpe", bounds=(0.0, 1.0))
    ew = pt.equal_weights(SHORTLIST)
    sr = lambda w: (mu @ w - 0.03) / np.sqrt(w.values @ cov.values @ w.values)
    assert sr(w) >= sr(ew) - 1e-9
    # with equal expected returns, max-Sharpe is the min-variance portfolio
    w_mv = pt.optimize(None, cov, "min_variance", bounds=(0.0, 1.0))
    assert np.abs(w - w_mv).max() < 0.02


def test_frontier_monotonic(real):
    _, _, cov = real
    mu = pd.Series(np.linspace(0.04, 0.10, len(SHORTLIST)), index=SHORTLIST)
    fr = pt.efficient_frontier(mu, cov, n_points=8, bounds=(0.02, 0.20))
    assert len(fr) >= 6
    assert fr["return"].is_monotonic_increasing
    assert fr["vol"].diff().dropna().ge(-1e-6).all()


def test_infeasible_bounds_raise(real):
    _, _, cov = real
    with pytest.raises(ValueError):
        pt.optimize(None, cov, "min_variance", bounds=(0.0, 0.05))   # 10 × 5% < 100%
    with pytest.raises(ValueError):
        pt.optimize(None, cov, "min_variance", bounds=(0.15, 0.5))   # 10 × 15% > 100%


def test_buy_and_hold_drift():
    idx = pd.bdate_range("2024-01-01", periods=3)
    px = pd.DataFrame({"A": [10, 20, 20], "B": [10, 10, 5]}, index=idx, dtype=float)
    v = pt.portfolio_value(px, {"A": 0.5, "B": 0.5})
    # 5,000 shares each: day2 = 100k + 50k = 150k ... day3 = 100k + 25k
    assert list(v.round(6)) == [100_000, 150_000, 125_000]
    vd = pt.portfolio_value(px, {"A": 0.5, "B": 0.5}, rebalance="D")
    assert vd.iloc[1] == pytest.approx(150_000)
    assert vd.iloc[2] == pytest.approx(150_000 * (1 + 0.5 * 0 + 0.5 * -0.5))


def test_monthly_rebalance_runs(real):
    prices, _, _ = real
    v = pt.portfolio_value(prices, pt.equal_weights(SHORTLIST), "2023-01-01", "2023-12-31", rebalance="M")
    assert v.iloc[0] == pytest.approx(100_000) and v.notna().all()


def test_shrinkage_positive_definite(real):
    _, r, _ = real
    for d in [0.0, 0.3, 0.5, 1.0]:
        C = pt.cov_matrix(r, "constant_corr_shrink", shrink=d)
        assert np.linalg.eigvalsh(C.values).min() > 0
        assert np.allclose(C.values, C.values.T)


def test_scores_to_expected_returns():
    s = pd.Series({"A": 90, "B": 50, "C": 10})
    mu = pt.scores_to_expected_returns(s, center=0.07, spread=0.03, prior_weight=0.5)
    assert mu["A"] == pytest.approx(0.085) and mu["B"] == pytest.approx(0.07) and mu["C"] == pytest.approx(0.055)


def test_risk_contributions_sum_to_one(real):
    _, _, cov = real
    rc = pt.risk_contributions(pt.equal_weights(SHORTLIST), cov)
    assert rc.sum() == pytest.approx(1.0)


def test_summarize_keys(real):
    prices, _, _ = real
    v = pt.portfolio_value(prices, pt.equal_weights(SHORTLIST), "2023-01-01", "2025-12-31")
    out = pt.summarize(v, prices["BENCHMARK"])
    for k in ["total_return", "cagr", "vol", "max_drawdown", "simulator_score", "sharpe", "benchmark"]:
        assert k in out
