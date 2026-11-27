"""
Scenario stress test for the portfolio task (fictional data as at 31 Dec 2025).

ILLUSTRATIVE ONLY: rough first-year share-price impacts under the candidate pack's
alternative scenarios. These are not forecasts. Every number comes from a named,
documented parameter below, so the assumptions can be challenged and changed.

Common pipeline (all scenarios)
-------------------------------
1. Revenue shock (£m) = sales × Σ(theme exposure % × theme revenue shock)
2. Profit shock (£m)  = revenue shock × CONTRIBUTION_MARGIN   (operating leverage:
   lost sales take their variable profit with them, but fixed costs stay)
   + direct cost shocks (energy, extra interest, credit losses), in £m
3. Profit shock (%)   = profit shock £m ÷ profit base, where
   profit base = max(|2025 profit|, sales × MARGIN_FLOOR)
   (the floor stops near-zero profits, e.g. QCK at 0.8% margin, exploding the %)
4. Financial-leverage amplifier: × (1 + LEVERAGE_AMPLIFIER × clip(net debt ÷ profit, 0, 10))
   (only for scenarios where it is switched on)
5. Price shock = profit shock % × (1 − DAMPENING), capped at ±PRICE_CAP
   (markets value many years of profit, so a one-year hit moves the price by less)

Vantage Bio (VGB) is trial-driven: its value depends on one clinical result, not
the economy, so its macro impact is set to 0 and flagged.

Usage
-----
    from src.scenarios import company_impacts, portfolio_impact, assumptions_table
    company_impacts()                      # company × scenario, % price impact
    portfolio_impact(pd.Series({"APR": .5, "ORP": .5}))
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# ----------------------------------------------------------------------------- global parameters
CONTRIBUTION_MARGIN = 0.40   # share of lost/gained revenue that drops to profit (operating leverage)
MARGIN_FLOOR = 0.05          # profit base = max(|profit|, 5% of sales)
DAMPENING = 0.50             # price moves by half the one-year profit shock
PRICE_CAP = 0.40             # cap on any illustrative price impact (±40%)
LEVERAGE_AMPLIFIER = 0.05    # +5% extra shock per 1× net debt/profit, up to 10×
NEUTRAL_GROWTH = 0.03        # base-case theme growth measured against ~3% nominal "normal" growth
BASE_CASE_PRICED_IN = 0.50   # the briefing is public: assume half of the base-case effect is already in prices

LENDERS = ["CDB", "BSL"]
INSURERS = ["CRM"]
TRIAL_DRIVEN = {"VGB": "Trial-driven: value depends on one clinical result, not macro conditions (impact set to 0)."}

# ----------------------------------------------------------------------------- energy intensity
# Energy cost as a share of sales, by intensity band. Bands are assigned from factsheet wording.
ENERGY_SHARE = {"high": 0.08, "medium": 0.04, "low": 0.015, "minimal": 0.005}
ENERGY_INTENSITY = {
    "NCL": ("high", "Data-centre company: 'electricity bills remain a large cost'"),
    "HBL": ("high", "Logistics: 'fuel, wages and empty journeys are costly'"),
    "VTF": ("high", "Battery components: 'building a much larger plant'; factory-heavy manufacturing"),
    "FFF": ("medium", "Food maker: 'crop, packaging and transport costs can squeeze margins'"),
    "ORP": ("medium", "Generic medicines: factories running efficiently; 'small changes in manufacturing costs still matter'"),
    "HHM": ("medium", "Furniture retail: delivery teams, 'expensive warehouse space'"),
    "QCK": ("medium", "Grocery delivery: 'drivers, warehouses and delivery slots all cost money'"),
    "FAI": ("medium", "AI software: 'running powerful computers is expensive'"),
}
DEFAULT_ENERGY = ("low", "No specific energy dependence named in the factsheet")
FINANCIAL_ENERGY = ("minimal", "Financial services: minimal direct energy use")
# Share of an energy cost rise passed on to customers through prices
ENERGY_PASS_THROUGH = {"FFF": 0.50, "ORP": 0.50}   # essentials: steady demand allows partial pass-through
DEFAULT_PASS_THROUGH = 0.25

# ----------------------------------------------------------------------------- scenarios
SCENARIOS: dict[str, dict] = {
    "base_case": {
        "label": "Base case (briefing)",
        "description": "Briefing's next-year growth by theme vs ~3% normal: tech +5%, care +4%, transport +6%, household −1.5% (mid of 0 to −3%).",
        "theme_revenue_shock": {"essential_tech_pct": 0.05 - NEUTRAL_GROWTH, "routine_care_pct": 0.04 - NEUTRAL_GROWTH,
                                "infrastructure_pct": 0.06 - NEUTRAL_GROWTH, "optional_household_pct": -0.015 - NEUTRAL_GROWTH},
    },
    "rates_fall_faster": {
        "label": "Rates fall faster",
        "description": "Policy rate falls to 3.5% (−1.5pp vs base): cheaper refinancing; household spending +2%; lenders' margins compress "
                       "but rate-sensitive borrowers' arrears improve; insurer earns less on investments but its rate-sensitive "
                       "invested assets (10%) see fewer credit losses.",
        "rate_change_pp": -0.015,
        "theme_revenue_shock": {"optional_household_pct": 0.02},
        "lender_margin_change": -0.02,        # change in lender profit as % of income from narrower lending margins
        "credit_relief_per_sensitive": 0.04,  # % of income saved on credit losses × rate-sensitive share of book
        "insurer_yield_change": -0.005,       # insurer investment income change as % of income
    },
    "projects_delayed": {
        "label": "Transport projects delayed",
        "description": "Funded transport upgrades slip: infrastructure revenue −15% for a year.",
        "theme_revenue_shock": {"infrastructure_pct": -0.15},
    },
    "energy_up_20": {
        "label": "Energy +20%",
        "description": "Supply disruption lifts energy costs 20%; partial pass-through (50% for essentials FFF/ORP, 25% otherwise).",
        "energy_cost_rise": 0.20,
    },
    "household_weaker": {
        "label": "Household spending weaker",
        "description": "Big household purchases −8% (vs flat to −3% base); indebted companies hit harder (financial leverage).",
        "theme_revenue_shock": {"optional_household_pct": -0.08},
        "use_leverage_amplifier": True,
    },
    "higher_for_longer": {
        "label": "Higher for longer / credit stress",
        "description": "Rates stay ~2pp above old borrowing costs: refinanced debt costs +2pp; household spending −2%; lenders' "
                       "rate-sensitive borrowers default more (losses 8% of income × sensitive share), partly offset by wider margins (+1%).",
        "rate_change_pp": 0.02,
        "theme_revenue_shock": {"optional_household_pct": -0.02},
        "lender_margin_change": 0.01,
        "credit_relief_per_sensitive": -0.08,  # negative relief = extra credit losses
        "insurer_yield_change": 0.0,
        "use_leverage_amplifier": True,
    },
}


# ----------------------------------------------------------------------------- data
def load_company_data(root: Path | str = ROOT) -> pd.DataFrame:
    """2025 company fundamentals + factsheet exposures, one row per ticker."""
    root = Path(root)
    annual = pd.read_csv(root / "output" / "annual_clean.csv")
    a25 = annual[annual["year"] == 2025].set_index("ticker")
    expo = pd.read_csv(root / "reference" / "exposures.csv").set_index("ticker")
    df = pd.DataFrame({
        "sector": a25["sector"],
        "sales": a25["sales_gbp_m"],
        "profit": a25["profit_gbp_m"],
        "debt": a25["debt_gbp_m"].fillna(0.0),
        "net_debt": (a25["debt_gbp_m"] - a25["cash_gbp_m"]).fillna(0.0),
    })
    df = df.join(expo.drop(columns=["source_note"]))
    theme_cols = ["essential_tech_pct", "routine_care_pct", "infrastructure_pct", "optional_household_pct",
                  "borrowing_refi_by_2027_pct", "rate_sensitive_book_pct"]
    df[theme_cols] = df[theme_cols].fillna(0.0) / 100.0
    df["profit_base"] = np.maximum(df["profit"].abs(), df["sales"] * MARGIN_FLOOR)
    # loss-makers: treated as highly leveraged (10x) only if they actually have net debt; net cash -> 0
    df["net_debt_to_profit"] = np.where(df["profit"] > 0, df["net_debt"] / df["profit"],
                                        np.where(df["net_debt"] > 0, 10.0, 0.0))
    df["is_lender"] = df.index.isin(LENDERS)
    df["is_insurer"] = df.index.isin(INSURERS)
    energy = {t: (FINANCIAL_ENERGY if df.at[t, "sector"] == "Financials" and t != "LNP" else ENERGY_INTENSITY.get(t, DEFAULT_ENERGY))
              for t in df.index}
    df["energy_band"] = [energy[t][0] for t in df.index]
    df["energy_note"] = [energy[t][1] for t in df.index]
    df["energy_share"] = df["energy_band"].map(ENERGY_SHARE)
    df["energy_pass_through"] = [ENERGY_PASS_THROUGH.get(t, DEFAULT_PASS_THROUGH) for t in df.index]
    return df


# ----------------------------------------------------------------------------- engine
def _profit_shock_gbp(df: pd.DataFrame, p: dict) -> pd.Series:
    shock = pd.Series(0.0, index=df.index)
    # 1) theme revenue shocks -> profit via contribution margin
    for col, rev_pct in p.get("theme_revenue_shock", {}).items():
        shock += df["sales"] * df[col] * rev_pct * CONTRIBUTION_MARGIN
    # 2) interest cost on borrowing that reprices by 2027 (non-lenders; lenders have no 'debt' field)
    if "rate_change_pp" in p:
        shock -= df["debt"] * df["borrowing_refi_by_2027_pct"] * p["rate_change_pp"]
    # 3) lenders: margin change + credit losses/relief on the rate-sensitive book (as % of income)
    if "lender_margin_change" in p:
        lend = df["is_lender"]
        shock[lend] += df.loc[lend, "sales"] * (p["lender_margin_change"]
                                                + df.loc[lend, "rate_sensitive_book_pct"] * p["credit_relief_per_sensitive"])
    # 4) insurer: investment income and (in stress) credit losses on rate-sensitive assets
    if "insurer_yield_change" in p:
        ins = df["is_insurer"]
        shock[ins] += df.loc[ins, "sales"] * (p["insurer_yield_change"]
                                              + df.loc[ins, "rate_sensitive_book_pct"] * p.get("credit_relief_per_sensitive", 0.0))
    # 5) energy cost rise, net of pass-through
    if "energy_cost_rise" in p:
        shock -= df["sales"] * df["energy_share"] * p["energy_cost_rise"] * (1 - df["energy_pass_through"])
    return shock


def company_impacts(root: Path | str = ROOT, detail: bool = False) -> pd.DataFrame:
    """Illustrative first-year share-price impact (fraction, e.g. -0.12 = -12%) for each company × scenario.

    detail=True also returns the profit shock in £m and % (multi-level columns).
    """
    df = load_company_data(root)
    price, prof_gbp, prof_pct = {}, {}, {}
    for name, p in SCENARIOS.items():
        gbp = _profit_shock_gbp(df, p)
        pct = gbp / df["profit_base"]
        if p.get("use_leverage_amplifier"):
            pct = pct * (1 + LEVERAGE_AMPLIFIER * df["net_debt_to_profit"].clip(0, 10))
        if name == "base_case":
            pct = pct * (1 - BASE_CASE_PRICED_IN)
        px = (pct * (1 - DAMPENING)).clip(-PRICE_CAP, PRICE_CAP)
        for t in TRIAL_DRIVEN:
            if t in px.index:
                px[t] = 0.0
        price[name], prof_gbp[name], prof_pct[name] = px, gbp, pct
    out = pd.DataFrame(price)
    if detail:
        return pd.concat({"price_impact": out, "profit_shock_gbp_m": pd.DataFrame(prof_gbp),
                          "profit_shock_pct": pd.DataFrame(prof_pct)}, axis=1)
    return out


def contributions(weights: pd.Series, root: Path | str = ROOT) -> pd.DataFrame:
    """Weight × company impact, holding × scenario (sums to the portfolio impact)."""
    w = pd.Series(weights, dtype=float)
    unknown = set(w.index) - set(company_impacts(root).index)
    if unknown:
        raise KeyError(f"Unknown tickers: {sorted(unknown)}")
    imp = company_impacts(root).loc[w.index]
    return imp.mul(w, axis=0)


def portfolio_impact(weights: pd.Series, root: Path | str = ROOT, top_n: int = 3) -> pd.DataFrame:
    """Portfolio impact per scenario (weighted sum) and the holdings contributing most (by absolute size)."""
    contrib = contributions(weights, root)
    rows = []
    for sc in contrib.columns:
        c = contrib[sc]
        top = c.reindex(c.abs().sort_values(ascending=False).index).head(top_n)
        rows.append({"scenario": sc, "label": SCENARIOS[sc]["label"], "portfolio_impact": c.sum(),
                     "top_contributors": ", ".join(f"{t} {v:+.1%}" for t, v in top.items() if v != 0) or "none"})
    return pd.DataFrame(rows).set_index("scenario")


def assumptions_table() -> pd.DataFrame:
    """All assumptions in one table for display in a notebook."""
    rows = [
        ("Global", "CONTRIBUTION_MARGIN", CONTRIBUTION_MARGIN, "Share of a revenue change that reaches profit (operating leverage)"),
        ("Global", "MARGIN_FLOOR", MARGIN_FLOOR, "Profit base = max(|profit|, 5% of sales); stops tiny profits exploding the %"),
        ("Global", "DAMPENING", DAMPENING, "Price moves by (1 − 0.5) × one-year profit shock"),
        ("Global", "PRICE_CAP", PRICE_CAP, "Illustrative impact capped at ±40%"),
        ("Global", "LEVERAGE_AMPLIFIER", LEVERAGE_AMPLIFIER, "Extra shock per 1× net debt/profit (max 10×) in household-weaker and higher-for-longer"),
        ("Global", "NEUTRAL_GROWTH", NEUTRAL_GROWTH, "Base-case theme growth measured relative to ~3% normal growth"),
        ("Global", "BASE_CASE_PRICED_IN", BASE_CASE_PRICED_IN, "Share of the (public) base case assumed already reflected in prices"),
    ]
    for band, share in ENERGY_SHARE.items():
        rows.append(("Energy", f"ENERGY_SHARE[{band}]", share, "Energy cost as share of sales"))
    rows.append(("Energy", "DEFAULT_PASS_THROUGH", DEFAULT_PASS_THROUGH, "Share of energy rise passed to customers"))
    for t, v in ENERGY_PASS_THROUGH.items():
        rows.append(("Energy", f"PASS_THROUGH[{t}]", v, "Essential product: steady demand allows more pass-through"))
    for t, (band, note) in ENERGY_INTENSITY.items():
        rows.append(("Energy intensity", t, band, note))
    for name, p in SCENARIOS.items():
        for k, v in p.items():
            if k in ("label", "description"):
                continue
            rows.append((p["label"], k, v if not isinstance(v, dict) else ", ".join(f"{a}: {b:+.3f}" for a, b in v.items()), p["description"]))
    for t, note in TRIAL_DRIVEN.items():
        rows.append(("Override", t, 0.0, note))
    return pd.DataFrame(rows, columns=["group", "parameter", "value", "meaning"])


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    print((company_impacts() * 100).round(1).to_string())
