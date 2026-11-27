# Portfolio task — Phase 1 plan: data cleaning + EDA

## Context
Investment work-experience task: pick a portfolio from 20 fictional companies, invest £100k for 2026–2028, present it in about 10 minutes.
The pack says the workbook is a raw export and may contain mistakes, and assessment explicitly covers "data investigation".
So before any ranking or weighting, we must (1) clean the data with a written record of each fix and (2) run an EDA to understand it.

Materials:
- `Candidate_Pack.pdf`: brief, methodology, data-check guidance, market briefing, scoring formula (return − ½ vol − ½ max drawdown)
- `Company_Factsheets.pdf`: 20 one-page factsheets. These are the **checked** source and our reference for corrections
- `Historical_Data.xlsx`
  - `Annual figures`: 200 rows (20 companies × 2016–2025), 20 columns
  - `Daily prices`: 2,529 trading days, 2016-01-04 to 2025-12-31, 20 tickers + BENCHMARK

## Pre-scan findings (already verified)
| # | Issue | Evidence | Proposed treatment |
|---|---|---|---|
| 1 | **MGS price spike** on 2024-06-17: 17.38 → 1,755.51 → 17.39 | Exactly ×101 for one day, then reverses; factsheet chart is smooth | Replace with the average of the neighbouring days (or treat as missing), then recompute returns and volatility |
| 2 | **BSL 2025 profit = 1,000** (factsheet: 100) | Margin jumps to 80% (history 9–18%), payout ratio collapses to 0.02, implied P/E 0.6x vs 6.0x on factsheet | Correct to 100.0 (×10 unit error) |
| 3 | **QCK 2025 free cash flow = +840** (factsheet: −84) | OCF 149.51 − capex 233.51 = −84.0 | Correct to −84.0 (sign and decimal error) |
| 4 | Date column is stored as text | All 2,529 cells are of type `str` | Parse to datetime |
| 5 | Planned blanks: CDB, CRM, BSL have no OCF/capex/FCF/debt/cash; only lenders have loans_overdue/capital_cushion; only CRM has claims_ratio/capital_coverage | Matches the pack's note | Keep as NaN; handle financials with their own metrics |
| — | Checked and genuine (not errors) | HBL 2021 profit spike (160) and VTF 2025 profit (72) match the factsheets. FAI/VGB/QCK/VTF share counts grew ×1.36 (dilution, consistent with the factsheet text) | Keep; note as real risk signals |
| — | `followers_thousands` is noisy (e.g. NCL jumps between 264 and 4,276) and has no financial meaning | Factsheets warn against using it | Exclude from scoring |

Clean on: no duplicate company-years or dates, no weekend dates, no gaps > 4 days, no missing prices, no negative levels, `available_date` = year+1-03-31 (2025 = 2025-12-31).

## Working mode (updated 2026-11-11, replaces the earlier "user builds, Claude coaches" choice)
- **Claude builds both notebooks completely, runs them so all outputs and charts are saved, and the user reviews them afterwards.**
- Each notebook is written as a readable walkthrough: a markdown cell before each code cell explaining *what* the check is and *why* it matters, so the user can follow and present it.
- Update memory: replace `coaching-mode.md` with the new preference (Claude builds, user reviews).

## Files to create (all in `~/Desktop/portfoliotask/`)
```
PLAN.md                         copy of this plan (user request), kept up to date as the work progresses
.venv/                          python venv: pandas, openpyxl, matplotlib, jupyter
reference/factsheet_tables.csv  hand-transcribed "Ten years in numbers" tables + headline cards from Company_Factsheets.pdf
reference/exposures.csv         per-company % of sales by theme + % of borrowing refinancing by 2027 (from factsheet footnotes)
01_cleaning.ipynb
02_eda.ipynb
output/annual_clean.csv
output/prices_clean.csv
output/cleaning_log.csv         issue | evidence | treatment | effect
output/figures/*.png            charts saved for reuse in slides
```
Notebooks are generated as JSON with `nbformat` from a builder script kept in the scratchpad (not the project), then run with `jupyter nbconvert --to notebook --execute --inplace`.

## Notebook 1: `01_cleaning.ipynb`
1. **Setup and load.** Read both sheets and parse `Date` and `available_date` to datetime.
2. **Structural checks.** dtypes, rows per ticker (expect 10), duplicate (ticker, year) and duplicate dates, weekend dates, gaps between trading days, non-positive values.
3. **Missing values: expected vs unexpected.** A table of NaN counts by ticker × column. Assert that the blanks are exactly the financials pattern (CDB/BSL/CRM blank cash-flow and debt; lender and insurer fields only where relevant).
4. **Internal consistency.** FCF vs OCF − capex (residuals flag QCK 2025). Margin z-score against the company's own history (flags BSL 2025). Payout ratio stability (flags BSL 2025). Year-on-year jumps in levels, with a "does it reverse?" column.
5. **Cross-check against factsheets.** Merge with `factsheet_tables.csv` and report rows where raw differs from the factsheet by more than the rounding tolerance. Expected: only BSL profit 2025 and QCK FCF 2025. Also compare 2025 headline cards (price, P/E, yield, market value, staff, net debt).
6. **Price anomaly check.** Daily returns beyond ±15% followed by an opposite move. Flags MGS 2024-06-17. Before/after chart.
7. **"Looks odd but genuine" section.** HBL 2021 profit, VTF 2025 profit jump, the dilution of FAI/VGB/QCK/VTF (×1.36 shares), FAI's price falling from 462 to 60. Each is confirmed against the factsheet and kept.
8. **Apply corrections.** BSL profit 1000 → 100; QCK FCF 840 → −84; MGS 2024-06-17 → mean of neighbouring days. Assert that every check passes after the fix.
9. **Cleaning log and effect.** Show what each error *would have done* to a naive screen (e.g. BSL P/E 0.6x ranked cheapest; MGS volatility ~3,000% vs ~15%; QCK FCF yield flipping positive). Save the outputs. Note that followers are excluded as non-financial.

## Notebook 2: `02_eda.ipynb` (reads `output/` only)
1. **Price behaviour.** Growth of £100 vs benchmark (small multiples by sector); annualised return and volatility; maximum drawdown and its dates; beta vs benchmark; a risk/return scatter; return correlation heatmap clustered by sector (shared risks). Also the exercise score (return − ½vol − ½MDD) computed historically per stock over the last 3 years, for context only.
2. **Fundamentals panel (2025 + trend).** Sales CAGR (5-year), margin level and trend slope, margin stability (std), FCF conversion (FCF/profit, multi-year), net debt / profit, share dilution, P/E, dividend yield, earnings yield. One summary table plus distribution plots for each candidate ranking metric (showing outliers and why P/E for loss-makers is NaN).
3. **Financials separately.** CDB and BSL overdue-loan and capital-cushion trends side by side; CRM claims ratio and capital cover.
4. **Valuation vs quality.** A P/E vs margin/FCF-quality scatter that marks the "expensive growth" (BFC, QCK, VTF) and "cheap for a reason" (HBL, BSL) names.
5. **Market-briefing exposure map.** From `exposures.csv`: a heatmap of each company's sensitivity to transport ↑, healthcare ↑, essential tech ↑, household spending ↓ and refinancing risk, giving a simple macro tilt score per company.
6. **Point-in-time sanity.** Demonstrate the `available_date` lag (figures for year Y are usable from 31 March of Y+1) as the foundation for the later backtest.
7. **Key takeaways.** A markdown summary of what the EDA suggests, to feed the later scoring stage. No portfolio is chosen yet.

Style: matplotlib, consistent sector colours, labelled axes and titles, each figure saved to `output/figures/`.

## Later phases (to discuss after EDA)
Scoring/shortlist → point-in-time backtest using `available_date` → weights and risk check → scenario tests → presentation.

## Verification
- Both notebooks run top to bottom with `nbconvert --execute` and no errors. The outputs stay in the files for review.
- Assertions inside notebook 1 after the corrections: BSL 2025 implied P/E = 6.0x; QCK FCF = OCF − capex; MGS maximum absolute daily return under 15%; the factsheet cross-check shows **zero** mismatches; every 2025 headline card matches.
- Notebook 2 loads only the cleaned files, and its numbers (e.g. MGS volatility ~15%) reflect the corrections.
- Before reporting back, I spot-read the figures in `output/figures/` to confirm they render properly.

---
## Progress log
**2026-11-11: Phase 1 complete (cleaning + EDA built and executed by Claude; awaiting user review)**
- `01_cleaning.ipynb`: all structural checks pass. The 79 missing weekdays are exactly the UK bank holidays. 3 errors were found, each proven two ways, corrected and re-tested (BSL profit ×10, QCK FCF sign/decimal, MGS ×101 price spike). The factsheet cross-check shows 0 mismatches after the fixes.
- `02_eda.ipynb`: price behaviour, diversification, stress test, fundamentals, financials, valuation/re-rating, macro exposure, point-in-time helper `as_of()`, key takeaways.
- Main EDA finding: the shares are almost uncorrelated (0.09 daily) and have beta ≈ 0 to the benchmark, so diversification cuts volatility from about 18% (1 share) to about 8% (8–10 shares).
- Reference data: `reference/factsheet_tables.csv`, `factsheet_cards.csv`, `exposures.csv` (hand-transcribed from the factsheets PDF).
- Next (after review): scoring/shortlist → point-in-time back-test → weights and risk check → scenarios → presentation.

---
# Phase 2 plan (approved 2026-11-11)
_Note: the back-test design in Step 4 replaces Step 5's dates; the strength/valuation split is chosen by the back-test, so there is no fixed 60/40 default._
## Recommended pipeline (Claude builds; user reviews)

### Step 1: Eligibility gate (before scoring)
Exclude companies that fail basic viability: **negative 3-year free cash flow OR a loss in 2025 OR >20% dilution over 10 years**.
This removes FAI, VGB, QCK and VTF. Reason: the volatility and drawdown penalties make 29%-volatility cash-burners very costly, and they need new money to survive at higher rates.
Show the gate explicitly (included and excluded, and why), as the pack asks.

### Step 2: Financial-strength score (the user's idea), 0–100
Rank-based (percentiles), equal-weighted sub-scores, so no single outlier dominates:
- **Cash quality:** 3-year cash conversion (FCF ÷ profit)
- **Balance sheet:** net debt ÷ profit, and debt to refinance by 2027 ÷ operating cash flow
- **Profitability trend:** 5-year margin change, plus margin stability (lower 10-year spread scores better)
- **Growth that is earned:** 5-year EPS growth
- Financials (CDB, BSL, CRM) get the same 0–100 scale from their own measures (overdue-loan level and trend, capital cushion trend; claims ratio and capital cover for CRM) plus the shared measures (margin stability, EPS growth). LNP is scored as a non-financial.

### Step 3: Valuation score (the user's idea), 0–100
- **Earnings yield** (1 ÷ P/E) and **FCF yield**, ranked
- **Re-rating risk:** P/E now vs the company's own 5-year average P/E (a big expansion scores worse)
- **Growth-adjusted price:** P/E ÷ EPS growth (PEG), which stops low-growth "cheap" names automatically winning
- Present it as a **quality vs value map**, with strength on the y-axis and valuation on the x-axis, divided into four quadrants: "quality at a fair price", "expensive quality", "cheap for a reason" and "avoid"

### Step 4: Combine, plus risk and macro overlays
- **The strength/valuation split is chosen by the back-test (user decision, 2026-11-11), not assumed.** Discussion findings from the prototype:
  the two scores are negatively correlated (−0.45); the top 10 is identical anywhere from 70/30 to 100/0; at 60/40 HBL enters, at 50/50 HHM enters and BFC drops out.
  So the split matters, and the evidence must decide it.
- How the back-test chooses (safeguards against overfitting):
  - Candidates: blended splits 0/100 … 100/0 in steps of 10, **plus** the two-stage variant (strength hurdle → valuation ranking), so both designs compete on equal terms.
  - Design decisions on 31 Dec 2018, 2019, 2020, 2021, each with 1-year forward windows (2019–2022), so the design data stops at 31 Dec 2022. **Hold-out:** decisions on 31 Dec 2022, 2023, 2024 (forward 2023–2025) are only looked at once the choice is fixed.
  - Metrics computed point-in-time with `as_of(date)`, and growth/trend windows shortened to the history available at each date (2016 is the first year).
  - Evaluation per candidate: the simulator score (return − ½vol − ½max fall) of the equal-weight top 10; the top-minus-bottom return spread; and rank correlation between score and forward return. Report the mean **and** worst year.
  - **Selection rule:** choose from the *plateau*, i.e. the range of splits within about 1 standard error of the best. Within the plateau, prefer the more strength-heavy option (justified by the drawdown penalty and the 2027 refinancing horizon). Never just take the single best point.
  - Then confirm on the hold-out years and report honestly if it doesn't hold.
  - Caveat in the presentation: 16 eligible companies × 4 design years is a small sample; the back-test is evidence, not proof. The macro overlay can't be back-tested.
- Composite = chosen split
- Risk overlay: a small adjustment for 3-year volatility and 10-year max fall
- Macro overlay: a small adjustment from the exposure tilt (EDA section 5), capped so the briefing **informs but doesn't dominate**. This lets the presentation state how much influence the briefing had.

### Step 5: Back-test the scoring (point-in-time)
- Decision dates (as implemented): end-2018 to end-2021 (design) and end-2022 to end-2024 (hold-out), with 1-year forward windows; see Step 4. At each date, use only `as_of(date)` figures and that date's prices.
- Measure the following 3-year (or available) forward return, volatility and drawdown for the top vs bottom halves, and the exercise score.
- Ablation: strength only, valuation only, combined. Does each part add value?
- Be honest about the limits: 20 stocks, overlapping windows, and the macro overlay can't be back-tested (Dec 2025 information only).

### Step 6: Portfolio construction with Modern Portfolio Theory (user choice: MPT sizes the shortlist)
- **Selection** stays score-driven: about **8–12 holdings** from the top of the composite (the diversification curve flattens after about 8).
- **Sizing:** long-only constrained mean–variance optimisation (scipy `minimize`, SLSQP) on the shortlist:
  - Covariance: daily returns, the 3 years to 31 Dec 2025 (check with 10 years), annualised; optionally shrunk toward a constant-correlation matrix for stability.
  - **Expected returns come from the composite scores, not historical means:** map score ranks onto a modest spread (e.g. benchmark-like 7% ± 3%) and blend with an equal-risk prior. This is a simplified Black-Litterman approach that avoids the "error-maximiser" problem.
  - Objective: maximise Sharpe (3% cash rate, as in the pack's glossary). Constraints: weights sum to 1; 2% ≤ w ≤ 15%; sector ≤ 30%; theme exposure ≤ 35%.
- **Efficient frontier chart** for the shortlist, marking the chosen portfolio, equal weight, minimum variance and the benchmark.
- **Out-of-sample comparison** (data up to 31 Dec 2022 only, evaluated on 2023–25 with the simulator's formula and drawdown): equal weight / inverse volatility / minimum variance / max-Sharpe using *historical-mean* returns / max-Sharpe using *score-based* returns. Report honestly whether optimisation helped.
- Note for the presentation: with correlations around 0.09, minimum variance ≈ inverse volatility. MPT confirms the diversification story; the drawdown penalty and macro-theme risk are outside MPT, which is why we keep the caps and scenarios.
- Dependency: `.venv/bin/pip install scipy`.

### Step 7: Risk checks and scenarios
- Concentration: sector, theme, refinancing and household-spending exposure of the final portfolio
- Scenarios from the pack: faster rate cuts / transport projects delayed / energy +20% / household spending weaker. Estimate the direction and rough size of the impact using the exposures, and say which holdings drive it
- Sensitivity: change the score weights (e.g. 50/50, 70/30) and drop one measure at a time. How stable is the shortlist?

### Step 8: Freeze, then present
- Final table (company, weight, £ amount, one-line rationale), **frozen before the simulation**, saved to `output/recommendation_frozen.csv` with a timestamp
- Presentation deck: portfolio → method → data quality example (BSL/MGS) → market conditions → risks → (after simulation) results and reflection
- After the simulation: a separate notebook for the reflection, clearly marked as post-hoc

## Files
- `src/portfolio_tools.py`: reusable functions (point-in-time `as_of`, performance metrics and simulator score, covariance, constrained MPT optimiser, efficient frontier, back-test harness)
- `src/scenarios.py`: exposure-based scenario shocks per company and portfolio
- `03_scoring.ipynb`: steps 1–5 (gate, strength, valuation, composite, back-test of the score)
- `04_portfolio.ipynb`: steps 6–8 (MPT sizing, out-of-sample comparison, risk checks, scenarios, frozen recommendation)
- `PLAN.md`: append this phase plan and progress

## Execution strategy (user asked to use sub-agents where optimal)
The steps are partly sequential (portfolio sizing needs the shortlist), so sub-agents run only where the work is genuinely independent and writes separate files:

**Wave 1, three agents in parallel:**
| Agent | Type | Task | Writes |
|---|---|---|---|
| A: Scoring | fork (inherits full context) | Build and execute `03_scoring.ipynb`: gate, strength, valuation, composite, quadrant chart, point-in-time back-test (design: decisions end-2018 to end-2021; hold-out: end-2022 to end-2024; 1-year windows), ablation; save `output/scores_2025.csv` and `output/shortlist.csv` | `03_scoring.ipynb`, `output/scores_*`, figures `03_*` |
| B: MPT toolkit | fork | Install scipy; write `src/portfolio_tools.py` (optimiser with weight/sector/theme caps, frontier, min-variance, inverse-volatility, Sharpe with 3% cash, simulator score, drawdown) and unit-test it on synthetic and real data (weights sum to 1, caps hold, min-variance ≤ equal-weight volatility) | `src/portfolio_tools.py`, `tests/test_portfolio_tools.py` |
| C: Scenarios | fork | Write `src/scenarios.py`: a shock table for the pack's 4 scenarios (faster rate cuts, transport projects delayed, energy +20%, weaker household spending) built from `reference/exposures.csv` and factsheet notes (energy users: NCL, FFF, HBL, ORP), with documented assumptions; a function to apply it to any weight vector | `src/scenarios.py` |

**Wave 2, main session (sequential, needs A + B + C):** build and execute `04_portfolio.ipynb` from the shortlist plus the toolkits: MPT sizing with score-based expected returns, efficient frontier, out-of-sample comparison of 5 weighting schemes, concentration and scenario checks, sensitivity, frozen recommendation.

**Wave 3, one fresh reviewer agent** (general-purpose, *no* inherited context, for independent eyes): audit `03` and `04` for look-ahead bias (`available_date` respected; prices only up to the decision date), constraint violations, arithmetic errors and claims in the markdown not supported by outputs. Report findings; the main session fixes them and re-runs.

Agents return short summaries; the main session checks their outputs (runs notebooks, reads figures) before relying on them.
Also save the memory: the user prefers sub-agents where work can run in parallel.

## Defaults chosen (user can override when getting into specifics)
Eligibility gate on; 60/40 strength/valuation; 8–12 holdings; caps 15% / 30% / 35%; macro overlay capped small.

## Verification
- Both notebooks run top to bottom (`nbconvert --execute`) with no errors.
- Asserts: weights sum to 100%; caps respected; the score uses only point-in-time data at each back-test date (`available_date <= decision date`).
- Spot-check that the shortlist is sensible against the EDA groups, and explain any surprises.

---
## Progress log: Phase 2 (2026-11-11)
- **Built:** `03_scoring.ipynb` (Agent A), `src/portfolio_tools.py` + tests (Agent B), `src/scenarios.py` + tests (Agent C), and `04_portfolio.ipynb` (main session). All notebooks run without errors; 22/22 tests pass.
- **Independent review (fresh agent):** no look-ahead leak; every recomputed number matched. Fixes applied:
  - financial companies' health measure now has the same weight in 2025 as in the back-test (2 of 5 strength measures)
  - re-rating P/Es use the same earnings lag as the current P/E
  - MPT expected returns come from the composite score (no double-counting of volatility)
  - rounded weights are used for all risk checks and scenarios
  - scenario edge cases fixed (loss-makers with net cash; insurer description)
  - leave-one-year-out stability check added
  - honest-limits notes added (the EDA saw the full sample; the OOS test leaves out the overlays)
- **Back-test outcome:** the scores clearly add value (hold-out: 32.8 for the scored portfolio vs 21.6 for all eligible companies, 3.5 for the benchmark), but the strength/valuation split is **inconclusive** (the plateau covers almost all splits; leave-one-out picks 100/0 ×3 and 40/60 ×1). More frequent decision dates were rejected (false precision).
- **Decision (user):** **70/30**, declared as a judgement. It matches 100/0 holdings and scores in every design year but ranks the list better (rank correlation 0.41 vs 0.29) and keeps valuation in the MPT expected returns.
- **Current frozen recommendation** (`output/recommendation_frozen.csv`): APR 15, BFC 14, LNP 13, FFF 12, ORP 10, MGS 10, HLM 8, CRM 7, NCL 6, CSE 5 (%). The earlier 60/40 draft is kept in `output/recommendation_draft1_superseded.csv`.
- **Open points to discuss:** BFC's weight (re-rating risk about −4.7% for the portfolio); APR+CSE transport concentration (20%); the contested last places (CSE/CDB/CRM).
- **Next:** user review → presentation deck → (after the simulation) reflection notebook.

## Progress log: 2026-11-12
- Appendix added to `04_portfolio.ipynb` (cells 37–52, executed on their own so the frozen recommendation and its timestamp are unchanged): A1 back-test by split (design + hold-out), A2 holdings sweep 5–14 (post-hoc), A3 selection vs weighting, A4 MPT with past returns / wide score range, A5 effect of overlays on the ranking.
- Findings recorded: the valuation-heavier splits scored best in the design years (40/60 23.4 vs 70/30 18.2, within the SE); the hold-out favoured strength-heavy splits. 7–8 holdings back-tested slightly better than 10 (kept 10 for single-company risk). The overlays swapped CSE in for CDB (5% of the money) and reordered the top (BFC 1st, ORP 8th → 4th).
- Factsheet tables re-verified automatically against the PDF text layer (200/200 rows match).
- Wording fixes applied (2026-11-12): notebook 01 comparisons count (about 1,265); notebook 02 net-debt range (CSE 0.53×) and GVH relabelled "weak rather than cheap". Markdown only, no re-run needed.
