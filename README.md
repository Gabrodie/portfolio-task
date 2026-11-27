# Portfolio Task: Investing £100k across 20 Companies

This project picks a portfolio from 20 fictional companies, decides how much of £100,000 to put in each, and explains why. The money is invested for **2026–2028**, and all the data runs to **31 December 2025**.

The work is split into **four notebooks**. Each one builds on the previous one:

```
 Raw data ──► 1. Clean ──► 2. Explore ──► 3. Score & rank ──► 4. Build portfolio ──► Final answer
```

---

## The task in one paragraph

A simulator will run our portfolio through 2026–2028 and score it with:

> **Score = total return − ½ × volatility − ½ × max drawdown**

So we are rewarded for making money and **penalised for a bumpy ride** (volatility) and for **big falls** (drawdown). That formula shapes every decision below: we want solid, steady companies spread across different risks, not just the highest flyers.

The pack also says the data is a "raw export" that **may contain mistakes**, and that finding them (data investigation) is assessed.

---

## What's in the folder

| File / folder | What it is |
|---|---|
| `Candidate_Pack.pdf` | The brief: task, rules, market briefing, scoring formula |
| `Company_Factsheets.pdf` | One checked page per company. We trust this over the spreadsheet |
| `Historical_Data.xlsx` | The raw data: yearly figures (2016–2025) and daily share prices |
| `01_cleaning.ipynb` | **Step 1:** find and fix data errors |
| `02_eda.ipynb` | **Step 2:** explore the data (EDA = exploratory data analysis) |
| `03_scoring.ipynb` | **Step 3:** score every company and test the scoring on past data |
| `04_portfolio.ipynb` | **Step 4:** choose weights, check risks, freeze the answer |
| `src/portfolio_tools.py` | Reusable maths: returns, volatility, drawdown, optimiser |
| `src/scenarios.py` | "What if…" tests (e.g. energy prices +20%) |
| `tests/` | Automatic checks that the maths code works |
| `reference/` | Numbers copied from the factsheets, used to cross-check the spreadsheet |
| `output/` | Cleaned data, scores, the final portfolio, and all charts (`output/figures/`) |
| `PLAN.md` | The full plan and a dated log of decisions |

---

## Step 1: Clean the data (`01_cleaning.ipynb`)

**Goal:** make sure we're not building on wrong numbers.

**How:**
1. **Basic checks.** Are there duplicate rows? Weekend dates? Missing prices? Gaps in the dates?
   Everything passed. The 79 missing weekdays are exactly UK bank holidays.
2. **Expected blanks.** The three financial companies (CDB, BSL, CRM) have no cash-flow or debt figures. The pack says this is normal, so we leave them blank and give them their own measures later.
3. **Does the data agree with itself?** For example, free cash flow should equal operating cash flow minus capital spending. Profit margins shouldn't suddenly jump to five times their usual level.
4. **Does the data agree with the factsheets?** We compared about 1,265 numbers against the checked factsheets.

**Three planted errors were found.** Each was confirmed in two separate ways, then fixed:

| Company | What was wrong | How we knew | Fix |
|---|---|---|---|
| **BSL** | 2025 profit £1,000m | Margin 80% (normally 9–18%), factsheet says £100m | → £100m (an extra zero) |
| **QCK** | 2025 free cash flow +£840m | Cash in − spending = −84; factsheet says −84 | → −£84m (wrong sign and decimal) |
| **MGS** | Price on 17 Jun 2024 = 1,755.51 | 101 × the day before, back to normal the next day | → 17.385 (average of the neighbouring days) |

We also **ignore** `followers_thousands` (social-media followers). It's noisy and says nothing about the business.

**Output:** `output/annual_clean.csv`, `output/prices_clean.csv`, and `output/cleaning_log.csv` (a record of every fix).

---

## Step 2: Explore the data (`02_eda.ipynb`)

**Goal:** understand the companies before scoring them.

**What we looked at:**
1. **Share-price behaviour:** return, volatility, worst fall, and how the shares move together.
2. **Business health:** sales growth, margins, cash generation, debt, share dilution, P/E.
3. **Financial companies** separately (overdue loans, capital buffers, insurance claims).
4. **Value vs quality:** which shares are expensive, and which are cheap for a reason.
5. **Market briefing:** how much each company depends on the themes in the brief (transport spending, healthcare, essential tech, weaker household spending, refinancing debt).
6. **Point-in-time rule:** a company's figures for year Y are only *published* on 31 March of Y+1. When we look at the past, we only use what was known at that date. This prevents "cheating with hindsight".

**Main finding:** the shares hardly move together (average correlation ≈ 0.09). So **spreading the money works very well**: volatility falls from about 18% with 1 share to about 8% with 8–10 shares. That's why we hold around 10 companies.

---

## Step 3: Score and rank the companies (`03_scoring.ipynb`)

**Goal:** turn the data into one ranking, then check that the ranking would have worked in the past.

**3a. Eligibility gate.** First we remove companies that fail basic tests:
negative 3-year free cash flow, **or** a loss in 2025, **or** heavy share dilution.
This removes **FAI, VGB, QCK and VTF**. These are volatile cash-burners, and the scoring formula punishes volatility and big falls.

**3b. Strength score (0–100).** How healthy is the business?
Cash conversion, debt level, debt due by 2027, margin trend, margin stability, and earnings growth.

**3c. Valuation score (0–100).** Is the price reasonable?
Earnings yield, cash-flow yield, P/E compared with the company's own history, and P/E adjusted for growth.

> Scores use **ranks**, not raw values, so one extreme number can't dominate.

**3d. Combine them: 70% strength, 30% valuation.** Then small adjustments are added:
- **Risk overlay:** a small penalty for high volatility or big past falls.
- **Macro overlay:** a small nudge from the market briefing. It is capped so the briefing *informs* the ranking but doesn't dominate it.

**3e. Back-test (does the scoring work?).** We pretended to be at the end of 2018, 2019, 2020 and 2021, scored the companies using **only the data available then**, and checked how the top 10 did over the following year. Then, once the method was fixed, we checked it once on 2022–2024 (the **hold-out**, data we hadn't used to make choices).

| Result (hold-out years) | Simulator score |
|---|---|
| Our top 10 | **32.8** |
| All eligible companies | 21.6 |
| Benchmark | 3.5 |

**Honest caveat:** the scoring clearly helps, but the back-test **couldn't tell us the best split** between strength and valuation. Almost every split scored about the same. **70/30 is a declared judgement:** it leans to strength because of the drawdown penalty and the 2027 refinancing risk. The sample is also small (16 companies, a few years), so this is evidence, not proof.

**Output:** `output/scores_2025.csv`, `output/shortlist.csv`.

---

## Step 4: Build the portfolio (`04_portfolio.ipynb`)

**Goal:** decide *how much* to put in each of the top 10.

**4a. Sizing with Modern Portfolio Theory (MPT).** An optimiser finds the mix with the best return per unit of risk (the **Sharpe ratio**, with a 3% cash rate). Two choices make it more robust:
- **Expected returns come from our scores**, not from past returns. Past returns are noisy, and optimisers over-react to them.
- **Caps:** each holding between 5% and 15%, at most 30% in one sector, at most 35% in one theme.

**4b. Out-of-sample check.** Using data up to 2022 only, we compared 5 weighting methods on 2023–2025 (equal weight, inverse volatility, minimum variance, and two MPT versions). Because the shares barely move together, the methods end up close. MPT mostly confirms the diversification story.

**4c. Risk checks and scenarios.** We checked exposure by sector, theme and refinancing, then ran the pack's four "what ifs": faster rate cuts, delayed transport projects, energy +20%, and weaker household spending. For each one we note which holdings drive the impact.

**4d. Freeze.** The final answer is saved with a timestamp **before** the simulation, so it can't be changed after seeing results.

### Final portfolio (`output/recommendation_frozen.csv`)

| Company | Sector | Weight | £ |
|---|---|---|---|
| APR, Apex Rail | Industrials | 15% | 15,000 |
| BFC, Bluefin Cyber | Technology | 14% | 14,000 |
| LNP, Lantern Payments | Financials | 13% | 13,000 |
| FFF, Field & Fable Foods | Consumer | 12% | 12,000 |
| ORP, Oriel Pharma | Healthcare | 10% | 10,000 |
| MGS, Marigold Systems | Technology | 10% | 10,000 |
| HLM, Helix Medical | Healthcare | 8% | 8,000 |
| CRM, Crown Mutual | Financials | 7% | 7,000 |
| NCL, Northstar Cloud | Technology | 6% | 6,000 |
| CSE, ClearSpan Engineering | Industrials | 5% | 5,000 |
| **Total** | | **100%** | **100,000** |

**Known weak spots (worth raising in the presentation):**
- BFC is the most expensive stock. If its P/E falls back to normal, the portfolio loses about 4.7%.
- APR + CSE put 20% into transport, which is exposed if projects are delayed.
- The last places (CSE vs CDB vs CRM) are close calls.

---

## How to run it

```bash
git clone https://github.com/Gabrodie/portfolio-task.git
cd portfolio-task

# one-time setup (Python 3.11)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# run the automatic tests
pytest tests/

# open the notebooks (run them in order 01 → 04)
jupyter notebook
```

> ⚠️ Re-running `04_portfolio.ipynb` from the top writes a new timestamp into the frozen recommendation. To just *read* the results, open the notebooks. All outputs are already saved inside them.

---

## Glossary

| Term | Plain meaning |
|---|---|
| **Volatility** | How much the price jumps around day to day (yearly %) |
| **Max drawdown** | The biggest fall from a peak to a low |
| **Correlation** | Whether two shares tend to move together (1 = always, 0 = unrelated) |
| **P/E** | Share price ÷ earnings per share: how many years of profit you pay for |
| **Free cash flow (FCF)** | Cash left after running and investing in the business |
| **Cash conversion** | FCF ÷ profit: how much of the profit is real cash |
| **Dilution** | New shares issued, which shrinks each existing share's slice |
| **Back-test** | Testing a method on the past, using only what was known at the time |
| **Hold-out** | Data kept aside and looked at only once, as a fair final test |
| **Look-ahead bias** | Accidentally using information that wasn't available yet |
| **Sharpe ratio** | (Return − cash rate) ÷ volatility: return per unit of risk |
| **MPT** | Modern Portfolio Theory: choosing weights to balance return against risk |
