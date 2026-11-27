import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.scenarios import (PRICE_CAP, SCENARIOS, assumptions_table, company_impacts,  # noqa: E402
                           contributions, portfolio_impact)


@pytest.fixture(scope="module")
def imp():
    return company_impacts()


def test_shape(imp):
    assert imp.shape == (20, len(SCENARIOS))
    assert not imp.isna().any().any()


def test_expected_signs(imp):
    assert imp.at["APR", "projects_delayed"] < 0
    assert imp.at["CSE", "projects_delayed"] < 0
    assert imp.at["THL", "household_weaker"] < 0 and imp.at["HHM", "household_weaker"] < 0
    for t in ["QCK", "THL", "HBL"]:
        assert imp.at[t, "rates_fall_faster"] > 0
    assert imp.at["NCL", "energy_up_20"] < 0
    assert imp.at["BSL", "higher_for_longer"] < imp.at["CDB", "higher_for_longer"] < 0
    assert (imp["energy_up_20"] <= 0).all()


def test_household_more_exposed_than_defensives(imp):
    assert imp.at["THL", "household_weaker"] < imp.at["FFF", "household_weaker"] <= 0
    assert imp.at["ORP", "household_weaker"] == 0


def test_caps(imp):
    assert (imp.abs() <= PRICE_CAP + 1e-12).all().all()


def test_trial_driven_override(imp):
    assert (imp.loc["VGB"] == 0).all()


def test_portfolio_is_weighted_sum(imp):
    w = pd.Series({"APR": 0.3, "ORP": 0.3, "THL": 0.2, "CRM": 0.2})
    port = portfolio_impact(w)
    expected = (imp.loc[w.index].mul(w, axis=0)).sum()
    assert np.allclose(port["portfolio_impact"].values, expected[port.index].values)
    assert np.allclose(contributions(w).sum().values, expected.values)
    assert "APR" in port.at["projects_delayed", "top_contributors"]


def test_unknown_ticker():
    with pytest.raises(KeyError):
        portfolio_impact(pd.Series({"XXX": 1.0}))


def test_assumptions_table():
    t = assumptions_table()
    assert {"group", "parameter", "value", "meaning"} <= set(t.columns) and len(t) > 20
