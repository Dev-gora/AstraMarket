# UI_UX_SPECIFICATION — Beginner-First Interface, Guided Onboarding, and the Local Research Assistant

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md` (sections 14, 16, 21), `TECHNICAL_ARCHITECTURE.md` (sections 21, 22), `PREDICTION_ENGINE_SPECIFICATION.md` (sections 2, 11), `RISK_MANAGEMENT_SPECIFICATION.md` (sections 2, 17), `PAPER_TRADING_SPECIFICATION.md` (section 17), `HISTORICAL_BACKTESTING_SPECIFICATION.md` (section 12), `API_INTEGRATION_SPECIFICATION.md`

---

## 1. Product feel: an assistant, not a terminal

The App should feel like a calm, intelligent personal financial assistant. It talks plainly, shows one clear next step, explains every term, and hides complexity until the user asks for it. It must not feel like a professional trading terminal: no dense tickers, no flashing prices, no order ladder, no jargon-first labels, no urgent prompts.

Design goals and how they are enforced:

| Goal | What it means in the interface |
|---|---|
| **Calm** | One main question per screen ("What should I look at today?", "What does this mean?"). Whitespace over density. No real-time price flicker; prices show with a timestamp. No countdown timers, no "act now", no streak pressure. |
| **Honest** | The App says what it does not know ("The App cannot estimate your chance of success here yet"). Every recommendation card carries "Educational only — not investment advice" and the data time. Probabilities only when calibrated; otherwise the break-even win rate is shown. No guarantee wording anywhere. |
| **Assistant voice** | Screens lead with a sentence a person would say aloud ("No buys today. Prices are near their recent highs and reward is small compared with risk."), then show the numbers. Every screen offers a sensible next step button and "Ask the assistant". |
| **Plain first, depth on demand** | The first layer is the verdict, the money at risk, and the reason in plain words. Scores, sub-scores, metadata, raw formulas, and logs live in "Show the work". Risk numbers and reasons are never hidden in any mode. |
| **Beginner-safe** | Beginner mode is the default. It uses plain words, step-by-step flows, and confirmations for risky actions. Advanced mode adds controls and details, never removes warnings or risk data. |
| **Never alone** | Every term has an inline explanation. Every empty state explains what is missing and offers the next step. Every error says what happened and what to do. Every screen has a "Learn about this" link. |
| **No dark patterns** | No celebratory animations for wins, no red flashing for losses, no shaming after a stop-out ("The stop did its job"), no push notifications that provoke trades, no default-on risky options (trailing stop, auto-plan for manual trades, forced selling on drawdown). |

---

## 2. Design language, layout, and component system

### 2.1 Visual identity and tokens
- **Mood:** warm, quiet, trustworthy. A soft off-white background with deep ink text, one primary colour (calm teal-blue) for actions, muted secondary colours. Colour is supportive, never the only carrier of meaning.
- **Typography:** one readable sans-serif for UI text and numbers; tabular figures for tables so digits line up. Base 16 px, line height 1.5; headings 20–28 px. Maximum text column about 72 characters for explanations.
- **Colour semantics:** profit/up = green tone with ▲ and the word "up"; loss/down = warm red tone with ▼ and the word "down"; caution = amber with an icon; neutral = grey. Labels use text + icon + colour (for example "BUY" with an upward icon). WCAG AA contrast (4.5:1 text, 3:1 large text and UI components). Colour-blind safe palette checked by a contrast test.
- **Surfaces:** rounded cards (12–16 px radius) with subtle borders, no heavy shadows. Group related numbers in one card. Left navigation rail (collapsible) + top bar with search, data-freshness pill, alert bell, and the assistant button.
- **Spacing:** 8 px scale; comfortable padding; each card has one job.
- **Motion:** short (150–200 ms) fades and small slides only. Respect `prefers-reduced-motion`; no animated gains or confetti ever.
- **Charts:** bundled Lightweight Charts (no CDN). Calm default colours, readable axes; overlays off by default except moving averages mentioned in the explanation. Every chart has a "Table view" for screen readers and for users who prefer numbers.

### 2.2 Layout and navigation
- **Primary navigation (left rail, in this order):** Dashboard · Scan & Markets · Recommendations · Portfolio · Watchlist · Practice · Replay · Performance · Assistant. Then a lower group: Backtest Lab (under Research in Beginner mode; visible in Advanced), Data Health, Help & Glossary, Settings.
- **Beginner vs Advanced navigation:** Beginner shows the nine core items plus Help and Settings. Advanced adds Backtest Lab, Models, Data Health, Backups, Logs, and Advanced settings. The mode toggle is in the top bar and Settings; switching never hides risks.
- **Top bar:** global search (instruments, terms, pages; `Ctrl/Cmd + K`), market-status pill for stocks and crypto (Open / Closed / Holiday / Data delayed / Stale) with last update time, alert bell, "Ask the assistant" button, practice badge when on paper screens.
- **Global banner area** (below top bar, one at a time, dismissible only for info): OFFLINE, DEMO ("Sample data — not live"), DATA STALE, DRAWDOWN CONTROL ACTIVE, BACKUP OLD, INTEGRITY ALERT, ASSISTANT NOT A REAL ADVISER (persistent small text in the assistant panel).
- **Responsive:** primary target is desktop browser 1280 px and wider. Layout works read-only down to 360 px wide (cards stack, tables scroll horizontally with a sticky first column). Trading actions are allowed on small screens only through the same preview-and-confirm flow, with large buttons.
- **Page skeleton:** page title in plain words → one-line purpose → primary action → status/freshness line → content cards → "Learn about this" and "Ask the assistant" footer links.

### 2.3 Component library (shared, no page-specific one-offs)
| Component | Purpose and required behaviour |
|---|---|
| `label-chip` | Text + icon + colour for BUY, BUY MORE, HOLD, PARTIAL SELL, SELL, WATCHLIST, IGNORE, NO TRADE, and system states. Tapping shows the glossary definition of that label. Never colour-only. |
| `recommendation-card` | The core card (section 6.1). Collapsed view = verdict, one-line reason, risk numbers in money, data time, disclaimer. "Why?" expands the explanation. Buttons: "Practice this trade" (when actionable), "Add to watchlist", "Ask about this". |
| `explanation-builder` | Renders the stored plain-language explanation verbatim (from the prediction spec section 11) with optional "Explain like I'm new" simplification switch that only rephrases template parts, never invents numbers. |
| `risk-box` | Stop, targets, R:R, risk in money and %, position size, costs, break-even rate (and EV only if calibrated), gap warning. Always visible on actionable cards in both modes. |
| `confidence-meter` | Word + number + reason ("Medium (62/100): most checks agree, but news data is thin"). Never a bare dial. |
| `glossary-tip` | Wraps any technical term; shows two-sentence definition on hover/focus/tap, with "Learn more" opening Help at that term. |
| `freshness-badge` | Source + timestamp + state (Live delayed / EOD / Stale / Unofficial). Taps open the data source note. |
| `number-context` | Formats every number with currency, unit, sign, arrow, and a plain equivalent (lakh/crore for large INR). |
| `job-progress` | Progress bar with text ("Scanning 42 of 100 stocks…"), estimated time, pause/cancel. |
| `confirm-dialog` | Plain summary of what will happen, what will be lost or changed, Cancel as default focus, explicit confirm label ("Reset practice account"). |
| `empty-state` | `{illustration/icon, title, what_is_missing, next_step}` with a primary action. |
| `error-panel` | `{what_happened, what_to_do, action, diagnostics copy (redacted, Advanced only for details)}`. No stack traces in Beginner mode. |
| `alert-card` | Severity icon + plain sentence + "what you can do" action; no blame, no urgency language. |
| `assistant-panel` | Side drawer (section 12) with grounded answers and citation chips. |
| `tabs` | Used only for closely related views (for example instrument page: Overview · News · Fundamentals · Forecasts · Data). Accessible tablist. |

### 2.4 Number and text formatting
- Money: INR with Indian grouping and the rupee symbol (₹1,00,000); USDT with 2–6 decimals depending on price. Large INR values show the words in parentheses on first use ("₹10,00,000 (10 lakh)").
- Percentages: one decimal for risk and returns; R:R as "2.5 to 1"; R multiples as "+1.4R"; always paired with money on important cards.
- Changes: arrow + word + number ("▲ up ₹12.40 (2.5%)"); never colour alone.
- Dates and times: user's display timezone (default IST) with a clear label; data timestamps always shown next to values; crypto shown in both IST and UTC where day boundaries matter.
- Text: simple English, short sentences (target ≤ 20 words, max 30 in templates), active voice, reading level around grade 7. UI strings live in `web/js/i18n/en.js`; no jargon without a glossary tip (scanned by a test).

---

## 3. Automatic explanation of financial terminology

### 3.1 Principle
No beginner should meet an unexplained finance word. Every technical term is explained **automatically at first appearance on each card or screen** and **on demand at any time**, without leaving the context. Explanations use two short sentences: what it is, and why it matters here. The same glossary powers tooltips, the Help page, the assistant, and error messages.

### 3.2 Glossary registry
- Source: `web/js/i18n/glossary.js` generated from `/api/glossary`; each entry has: `term`, `aliases`, `short_definition` (max 2 sentences, max ~30 words), `example` (with a number where useful), `why_it_matters_here`, `related_terms`, `lesson_slug`, `category` (Basics, Risk, Orders, Measures, Markets, App terms), `plain_alternative` (word to use in "Explain like I'm new" mode), `reviewed_by`, `version`.
- Terms are plain words too: "stop-loss" → "automatic sell if the price falls", "backtest" → "a test on past data", "volume" → "number of shares traded". Every label, metric, chart field, form field, alert, error code, and table column that contains a technical term must map to a glossary entry (test-enforced).
- The glossary has a searchable Help page (section 14) and deep links (`#/help/glossary/stop-loss`). Tooltips show the short definition, the example, and "Learn more".

### 3.3 How terms are explained automatically
1. **First-use marker:** the render helper marks the first use of each glossary term on every card and page with a dotted underline (`.term`). Hovering, focusing, or tapping opens the popover with the definition and example. The second and later uses on the same card are plain.
2. **Template wrapping:** explanation and alert templates wrap terms themselves (prediction spec 11.6 and `glossary.js`). A CI test renders every template and every page's static strings, scans for known jargon that lacks a tooltip, and fails with the missing term list. Unknown jargon found in user-facing strings must either get a glossary entry or be rewritten.
3. **Numbers always carry meaning:** any ratio or label shown with a number includes a plain phrase ("2.5 to 1 — reward is 2.5 times the risk").
4. **"Explain like I'm new" switch** (per card/screen menu): shows the simplest version: glossary terms replaced by `plain_alternative` where the sentence stays accurate ("reward compared with risk" instead of "R:R"), extra one-line examples added, and formulas hidden into "Show the work". It never changes or hides risk numbers, costs, gap warnings, or the disclaimer, and never generates new figures.
5. **Beginner vs Advanced:** Beginner shows the first-use tips and plain wording by default. Advanced shows compact terms but tooltips and glossary links stay. The setting "Always explain terms" defaults ON and can be turned off only in Advanced; even then tooltips stay on hover/focus.
6. **Labels:** every label chip opens its definition on tap and focus (section 3.4).
7. **Accessibility:** popovers are reachable by keyboard (focus opens, `Esc` closes, `Enter` opens the glossary page); screen readers announce the term and definition; the popover does not trap focus.

### 3.4 Built-in explanations for labels and system states
| Label / state | Two-sentence explanation shown | What it means for you |
|---|---|---|
| **BUY** | "The checks lean positive and the risk fits the plan." "You may start a small position near the entry zone if the trigger is met." | Optional idea; practice it first |
| **BUY MORE** | "You already hold this and the idea still looks good." "Adding is allowed only in small size, if the price is above your average cost and limits allow." | Adds only to a winning plan, never to a loser |
| **HOLD** | "Keep what you have and keep the stop and targets." "No new buy and no exit is needed now." | Nothing to do; check the review conditions |
| **PARTIAL SELL** | "The picture has weakened, so the plan is to sell part of the position." "The default is half, and the stop moves to protect the rest." | Reduces risk while keeping some upside |
| **SELL** | "This position should be closed now." "A stop hit, a red flag, or a negative outlook caused this call." | Protect capital; review calmly |
| **WATCHLIST** | "This is interesting, but the entry conditions are not ready." "Wait for the trigger (or for a red flag to clear) before buying." | Follow it, do not buy yet |
| **IGNORE** | "This instrument is not suitable for the App's plan right now." "It may be too illiquid, too new, or have a clearly negative outlook." | Skip; the reason is shown |
| **NO TRADE** | "Nothing is wrong with the instrument." "The conditions are just not good enough now: neutral signals, weak reward, or a limit reached." | Do nothing today |
| **DATA_STALE** | "The price data is older than the freshness rule." "The App will not give a buy or sell view until fresher data arrives." | Refresh data |
| **INSUFFICIENT_DATA** | "There is not enough price history to judge this instrument safely." | Try again later or pick another |
| **DATA_UNAVAILABLE** | "The App has no data for this instrument from the enabled sources." | Check Data Health or download data |

### 3.5 Core metrics explained in plain words (full list in Help → Glossary)
| Term | Short definition used everywhere | Example line |
|---|---|---|
| Stop-loss (stop) | An automatic sell level that limits loss if the price falls. It can slip in a gap. | "Stop ₹470: if hit, you lose about ₹518, or 0.5% of your practice money." |
| Target (T1, T2) | A price where the plan takes profit (T1 = first part, T2 = main exit). | "T1 ₹545: sell half and move the stop to your buy price." |
| R | One unit of risk: the money you lose if the stop is hit. | "A +2R trade gains twice what a stopped trade loses." |
| R:R (reward-to-risk) | How much the plan could gain compared with what it could lose. | "Reward is 2.5 times the risk, before costs." |
| Break-even win rate | The share of trades that must win just to cover costs. | "You need to be right more than 31 times out of 100 to break even." |
| Probability (estimated chance) | A chance of reaching the target before the stop, shown only when the App has enough past results to calibrate it. | "Shown only if calibrated; otherwise the App says it cannot estimate this yet." |
| Expected value (EV) | Average gain or loss per trade if the estimated chance is right. | "Shown only next to a calibrated chance; never used to size a trade." |
| Confidence | How strongly the checks agree (not a chance of profit). | "Medium (62/100): most checks agree, but news is thin." |
| Position size | How many shares or coins the plan suggests, based on your risk budget and stop. | "12 shares ≈ ₹5,985, about 6% of your practice money." |
| Open risk | The total you could lose if every stop hit at its price (gaps can make it more). | "Open risk ₹1,120 = 1.1% of your money; the limit is 6%." |
| Exposure | How much of your money is invested in a position, sector, or asset class. | "Crypto is 8% of your money; the limit is 25%." |
| Drawdown | The fall from the highest account value to the lowest point after it. | "A 10% fall on ₹1,00,000 is ₹10,000." |
| Volatility (ATR) | How much a price normally moves in a day. | "Usually moves about ₹14 a day (2.8%); the stop is about two days away." |
| Gap | When a price opens far from the last close, so a stop cannot fill at its price. | "A bad gap could turn a ₹520 loss into about ₹820." |
| Slippage | Getting a slightly worse price than expected. | "Estimated at 0.05% per side for stocks." |
| Costs | Brokerage, taxes, and fees for buying and selling. | "About ₹42 round trip on an ₹8,000 trade, including slippage." |
| Sharpe / Sortino / Calmar | Return compared with how bumpy or deep the falls were. | "Shown only with enough data, with a plain sentence." |
| Win rate | Share of closed trades that made money after costs. | "5 of 12 trades won; that is too few to judge skill." |
| Profit factor | Total profit divided by total loss. | "Profit factor 1.8: gains were 1.8 times losses." |
| Expectancy | Average gain or loss per trade, often in R. | "Expectancy +0.2R per trade." |
| Benchmark | Something simple you could have held instead, such as the NIFTY 50. | "The index returned 9.1% over the same period." |
| Paper trading | Practice buying and selling with virtual money and simulated fills. | "PRACTICE — no real money." |
| Replay | Watching a past period unfold one bar at a time without seeing the future. | "This is the past. It does not predict the future." |
| Backtest | Testing rules on past data to see how they would have behaved. | "Results usually look better than live results." |

- Definitions are reviewed by a human before release; each has a `reviewed_by` field. Wording rules from the prediction spec 11.2–11.3 (no guarantees, no hype, no jargon without a definition) apply to all glossary text.
- Every chart, metric tooltip, and report table header uses the same glossary entry; no parallel definitions.

### 3.6 Acceptance criteria
- AC-UI-TR-01: Every known jargon term in every rendered template, page, error, and alert has a glossary tip or a plain rewrite; the scan test fails on a planted unexplained term.
- AC-UI-TR-02: First use of each term on a card or page has the dotted marker; second use does not; keyboard focus opens the popover and `Esc` closes it.
- AC-UI-TR-03: Every label chip shows its two-sentence definition on tap and focus, and colour is never the only difference.
- AC-UI-TR-04: "Explain like I'm new" changes wording only: all risk numbers, costs, gap warnings, break-even rate, and the disclaimer remain identical and visible.
- AC-UI-TR-05: "Always explain terms" off (Advanced) keeps hover/focus tooltips on; Beginner mode shows first-use tips.
- AC-UI-TR-06: Every glossary entry has at most two sentences in `short_definition`, a plain alternative, an example, and a reviewer; the test checks lengths and fields.
- AC-UI-TR-07: Tooltips and assistant answers use the same glossary source; updating a term updates both and shows the version.

---

## 4. Financial onboarding and the user's money profile

### 4.1 Flow and rules
- A guided wizard on first run, in plain cards, with a progress bar (step X of 11), Back/Save and exit, and "Skip to demo mode" on data steps. The wizard is resumable if the App closes. Estimated time: under 15 minutes including starter data on normal broadband.
- Each money question explains **why the App asks** and **how the answer is used**. The App never connects to a bank, never asks for account numbers, and makes no judgement about the user. All answers can be changed later in Settings; changes create a new profile version and never rewrite past recommendations.
- Financial onboarding collects: available cash, protected savings, goals, investment horizon, risk tolerance, maximum acceptable loss, market preferences, practice money. Practice money and data downloads are separate steps.

### 4.2 Step-by-step
**Step 1 — Welcome and honest promise.** What the App does (learn markets, scan ideas, practise, test predictions) and what it cannot do (no guaranteed profits, not SEBI-registered investment advice, data can be delayed, models can be wrong). Checkbox: "I understand this is a learning tool, not investment advice." Required to continue.

**Step 2 — Markets in two minutes.** Two cards with everyday examples ("A stock is a small share of a company"; "Crypto is a digital asset that trades all day and moves fast"). Three optional unscored check questions. A "I know this already" skip.

**Step 3 — Your money: available cash and protected savings.**
- **Available cash** ("money you could invest without changing your daily life or plans"): entered as an optional real-life reference amount in INR (and USDT if crypto is chosen). Used only to show suggestions and money examples; it is not linked to any account.
- **Protected savings** ("money you keep safe: emergency fund, rent, school fees, savings you do not want to risk"): stored separately and **never used for sizing, risk limits, or "available to invest" numbers**. Shown only in the separate net-worth view and as a reminder.
- Plain definitions and examples appear on the same screen. A short guidance note says many people keep 3–6 months of expenses in protected savings first; it is general education, not advice, and the App does not verify it. The user can enter "₹0 available" and still use practice mode.
- A summary line confirms: "The App will only use ₹X of available cash for examples. Your ₹Y protected savings are never used for trades or risk."

**Step 4 — Financial goals.** Pick one or more (Emergency fund, Home, Education, Retirement, Travel, Big purchase, Learn investing, Other). For each: name, target amount, target date, priority (High/Medium/Low), optional monthly saving. Goals are planning notes, not advice, and nothing is auto-invested or auto-withdrawn. A goal card tracks progress only from money the user marks as saved for it; practice goals track virtual money separately. The nearest dated goal suggests an investment horizon (with an explanation).

**Step 5 — Investment horizon.** Choose: Short (under 1 year), Swing (weeks to months), Medium (1–3 years), Long (3+ years). Explain with money examples and what changes: Short → the App mainly shows watchlists and learning, not fresh BUY ideas; Swing/Medium → default scan horizons from Settings (stocks: Swing 10 trading days, Medium 40 trading days; crypto: Short 5 days, Medium 14 days, Long 45 days); Long → longer context and fewer signals. If a large goal is due within a year, the App suggests keeping that money out of investing and warns if the user picks short-term trading for it.

**Step 6 — Risk tolerance.** Three short questions, not graded: (a) "Your ₹1,00,000 falls to ₹80,000 in a month. What would you do?" — sell all / hold and wait / buy more; (b) experience (new / some trades / experienced); (c) comfort with prices moving every day (low / medium / high). Result shown as a plain band: **Low**, **Medium**, or **High**, with what it means (how the App sets default risk per trade, drawdown warnings, and crypto limits). The user can see and adjust the derived defaults later; "sell all" keeps risk per trade at or below 0.5%.

**Step 7 — Maximum acceptable loss.** Two separate limits with money examples on the user's capital and practice capital:
- **Per-trade loss limit:** default 0.5% (range 0.1%–2.0% in Beginner mode). Shown as money: "On ₹1,00,000, 0.5% is ₹500." Explain: "This is the most a stopped trade should lose at the stop price. A gap can make the loss bigger."
- **Portfolio loss limit (maximum drawdown you accept):** choices 5%, 10% (default), 15%, 20%, 30%, shown as money ("10% is ₹10,000 on ₹1,00,000"). Explain exactly what happens at 5% (risk halved for new ideas), at the user's limit (new BUY ideas paused), and at 1.5× the limit (hard pause, explicit resume). "The App never auto-sells existing positions because of drawdown."

**Step 8 — Market preferences.** Choose what to follow: Indian stocks (NSE/BSE), crypto (CoinDCX pairs), both, or neither (watch-only learning). Choose sectors to avoid (chip list from stored industry data: for example tobacco, gambling, alcohol; optional; excluded instruments get `NOT_ALLOWED_MARKET` or are filtered from scans with a visible note). Default safety filters on: exclude low-liquidity and penny stocks, no leveraged tokens or stablecoins. Crypto note with plain facts (trades 24/7, higher volatility, 30% flat tax on gains and 1% TDS under current Indian rules; verify current rates). Each choice shows which screen it changes.

**Step 9 — Practice money.** Default **INR 1,00,000** and **1,000 USDT** in separate practice accounts ("PRACTICE — no real money"). Editable; explain simulated fills, costs, and slippage. Can be changed or reset later with history kept.

**Step 10 — Data and downloads.** Plain explanation of free data sources: NSE end-of-day files (official), CoinDCX public data, publisher and exchange news, optional unofficial fallback; EOD data is not live; no API keys needed. Choose a starter download (Beginner universe ≈ 100 stocks or a larger set, 5 years of daily data where available, default crypto pairs, benchmark index, fundamentals where filed, news). Show disk and time estimate and a progress bar; or "Skip — use sample data (Demo Mode)" with the DEMO banner.

**Step 11 — Optional extras, tour, and finish.** Optional cards: local model download (Kronos sizes and licence shown; not needed), optional keyed data sources (skip). Then a 4-stop guided tour using sample or downloaded data: Dashboard → one recommendation card → "Why?" explanation → practice ticket preview. Finish screen: "Your plan at a glance" with every choice in plain words and Edit buttons, plus the stored disclaimer acceptance (timestamp, version).

### 4.3 Computed summary and gentle mismatch warnings
The finish screen and Settings show a plain "Your plan" card: available cash (reference), protected savings (not used), goals with horizon suggestion, risk band, per-trade limit in money, portfolio loss limit in money, markets and excluded sectors, practice money. Rule-based gentle warnings (never blocking, never scolding):
- Short horizon plus an aggressive per-trade risk or crypto allowed → "Short-term money and higher risk can clash. Consider a smaller risk per trade."
- Per-trade risk above 1% while risk tolerance is Low → highlight the default and suggest 0.5%.
- Crypto chosen while risk tolerance is Low → note the 25% crypto cap and the wider stop rules.
- Goals within 12 months treated as investing money → remind that the App does not know the user's full finances.

### 4.4 Profile changes and versioning
- Every change creates a new `risk_profile_versions` row with time and reason; scans and recommendations snapshot the profile used; old records keep old settings.
- Changing anything that affects recommendations (risk limits, horizon, markets, sectors) shows a confirmation summarizing the effect ("New ideas will use 0.25% risk per trade from the next scan. Old recommendations stay as recorded.") and Cancel is the default.
- Financial data stays local. Backups include profile by default; keys never.

### 4.5 Acceptance criteria
- AC-UI-ON-01: The wizard runs without any key, saves progress across restarts, and completes under 15 minutes including starter data on reference broadband.
- AC-UI-ON-02: Available cash and protected savings are separate fields; protected savings never appear in any sizing, limits, or "available to invest" number (test with a large protected amount and zero available cash).
- AC-UI-ON-03: Goals drive a horizon suggestion and are shown as planning notes with "not advice"; no auto-invest or auto-withdraw exists.
- AC-UI-ON-04: Choosing "sell all" in the risk question keeps risk per trade ≤ 0.5% and shows a volatility note.
- AC-UI-ON-05: Per-trade limit displays in money on the user's and practice capital; choosing 5% per trade in Beginner mode is rejected with the range explained.
- AC-UI-ON-06: Portfolio loss limit shows the exact 5% / limit / 1.5× behaviors and states that drawdown controls never auto-sell existing positions.
- AC-UI-ON-07: Excluded sectors and disabled markets are not offered as BUY in later scans; the reason is visible.
- AC-UI-ON-08: "Skip to demo" opens the App with the DEMO banner; every screen works on bundled sample data.
- AC-UI-ON-09: The finish summary lists every stored choice; editing a recommendation-affecting setting shows the confirmation and Cancel changes nothing; old recommendations keep their snapshots.
- AC-UI-ON-10: Disclaimer acceptance is stored with timestamp and version and shown in About and on every recommendation footer.
- AC-UI-ON-11: Starting with no downloaded data and no keys still completes onboarding and reaches a working demo dashboard (AC-14.1-02).

---

## 5. Main dashboard (Home)

### 5.1 Purpose
The dashboard answers one question: **"What needs my attention today, and what can I safely ignore?"** It is a short daily brief in plain words first, numbers second, with one primary action: **Scan markets** (or "Run today's scan" when data is fresh).

### 5.2 Layout (top to bottom)
1. **Greeting and market brief** (one or two sentences, generated from stored state only): example "Markets closed at 3:30 PM IST. Data is up to date. Two watchlist items reached their triggers. No new BUY ideas passed all checks today." Covers stock market status, crypto status (always open), data freshness for both, and last scan time.
2. **Primary action band:** big calm button "Scan markets" with the universe and expected time ("Beginner list: 100 stocks + 12 crypto pairs, about 2 minutes"). While running: progress bar with text and Cancel. If the scan is not due, the band shows "Last scan: today 4:05 PM IST — results are up to date" and a secondary "Scan again".
3. **Top practice ideas:** up to 5 actionable cards (BUY or BUY MORE) sorted by the risk-spec ranking, each showing label chip, one-line reason, risk in money, reward vs risk, data time, and disclaimer. Below: "Practice this trade" and "Why?". If none: the **"Why no BUY today"** card explaining the main reasons in plain words (for example "Most scores were neutral. Two ideas had small reward compared with risk. One was too volatile.") with a link to the full scan summary.
4. **Watchlist activity:** triggers hit, invalidation reached, or new WATCHLIST items today; one line each; link to Watchlist.
5. **Practice portfolio snapshot:** total value, today's change (money and %), unrealised P&L, open risk as money and % of the limit, cash available. If a drawdown control is active, a calm banner explains it ("New ideas are paused because your practice account is 10.2% below its peak"). Link to Portfolio.
6. **Your goals:** progress cards for dated goals the user chose to track (saved amount vs target, dates); no projections shown as promises; practice goals clearly marked virtual.
7. **Alerts and jobs:** active alerts with severity icon and plain sentence; running jobs (download, scan, backtest, evaluation) with progress.
8. **Assistant nudge:** a single suggested question based on today's data (for example "Ask: Why are there no BUY ideas today?") opening the assistant panel.
9. **Learn:** one rotating plain-language lesson card ("What does a stop-loss really do?") and "How the App decides" diagram link.

### 5.3 States
- **No scan yet:** brief says "No scan yet", shows "Download starter data" or "Scan markets" and a sample recommendation card labelled "Sample — not from your data".
- **Stale/offline:** banner + brief says data is old and no buy/sell view is shown; cached information remains readable.
- **Empty/quiet day:** explained, never blank; "Nothing to do today is a normal result."
- **Demo mode:** an explicit DEMO banner and all cards labelled with the sample-data tag.

### 5.4 Acceptance criteria
- AC-UI-DB-01: Dashboard leads with a plain-language brief built only from stored state; numbers match the source records.
- AC-UI-DB-02: At most 5 practice ideas are shown with label, reason, risk in money, reward vs risk, timestamp, and disclaimer; tapping the card opens the recommendation.
- AC-UI-DB-03: A scan with zero actionable ideas shows the "Why no BUY today" card with reasons and a link, never an empty list (AC-14-03).
- AC-UI-DB-04: Watchlist triggers, alerts, active drawdown control, and running jobs appear with plain sentences and working links.
- AC-UI-DB-05: A fresh install with no data shows the starter path and never fake numbers; demo data is always labelled.
- AC-UI-DB-06: The "Scan markets" button runs a real scan job, shows progress, can be cancelled, and refreshes the dashboard on completion without a page reload.
- AC-UI-DB-07: The dashboard's open risk, cash, and portfolio values equal the Portfolio and risk API values for the same timestamp.

---

## 6. Market scanner and instrument page

### 6.1 Scan & Markets page
One page with two connected views: **Run a scan** and **Browse markets**. The scanner is not a trading terminal; it is "ask the App to look for setups and explain what it found".

**Scan panel:**
- Universe choices in plain words: Beginner list (≈100 liquid stocks), My watchlist + holdings, Full downloaded list, Crypto pairs (stored), or Custom (filter by sector, market, label). Show counts and estimated time before running.
- Horizon selector (default from profile): "Next few days (5 sessions)" / "About a month (20 sessions)" for stocks; "7 days" / "30 days" for crypto, with plain explanations.
- "Run scan" (background job, progress, cancel, resumable). After completion: summary chips with counts per label (BUY 2, WATCHLIST 9, NO TRADE 84, IGNORE 5, system states 4) and a one-paragraph plain summary. Partial failures are listed ("3 stocks failed: data temporarily unavailable") and the scan is marked PARTIAL.
- Scan history list: date, universe, horizon, counts, duration, status, link to results.

**Results view:**
- Rows sorted by the risk-spec ranking (actionable first) with columns: instrument (name + symbol), label chip, confidence (word + number), close price with time, risk in money (for actionable), R:R, one-line reason, freshness badge, watchlist star. Every column has a plain tooltip from the glossary; table view is accessible and keyboard-navigable.
- Filters: market, sector, label, confidence band, setup tag, "actionable only", "watchlist only", freshness, search. Saved filters are not needed in v1.
- Group by label toggle; "Explain this list" sentence at top ("Today the App found 2 ideas it would practise, 9 setups still forming, and nothing suitable among the rest.").
- Row click opens the instrument page. Export CSV (local) of the visible table.
- Empty state: "No instruments match these filters" with a Clear filters button.

**Browse markets view:**
- Search and filter all stored instruments (stocks and crypto), with latest price and time, day change (arrow + text), current label, freshness, watchlist star, and (for stocks) sector. Sortable columns; pagination/virtualized list for thousands of rows; keyboard accessible.
- Instrument quick peek on hover/focus: price, label, one-line reason, "Open".

### 6.2 Instrument page
Tabs: **Overview · News · Fundamentals (stocks) · Forecasts · Data**. Header: name, symbol, exchange, market, price with timestamp and source badge, day change, label chip, watchlist star, "Practice this trade" (when actionable), "Ask about this".

- **Overview:** the recommendation card and risk box (section 7); price chart with calm defaults (candles, volume, optional moving averages and support/resistance; recommendation and corporate-action markers); timeframe selector with data-availability labels (daily official; intraday limited/unofficial clearly marked); "Your practice position" card if held (units, average cost, value, unrealised P&L, stop and target distance, plan status); quick facts (sector, market cap category if available, listing date, liquidity)
- **Why this view** panel: top 3–5 reasons with numbers, the strongest opposing point, what could go wrong (gap warning), what would change the view, data note, disclaimer.
- **News:** matched headlines with publisher, publish time, sentiment chip (word + icon), link to original; a plain note that news may be limited; "Why this matters" on first use. No full article text.
- **Fundamentals (stocks):** latest filing snapshot in plain groups (sales, profit, debt, cash flow) with period, filing time, standalone/consolidated, source link; a clear coverage badge ("Last filing: 62 days ago — fresh" or "No recent filing — this part of the score is reduced"). Charts show history with filing dates.
- **Forecasts:** model forecasts with uncertainty ranges, sample count, model version, latest scoreboard link, and plain wording ("The model leans slightly positive; on recent data it was right about half the time; it is one input."). No forecast shown when the model is unavailable; reason shown.
- **Data:** data quality score and flags, sources, gaps, quarantine notes, refresh button.

### 6.3 Acceptance criteria
- AC-UI-SC-01: Scan panel shows universe count and time estimate; running shows progress and cancel; completion refreshes results and renders the per-label summary.
- AC-UI-SC-02: Results table sorts actionable first by the ranking, shows all listed columns, and every column has a glossary tooltip; keyboard navigation works.
- AC-UI-SC-03: Filters combine correctly; "no matches" shows a clear empty state with Clear filters.
- AC-UI-SC-04: Partial scan failures are listed by instrument with a plain reason; the scan is marked PARTIAL.
- AC-UI-SC-05: Browse markets handles 2,000+ instruments within 200 ms for filtering on fixture data.
- AC-UI-SC-06: Instrument page shows every tab; missing news, fundamentals, or forecasts show an honest coverage message, never placeholder numbers.
- AC-UI-SC-07: Intraday data with limited or unofficial history is visibly labelled with its range and source.
- AC-UI-SC-08: CSV export of the visible table matches the screen rows and includes data timestamps.

---

## 7. Recommendations

### 7.1 Recommendation card (the most important component)
Collapsed face, in this order:
1. Instrument name + label chip + confidence (word + number with reason).
2. **One-sentence verdict in plain words** (from the stored explanation, not re-written by the UI).
3. A compact numbers row: entry zone/trigger, stop, targets, reward vs risk, suggested size in money, max loss at stop including costs, estimated costs, break-even win rate (and EV only if calibrated probability exists).
4. Gap warning line with the estimated gap-stress loss.
5. Data timestamp and source badge; "Educational only — not investment advice" footer.
6. Actions: **Practice this trade** (BUY/BUY MORE only), **Add to watchlist**, **Ask about this**, **Why?** (expands the full explanation).

Expanded ("Why?"): the stored beginner-friendly explanation verbatim (prediction spec 11.1 sections: what this means, supporting reasons, numbers in money, what could go wrong, what would change this view, where numbers come from, honest note), plus the "Explain like I'm new" switch and a link to "Show the work".

### 7.2 Recommendations list page
- Filters: label (chips with counts), market, horizon, confidence band, date range, actionable only; sort newest first by default.
- Grouped summary header: "2 BUY, 1 BUY MORE, 9 WATCHLIST, 1 HOLD, 120 NO TRADE, 5 IGNORE". Each count chip filters the list.
- Cards in compact form; clicking opens the recommendation detail.
- Empty state: "No recommendations match these filters" or "No scan results yet — run a scan".
- "Why no BUY today" summary appears at top when actionable count is zero.

### 7.3 Recommendation detail page
- **Verdict header:** label, sub-flags, urgency for exits ("SELL now — the stop was hit"), instrument link, created time, validity window, status (ACTIVE / TRIGGERED / EXPIRED / SUPERSEDED) with plain meaning.
- **Explanation (verbatim)** and the numbers block from the stored record: entry and trigger, stop with method in plain words ("below recent support, 2 ATR away"), T1 and T2, R:R gross and after costs, R in money, position size and limits applied, costs breakdown, break-even win rate, probability or "cannot estimate yet" with reason, EV or "not shown because no calibrated chance", gap stats and stress, stress tests (2× costs, all stops hit).
- **Evidence:** module-by-module plain lines (price trend, company numbers, news mood, computer forecasts, overall market) with score words and small numbers, each with glossary tips; opposing evidence styled the same as supporting evidence, never hidden.
- **Lifecycle timeline:** created → triggered → target/stop/invalidation/supersede → outcome (WIN/LOSS/NEUTRAL/VOID) with date and reasons; links to the outcome record and paper trade if practised.
- **Show the work (Advanced or expandable):** raw scores, weights, reason codes, rule id, snapshot hash, data version, formula versions, model versions, all copied from the record.
- **Actions:** Practice this trade; Add to watchlist; Ask about this; for held positions: "Practice sell"/"Practice partial sell" prefilled per plan; "Open in Replay" (if data exists for that date).

### 7.4 Presenting every label honestly
- **BUY / BUY MORE:** full card with plan, risk, and action. BUY MORE shows owned units, average cost, allowed add units, combined risk, and "the App never adds to a losing position".
- **HOLD:** compact card: "Nothing to do now", current stop/targets, what would change the view, review date. No practice buy button.
- **WATCHLIST:** shows the exact trigger and price zone, "not a buy now" sentence, what would cancel the idea, expiry date. Button: Add to watchlist (or Already on watchlist).
- **IGNORE:** shows which rule failed in plain words ("too little daily trading to buy or sell safely") and whether/when it is re-checked. No action button.
- **NO TRADE:** shows what would change it ("the checks give no clear edge today").
- **System states:** show the missing or stale data, age, and a Refresh/Download action.
- **Exits (SELL / PARTIAL SELL):** urgency badge HIGH for risk overrides; the deciding reason first ("Your stop at ₹470 was hit on 28 Feb"); the money outcome; calm no-shame wording; the practice exit action prefilled.

### 7.5 Acceptance criteria
- AC-UI-RC-01: Every card face shows label, confidence words, verdict sentence, entry/stop/targets, size in money, max loss with costs, break-even rate, gap warning, timestamp, and the disclaimer without opening a menu.
- AC-UI-RC-02: Within one click from the card, a beginner can read plain explanations of the label, confidence, stop, target, and size in money (AC-14-01).
- AC-UI-RC-03: Probability and EV appear only when a calibrated probability exists; otherwise the card shows the break-even win rate and the "cannot estimate yet" reason, with no number.
- AC-UI-RC-04: Opposing or risk evidence is shown with the same prominence as supporting evidence; a test with only-positive evidence confirms the risk section is rendered from record fields.
- AC-UI-RC-05: HOLD, WATCHLIST, IGNORE, NO TRADE, and system states never show a Practice buy button; WATCHLIST shows trigger, cancel condition, and expiry.
- AC-UI-RC-06: The explanation text is shown verbatim from the stored record; "Explain like I'm new" changes only template wording and keeps all numbers.
- AC-UI-RC-07: Lifecycle timeline matches stored events; outcome appears only after evaluation; VOID shows its reason.
- AC-UI-RC-08: "Show the work" exposes scores, reason codes, rule id, snapshot hash, and versions; no value differs from the record.
- AC-UI-RC-09: SELL with HIGH urgency shows the deciding risk override first and the calm after-loss wording; no blame or hype words appear (banned-word scan).
- AC-UI-RC-10: BUY MORE card shows owned units, average cost, allowed add units, and combined risk; no card offers adds below average cost.

---

## 8. Portfolio

### 8.1 Purpose and layout
The Portfolio page shows the practice account (and an optional separate view for manually entered real holdings). It answers: "What do I own, what is at risk, and how is it doing?"

- **Header:** account switcher (PRACTICE badge; currency shown; "Reset or add practice cash" in a menu), total value, day change, total return (deposit-adjusted) with a plain sentence, realised vs unrealised P&L split, cash available vs reserved, and a "Compare with benchmark" chip.
- **Money at risk strip:** open risk in money and % of the 6% limit, single-name largest exposure vs 20%/10% caps, sector largest vs 30%, crypto share vs 25%, positions count vs 10, drawdown from peak with the user's limit and current control state (calm text, not alarming colour).
- **Holdings list:** position cards or table rows with instrument, units, average cost, current price + time, value, weight, unrealised P&L (money, %, arrow + text), R multiple if linked, stop and distance, targets and distance, linked idea label and date, plan automation status ("Auto-plan on: exits follow the plan" / "Alerts only: you decide"), and actions (Practice sell, Practice add, Set stop, Journal).
- **Allocation view:** simple bars by position, sector, and asset class (stocks/crypto), with limit markers and plain labels ("Crypto: 8% of your money — limit 25%").
- **Growth chart:** equity value over time vs benchmark and the drawdown curve underneath; toggle to table view; gaps flagged.
- **Practice performance summary:** link to the full report on the Performance page (section 11); no duplicate metric calculations on this page.
- **Optional real holdings view:** the user can manually enter holdings (name, units, buy price, date) for a personal snapshot. It is clearly labelled "Manual — not linked to any broker", never mixes with practice money or limits, and is excluded from paper trading and the assistant's actionable answers unless asked explicitly.
- **Protected savings:** never shown as part of the portfolio or available cash. It appears only in the separate net-worth view (Settings → Money or a net-worth link) with the note "Not used for any trade or risk calculation".

### 8.2 Held-position actions
- "Practice sell" prefills all units; "Practice partial sell" prefills the plan fraction; "Add" opens a BUY MORE ticket only when an active BUY MORE label and limits allow it, otherwise the button is disabled with the reason.
- Changing the working stop opens a confirmation: tightening allowed; loosening shows a strong warning, requires Advanced mode and confirmation, and is audited.
- "Why hold?" opens the latest linked recommendation explanation.

### 8.3 Empty and warning states
- No positions: "You do not own anything yet. Practice ideas on the Dashboard show how a trade would work with virtual money." Button to Dashboard ideas; practice cash remains visible.
- Limit breach or drawdown control: calm banner describing the state, the threshold, and what the App changed (for example risk halved, new ideas paused); "existing positions keep their stops".
- Stale data: positions show last valid price with a stale badge; valuation notes the time.

### 8.4 Acceptance criteria
- AC-UI-PF-01: Every position shows units, average cost, value, unrealised P&L, stop distance, targets, linked idea, and plan status; values match the paper API.
- AC-UI-PF-02: Money-at-risk strip shows open risk, largest single-name, sector, crypto share, position count, and drawdown against limits with limit markers.
- AC-UI-PF-03: Sector/crypto/single-name limits use the profile's current caps and show the limit number; values match the risk service.
- AC-UI-PF-04: "Add" is disabled with a plain reason unless a BUY MORE label and add rules allow it.
- AC-UI-PF-05: Loosening a stop is blocked in Beginner mode and requires confirmation and audit in Advanced; tightening is one confirmation.
- AC-UI-PF-06: Real holdings and protected savings never enter practice valuation, limits, or available cash (fixture with large values passes).
- AC-UI-PF-07: Empty portfolio shows the explained empty state; drawdown banners state the control, threshold, and that existing positions are not auto-sold.
- AC-UI-PF-08: Growth chart has a table alternative and matches the valuation snapshots; missing days appear as flagged gaps.

---

## 9. Watchlist

- **What it is:** the user's own short list of instruments to follow, with the App's current view and alerts. It is not a buy list by itself.
- **Adding:** from a recommendation card, instrument page, scan row, or search ("Add to watchlist"); quick-add from the Watchlist page with a search box showing the label preview before adding.
- **Watchlist page layout:** grouped by market (Indian stocks, crypto) or by status (Triggered, Ready to watch, Not suitable, Waiting for data). Each row/card shows name, price + time, label chip, one-line reason, **trigger or condition to watch with distance**, invalidation/cancel level, expiry/review date, freshness badge, and a note field ("my note").
- **WATCHLIST items** show the trigger condition in plain words: "Buy only if the daily close is above ₹1,200 with strong volume. This is not a buy now." A trigger hit creates an in-app alert and moves the item to "Triggered — waiting for confirmation", never an automatic buy.
- **Other labels in the watchlist:** BUY ideas show as "Idea ready" with a link to the card; IGNORE/NO TRADE items show why they are not suitable and a "Recheck on" date when the App will look again; system states show the data issue.
- **Alerts:** in-app alert center and row badges for trigger hit, invalidation hit, new BUY/BUY MORE on a watched item, stop/target reached on a watched holding, and expiry. No emails, SMS, or push notifications in v1; nothing that provokes a trade. Each alert says what happened and what the user may do.
- **Notes:** free-text per item (saved with time). Notes are for learning, never used by engines.
- **Empty state:** "Your watchlist is empty. Add ideas from the scanner, or add a stock or coin you want to follow." Show 3 sample suggestions from the latest scan with their labels.
- **Export:** CSV of the watchlist with labels and timestamps.

Acceptance:
- AC-UI-WL-01: An item can be added from card, instrument page, scan row, and page search; duplicates are prevented with a clear message.
- AC-UI-WL-02: Each WATCHLIST row shows the exact trigger, cancel condition, expiry, and the sentence "not a buy now"; trigger hits create an alert and never an order.
- AC-UI-WL-03: Notes save with timestamp and never change any score or label.
- AC-UI-WL-04: Empty state shows the explanation and suggestions from the latest scan; unstable data shows the system state.
- AC-UI-WL-05: Alerts appear only inside the App with plain sentences; no notification or email is sent.
- AC-UI-WL-06: Watchlist CSV export matches the visible rows, including data timestamps.

---

## 10. Paper trading interface

### 10.1 Accounts and header
- Persistent badge **"PRACTICE — no real money"** on every paper screen and export.
- Account switcher showing name, currency, and cash available (for example "Learning · INR · ₹84,250 free"); actions in a menu: Add practice cash, Withdraw practice cash, New account, Reset account (typed confirmation; old account archived).
- Market status and data timestamp for the instrument class; a plain line when the stock market is closed: "Orders wait for the next market open. Crypto trades 24/7, using daily bars unless you chose a shorter timeframe."

### 10.2 The order ticket (two-step flow)
**Step 1 — Ticket.** Side in plain words (Buy / Sell), instrument search with market status and data time, order type cards with one-line explanations:
- "Buy at market price (fills at the next available price)"
- "Buy only at my price or lower (limit)"
- "Sell automatically if the price falls to (stop-loss)"
- "Sell automatically if the price rises to (target)"
- "Practice a full plan (entry + stop + targets)" (bracket)
- "Trailing stop (moves up as price rises, never down)" behind a "Learn more" (off by default).

Quantity field shows allowed step, estimated cost, and a "Use the plan's size" button prefilled from the linked recommendation. Live cost preview box updates as the user types: estimated price with slippage, gross value, each cost component, total costs, reservation from cash, max loss at stop, % of practice money risked, gap warning, resulting cash. Validity in plain words. "Follow the plan automatically" checkbox with explanation and its default state (checked for recommendation trades, unchecked for manual; prediction spec CN-PT-01 / paper spec 6.2). If the user edits anything that raises risk above limits, an inline warning in plain words with the suggested valid size.

**Step 2 — Preview and confirm.** A read-only summary card: "You are practising a buy of 12 shares at about ₹498. This uses ₹5,980 of your ₹1,00,000 practice money. If the stop at ₹470 is reached, you could lose about ₹388 including costs (0.4%). Buying and selling would cost about ₹31. A gap could make the loss bigger." Lists every limit check as pass or with the reduction reason. Buttons: **"Place practice order"** and "Edit". The confirm button is never styled as a real-trade button; the word "practice" is always present.

### 10.3 Orders, positions, and history
- **Orders tab:** pending, filled, cancelled, rejected, expired with plain status chips and timestamps; pending orders show what they are waiting for ("Waiting for the next market open on 28 Feb" or "Waiting for price to reach ₹470"). Cancel and Modify (cancel-replace) available while pending; a plain message explains why Modify is not available after a fill.
- **Positions tab:** cards as in Portfolio with plan status, stop/target distances, and one-click "Sell" (practice) or "Partial sell" (plan fraction).
- **History tab:** trade list with entry/exit averages, legs, costs, net P&L, R multiple, holding period, exit reason, linked idea, and journal link; filters (instrument, date, win/loss, exit reason, label, auto vs manual); trade detail view (cost breakdown, leg table, saved explanations, chart with fills).
- **Cash ledger tab:** every deposit, withdrawal, buy, sell, fee, tax (TDS), dividend, corporate action, with running balance; CSV export.
- **Journal:** per trade fields prefilled from the recommendation (why I entered, what I expect, plan if it falls, notes, confidence 1–5); editable with revision history.

### 10.4 Alerts and automation in the UI
- Alerts appear in-app and on the position: STOP_HIT ("Your practice stop sold 12 shares at ₹469.77"), STOP_BREACHED ("The stop level was crossed on 2 Mar, but auto-plan is off. You can practice-sell now."), T1_REACHED ("First target hit. The plan says sell half and move the stop to ₹500."), SELL_SUGGESTED, LIMIT_BREACH, DRAWDOWN_WARNING, DATA_STALE.
- Automatic actions always appear as a clear record in the trade history with a plain sentence of what the plan did and why; nothing happens silently.
- "Compare with the App" card links to the Performance page simulation; explanations of differences are plain (skipped signals, manual exits, different size).

### 10.5 Acceptance criteria
- AC-UI-PT-01: Every paper screen and export shows the practice badge; no label suggests real trading (static text test).
- AC-UI-PT-02: The ticket uses plain-language type cards; selecting each type shows its required fields and validity in plain words.
- AC-UI-PT-03: Cost preview updates live from the same engine and equals the preview step and the final fill estimates for the same bar and preset.
- AC-UI-PT-04: Preview step shows value, costs, max loss, risk %, gap warning, and limit results; confirm button text contains "practice"; Cancel returns to the ticket with values intact.
- AC-UI-PT-05: Editing quantity or stop above a limit shows an inline warning and the suggested valid size; the order is blocked unless a valid size is chosen (or an audited Advanced override is confirmed).
- AC-UI-PT-06: Pending order rows explain what they wait for; cancel and modify (cancel-replace) work while pending, and modify is blocked after fill with a reason.
- AC-UI-PT-07: Trade history filters, detail view, and CSV export match the paper API; journal prefills from the linked recommendation.
- AC-UI-PT-08: Auto-plan alerts and records use calm wording; a STOP_BREACHED alert with auto-plan off creates no fill.
- AC-UI-PT-09: Cash ledger shows TDS as a separate tax line when enabled, and running balance equals the account cash.

---

## 11. Historical replay interface

### 11.1 Setup and layout
- **Setup screen:** pick instrument (search), start date, stored timeframe, and end date or "step until today"; optional benchmark; explanation: "You will see the past one bar at a time, exactly as it was known then. The App hides everything after the current bar, including news." Buttons: Start, Resume saved session.
- **Replay screen:** chart on the left with only revealed candles; a visible **future curtain** to the right with a lock icon and text "Future data hidden". Top: instrument, replay date/time, bar number, "Replay — past data" badge. Right panel tabs: Recommendation snapshot (for the revealed bar), News (up to that time only), Indicators (as of that bar), Practice (replay account), Summary.
- **Controls:** Play/Pause, Step one bar, Reveal next bar, speed 0.5×–16× (plain labels "slow/normal/fast"), scrub slider that moves only between already revealed bars, and "Jump to date…" which explains that it resets the reveal to that date after confirmation. Keyboard: space = play/pause, right arrow = step, `L` = reveal next.
- **Server-side hiding:** the UI never receives future candles, future news, or future recommendations; the API returns only data up to the revealed bar (technical architecture 16.1). The curtain is visual; the guarantee is server-side.

### 11.2 Behaviour of panels
- **Recommendation snapshot:** the exact recommendation that the engine would have produced at that bar (same record as the backtest context), with label chip, explanation, risk box, and disclaimer. If data is insufficient at that date, the snapshot explains the system state.
- **News:** items with published time ≤ revealed time, newest first, with publisher and link; a note "Only news stored with a publish time up to this moment is shown."
- **Practice tab:** replay practice account (separate, never touches the main paper account): ticket, positions, and results shown with the same two-step flow; a live "you vs the plan" mini-summary (the plan's label outcome so far versus the user's replay trades).
- **Gaps:** missing trading days or data gaps appear as visible gaps with a message ("No stored bar for this date — shown as a gap, not filled in"). Never interpolate silently.
- **End summary:** when the user reaches the end or clicks Finish: label at start and its outcome (WIN/LOSS/NEUTRAL/VOID with reasons), price change %, whether stop/T1/T2 were touched and when, benchmark change, replay practice result, and lessons prompts ("What would you have done differently?"). Fixed line: "This is the past. It does not predict the future."
- **Sessions:** saved automatically (instrument, start, timeframe, revealed index, speed, replay account); resume restores the exact revealed state; delete asks for confirmation.

### 11.3 Acceptance criteria
- AC-UI-RP-01: The API response for a replay step contains no candle, news item, or recommendation timestamped after the revealed time (payload check).
- AC-UI-RP-02: The scrub slider cannot move beyond the revealed bar; Jump to date explains the reset and requires confirmation; after reset everything is re-revealed deterministically.
- AC-UI-RP-03: Play at any speed advances bars in order within the tolerance; keyboard controls work; reduced-motion mode respects settings.
- AC-UI-RP-04: News tab shows only items up to revealed time with publisher and link.
- AC-UI-RP-05: Replay practice trades affect only the replay account; the main paper account is unchanged.
- AC-UI-RP-06: Missing days render as labelled gaps, never flat candles.
- AC-UI-RP-07: Session save/resume restores exact state; end summary shows label, outcome, price change, touches, benchmark change, and the past-data disclaimer.

---

## 12. Prediction performance (scoreboard) interface

### 12.1 Purpose and tone
This page shows honestly how the App's stored predictions have done. It is a learning and trust page, not a marketing page: bad results are shown with the same prominence as good ones, and every rate carries its sample size.

### 12.2 Layout
- **Top honesty strip:** live ledger start date, number of scored predictions, and: "These are past results of saved predictions. They do not promise future accuracy. Small samples can look lucky or unlucky."
- **Headline cards:** hit rate for actionable labels (with 95% interval and LOW SAMPLE badge when fewer than 30 scored), average R per outcome, neutral share, void count with reasons, predictions still open. Empty state: "No outcomes yet. Predictions scored after their horizon will appear here."
- **Filters:** market, horizon, label, confidence band, date range, context (Live only by default; Backtest results are separate and never mixed into the live scoreboard).
- **Breakdown table:** hit rate with interval, counts WIN/LOSS/NEUTRAL/VOID, average R, average MFE/MAE by label, horizon, market, and confidence band. Cells with fewer than 30 outcomes show counts and the warning icon instead of a bare percentage.
- **"Does it beat a coin flip?" card:** hit rate versus the base rate of the same move and versus simple baselines, in plain words ("BUY calls hit 56% versus 41% for any random day over the same period; the sample is 38 calls — still small").
- **Models section:** tables for classical models, each Kronos variant, and baselines: direction accuracy, price error (MAE), calibration (reliability chart with sample counts), Brier score, skill versus random walk and buy-and-hold with a stated test; sample size and interval shown. Kronos cards carry its known limits ("this model is right about half the time recently; it is one input").
- **Calibration chart:** predicted chance vs actual frequency with sample counts per bin and a plain explanation of how to read it.
- **Outcome list:** chronological list of scored predictions: date, instrument, label, horizon, outcome chip, return in R, which of stop/target hit first, benchmark return, VOID reason; filter and open detail.
- **Learning notes:** short fixed cards explaining NEUTRAL, VOID, why a hit rate below 50% can still be fine with 2:1 reward, and why the ledger cannot be backfilled ("the App cannot invent predictions it never made").
- **Export:** CSV/JSON of the filtered table (local).

### 12.3 Acceptance criteria
- AC-UI-PP-01: The page states the ledger start date and the no-backfill rule; empty state explains outcomes are pending rather than showing zeros or fake percentages.
- AC-UI-PP-02: A bucket with fewer than 30 outcomes shows counts, a warning badge, and a confidence interval; no bare percentage appears as a headline.
- AC-UI-PP-03: The live scoreboard excludes BACKTEST context records; the backtest report shows its own scoreboard separately.
- AC-UI-PP-04: Bad and good results render with the same structure and prominence; no celebratory or excusing language.
- AC-UI-PP-05: Base-rate and baseline comparisons are shown with method and sample; model cards show version, calibration, and the scoreboard link.
- AC-UI-PP-06: Outcome list rows open the stored prediction and outcome records; VOID rows show the reason.
- AC-UI-PP-07: Exports match the filtered on-screen data and include data/outcome timestamps.

---

## 13. AI Research Assistant

### 13.1 What it is, and what it is not
The assistant is the App's "ask a question in plain words" surface. It is a **local, grounded research helper**: it answers by reading the user's own stored data and records (recommendations, explanations, evidence, risk plans, positions, replay sessions, backtest summaries, scoreboards, fundamentals snapshots, news items, glossary) and by fetching nothing from the internet by default. It is **not** an investment adviser, not a predictor, and not a general chatbot. It never invents numbers, probabilities, or returns. It says "I do not know" or "that is not in your data" when it cannot ground an answer.

### 13.2 Architecture (free, offline-first)
1. **Planner / intent router (rule-based, deterministic):** classifies the question into an intent using a small local classifier plus rules (keywords + entities resolved against instruments). Intents include: explain a term; explain a recommendation or label; why no BUY today; compare two instruments; what does my portfolio risk look like; what happened on a date in a replay; what does the scoreboard say for a model or label; what is my plan's status; what would happen if (what-if); how does the App decide X; what is a gap/slippage/drawdown; find news about an instrument; navigate to a page; practice a trade (opens prefilled ticket, never places it).
2. **Retrieval tools (read-only, local):** a fixed set of query functions over the same services the UI uses: `get_recommendation`, `explain_label`, `get_evidence`, `get_risk_plan`, `get_positions`, `get_portfolio_risk`, `get_scoreboard`, `get_backtest_summary`, `get_fundamentals`, `get_news`, `get_replay_state`, `get_glossary`, `get_plan_status`. Each tool returns structured facts with ids, timestamps, and source labels.
3. **Answer composer (templates):** fills a plain-language answer template from the retrieved structured facts, with the same style rules as the rest of the App (short sentences, term tips, no guarantees, banned-word scan). Every factual sentence carries a **citation chip** linked to the record or page it came from (for example "Recommendation rec_… · 28 Feb 2022 · open", "Data: NSE bhavcopy 28 Feb 2022").
4. **Optional local LLM (P2, off by default):** if the user installs a supported local model (for example an open-weights model run through llama.cpp or Ollama on their own machine), it may rephrase the composed answer into friendlier wording. The rephrased answer must pass the **groundedness validator** (every number, label, date, and instrument in the output must appear in the retrieved facts; citation set unchanged) and the banned-word scan. If validation fails, the template answer is shown instead and the failure is logged locally. No external AI service or API key is used or required; no data leaves the computer. If a local LLM is absent, the assistant still works fully on the template path.
5. **No actions without confirmation:** the assistant can offer buttons that navigate ("Open the recommendation", "Open Practice ticket") but never places an order, changes a setting, resets an account, or edits a record. Any action opens the normal UI flow with its own preview and confirmation.

### 13.3 Behaviour rules (hard)
- **Grounded only:** every number, probability, cost, date, and return comes from a retrieved record; the assistant has no arithmetic of its own beyond the App's stored computed fields (what-if uses the risk calculator with shown inputs). It never guesses a price, a chance, or a future return.
- **Not advice:** the panel always shows "Research helper, not an investment adviser." For "Should I buy X?" it answers with the App's stored view instead of a personal recommendation: label, confidence, why, the money at risk, what would change the view, and the honest limits of the data; then: "Whether a trade fits your life is your decision. If you want to practise it, I can open a practice ticket."
- **No guarantees, no hype:** banned words from the prediction spec 11.3 and risk spec 17.2 apply. No "will rise", "sure", "safe bet", "you should buy".
- **Uncertainty is stated:** low confidence, thin news coverage, stale data, short samples, and absent probability are said plainly ("The App cannot estimate your chance of success here yet. To break even with these costs you would need to be right about 31 times out of 100.").
- **No predictions of its own:** questions like "What will this stock do next week?" get: "I cannot predict prices. Here is what the App's saved analysis says and how uncertain it is."
- **Time-aware:** "now" means the live context or the replay revealed time, shown in the answer header. It never uses a replay's hidden future.
- **Data limits:** if a data source is missing or stale, the answer says so and links Data Health.
- **Privacy:** all conversation history is stored locally in SQLite (assistant_conversations table), never uploaded; the user can clear history; messages are not included in backups by default (setting).
- **Safe fallback:** unknown or unclear questions get a short clarifying answer with 2–3 suggested questions.

### 13.4 Example intents and answer shapes (tested as fixtures)
| User asks | Intent | Answer shape (grounded) |
|---|---|---|
| "What does WATCHLIST mean?" | Explain label | Two-sentence glossary definition + what to do + link to Help |
| "Why is XYZ a BUY?" | Explain recommendation | Verdict sentence, 3 supporting reasons with numbers, 1 risk, stop/targets in money, break-even/costs, data time, citation chips; "Open full explanation" button |
| "Why are there no BUY ideas today?" | Why no BUY | Plain summary from the latest scan reasons (neutral scores, poor R:R, event waits, limits), counts, link to scan |
| "How much could I lose on this trade?" | Risk plan | Planned loss at stop, total with costs, gap-stress estimate, % of practice/reference capital, citation to the risk plan; gap warning in bold |
| "Should I buy XYZ?" | Refusal-as-view | Stored label and reasons instead of advice, money at risk, uncertainty, "your decision", optional practice ticket link |
| "How risky is my portfolio?" | Portfolio risk | Open risk vs 6% limit, largest position vs cap, sector/crypto exposure vs caps, drawdown vs limit and control state, plain sentences, citation to portfolio snapshot |
| "Compare XYZ and ABC" | Compare | Side-by-side stored labels, confidence, R:R, stop distance, costs, main risk; no ranking advice beyond the App's stored scores; if one lacks data, say so |
| "What happened to XYZ in Feb 2022?" | Replay/news history | If a replay session exists or stored bars exist: price move over a stated window, label then, outcome, news items stored for that time; else "no stored data for that period" |
| "What if I buy 20 shares at ...?" | What-if | Uses the risk calculator with shown inputs: value, max loss, R:R, limits pass/fail; no fill promise |
| "How accurate is Kronos?" | Scoreboard | Stored direction accuracy, interval, calibration, sample size, limits, link to model scoreboard |
| "What is a gap?" / "Why did my stop fill lower?" | Glossary + position | Definition + the position's gap fill record with numbers and citation |
| "Open my watchlist" / "Practise this trade" | Navigate/action offer | Opens the page or the prefilled practice ticket; never executes |

### 13.5 UI surface
- **Entry points:** "Ask about this" on cards, pages, instruments; top-bar "Ask the assistant" button; suggested questions on the dashboard and in empty states; keyboard `Ctrl/Cmd + K` then `>` prefix for questions.
- **Panel layout:** side drawer (overlay on narrow screens) with conversation thread. Each assistant answer shows: a short header with context ("Live · data to 17 Dec, 3:30 PM IST" or "Replay · 28 Feb 2022"), the answer text with glossary tips, **citation chips** (each opens the underlying record/page), "Was this helpful?" (Yes/No, stored locally; No adds an optional comment), and a fixed footer: "Research helper using your stored data. Not an investment adviser. It can be wrong."
- **Starter prompts:** 4 chips that adapt to context (instrument page: "Why this label?", "What's the risk?", "What would change the view?", "Latest news?"; dashboard: "Why no BUY today?", "How risky is my portfolio?", "What does my scoreboard say?"; replay: "What happened next?" is blocked until revealed: instead "What does the snapshot say?").
- **Controls:** New chat, Clear history (confirmation), stop generating (when local LLM used), copy answer (copies citations too), "Show the records I used" expandable list.
- **Model setting (Advanced → Assistant):** "Answer mode: Structured (default, fully offline, deterministic)" or "Structured + local LLM rephrasing" (only if a local model is installed; shows how to set one up, no downloads performed automatically). There is no external API option.

### 13.6 Acceptance criteria
- AC-UI-AS-01: Every assistant answer that states a fact includes at least one citation chip resolving to a stored record or page; the "show records" list matches the chips.
- AC-UI-AS-02: Numbers, labels, dates, and returns in answers match the stored records; a groundedness test over all intents verifies each numeric token appears in the retrieved facts.
- AC-UI-AS-03: "Should I buy?" returns the stored view with risk, uncertainty, and the "your decision" line; it never states a personal recommendation or a guarantee.
- AC-UI-AS-04: With probability absent, the assistant never states a chance; it gives the break-even rate and the "cannot estimate" reason.
- AC-UI-AS-05: Banned-word scan passes for all templates and for optional local-LLM output; a failing LLM answer falls back to the template and logs locally.
- AC-UI-AS-06: The assistant cannot execute any state-changing action; its buttons open normal pages/tickets only; no order or setting changes appear in the audit log from assistant calls.
- AC-UI-AS-07: In replay context, the assistant cannot see or mention any data after the revealed bar; a payload test injects future data and confirms it is blocked.
- AC-UI-AS-08: With no local LLM and no network, every intent answers on the structured path; a network monitor test confirms zero external calls.
- AC-UI-AS-09: Unknown questions give a clarifying reply with suggestions; empty data cases say "not in your stored data" with a Data Health link.
- AC-UI-AS-10: Chat history is local, clearable with confirmation, and excluded from backups by default; no key or secret appears in chat logs.

---

## 14. Settings

### 14.1 Sections (left menu inside Settings)
| Section | Contents | Beginner visibility |
|---|---|---|
| **Your profile** | Name (optional), experience level, goals, horizon, risk tolerance summary | Visible |
| **Your plan (risk profile)** | Per-trade loss limit (money + %), portfolio loss limit, drawdown reaction, crypto on/off, max positions display; plain explanation of what each controls; changes show impact confirmation | Visible |
| **Money** | Available cash (reference), protected savings (never used; shown here with the rule), practice capital per currency, net-worth view link (separate; never used for trading) | Visible |
| **Markets** | Stocks on/off, crypto on/off, sectors to avoid, safety filters (liquidity, penny stocks, leveraged tokens), universe size for scans | Visible |
| **Alerts** | Which in-app alerts to show (stop, target, limit, drawdown, triggers, model degradation); all are local-only | Visible |
| **Data sources, keys and Data Health** | Source list with terms notes, toggles for unofficial sources (Yahoo, Google News RSS) and optional sources, keys (masked, OS secure store), budgets used, links to Data Health | Visible; keys marked optional |
| **Assistant** | Answer mode (structured or local LLM), clear history, include-history-in-backups toggle (off) | Visible |
| **Appearance and learning** | Explain terms level, "Explain like I'm new" default, font size (100–200%), reduced motion, theme (calm light default; dark optional), language (English in v1) | Visible |
| **Backups and data folder** | Export sections toggles, scheduled backup folder, import preview, open data folder, change data folder, storage use and pruning | Visible |
| **Advanced** | Mode switch (Beginner/Advanced), scoring weights and thresholds (with plain impact explanation and reset to defaults), formula/cost preset versions, horizon settings, logs, diagnostics export | Advanced entries hidden until switched; risk data never hidden |
| **About** | Version, licenses and citations (Kronos, market-lab, libraries), disclaimer text and acceptance date, data terms notes, "not SEBI-registered advice" statement | Visible |

### 14.2 Rules
- Forms are generated from the server settings schema with validation ranges and plain error messages; the UI never duplicates business rules.
- Changing anything that affects future recommendations (risk limits, horizon, markets, sectors, weights, cost preset) shows a plain confirmation of the effect and keeps Cancel as the default; old records keep their snapshot.
- "Reset to defaults" requires confirmation, logs an audit entry, and never rewrites history.
- Advanced mode adds options; it never hides risk numbers, gap warnings, disclaimers, or warnings.
- No hidden or dark-pattern defaults: optional risky features (trailing stops, auto-plan on for manual trades, local LLM, forced exit on drawdown) default to off.

### 14.3 Acceptance criteria
- AC-UI-ST-01: Every section above exists with listed contents; Beginner mode shows the visible sections and Advanced sections appear only after switching.
- AC-UI-ST-02: Risk-related changes show impact confirmation; Cancel leaves data unchanged; audit entry is written on apply.
- AC-UI-ST-03: Reset to defaults requires confirmation and audits; historical records keep old versions.
- AC-UI-ST-04: Keys are shown masked; saving and deleting work through the secure store; keys never appear in UI logs or diagnostics.
- AC-UI-ST-05: Optional sources and features are off by default; toggling them updates the source state shown in Data Health and Assistant settings.
- AC-UI-ST-06: About shows version, licenses, citations, disclaimer text, and acceptance timestamp.
- AC-UI-ST-07: Switching to Advanced never hides risk numbers, disclosures, or warnings on any screen (visual regression across all pages).

---

## 15. Help, lessons, and glossary

- **Help & Glossary page:** search box at top (terms, lessons, FAQ); categories (Basics, Risk, Orders, Measures, Markets, App terms); each entry shows the two-sentence definition, example, why it matters, related terms, and a related lesson. Deep links from tooltips open the exact term highlighted.
- **Short lessons (3–5 minute reads, plain English, with one worked example each):** "What is a stock?", "What is crypto?", "What is a stop-loss, and what is gap risk?", "What is R:R?", "Why does the App say WATCHLIST / IGNORE / NO TRADE?", "What is position sizing?", "What is drawdown?", "What is a backtest, and why can it mislead?", "How to read the prediction scoreboard", "Kronos: what it can and cannot do", "How the App decides" (plain diagram from data to decision to risk to explanation), "How the assistant works and its limits".
- **FAQ:** why the App cannot guarantee returns; why there is no real trading; why some cards have no probability; why news may be missing; why a scoreboard can look bad; what data is local; what happens when data is stale; why stops can fill lower; how to reset practice money; why the App never adds to a losing position.
- **Contextual help:** every screen has a "Learn about this page" link that opens the relevant lesson; empty states and error panels link to the related explanation.
- **Lesson completion is optional** and tracked only locally with a simple read marker; no gamification, no streaks.

Acceptance:
- AC-UI-HP-01: Glossary search finds terms and aliases; opening a tooltip's "Learn more" highlights the exact term.
- AC-UI-HP-02: Every lesson and FAQ listed exists, renders offline, and carries the plain-language and no-guarantee rules.
- AC-UI-HP-03: "How the App decides" diagram matches the prediction spec pipeline stages in plain words.
- AC-UI-HP-04: Every page has a working "Learn about this page" link.

---

## 16. States, feedback, alerts, errors, and confirmations

### 16.1 State patterns (shared components, never ad hoc)
- **Loading:** skeleton blocks for layout, spinner with text after 1 second ("Checking your data…"), no blank screens.
- **Empty:** explains what is missing and offers one next action (Download data, Run a scan, Add to watchlist, View sample).
- **Stale/offline:** banner + timestamp + limited actions; cached content readable; no actionable label from stale data.
- **Demo:** persistent DEMO banner and "Sample data — not live" tags on cards.
- **Partial results:** lists failed items with plain reasons and a retry; never hides failures.
- **Error panel:** title, what happened, what to do, a button (Retry / Open Data Health / Other), and a copy-diagnostics button (redacted; details only in Advanced). No stack traces in Beginner mode.
- **Jobs:** progress bar, step text, estimated remaining time, cancel; completion shows a calm toast and refreshes affected data; errors show the error panel.

### 16.2 Confirmation and destructive actions
- Confirmations are required for: practice account reset, deposit/withdrawal, delete journal or chat history, remove downloaded data or model, import backup (replace), change risk limits/markets/sectors/weights, loosen a stop, Advanced override of any limit, hard-pause resume, skip/accept disclaimer changes, delete replay session.
- The dialog states what will happen, what will be lost or changed, and the exact button label (for example "Reset practice account"). Cancel is the default focus; destructive buttons are never the default.
- Typed confirmation (account name) is used only for account reset/archive.

### 16.3 Alert style
- Severity: Information (blue info icon), Attention (amber triangle), Important (red octagon) — always with plain text. No blinking, no sound by default, no auto-opening modals.
- Each alert states what happened, what the App did (if auto), and one suggested action; dismiss/read state stored.
- Drawdown, stop breach, and limit alerts use calm wording with the money amounts and next steps; never shame or urgency.

### 16.4 Acceptance criteria
- AC-UI-SY-01: Every page implements loading, empty, error, stale, offline, and demo states through shared components; a component test covers each page's empty state.
- AC-UI-SY-02: No stack trace appears in Beginner error panels; diagnostics are redacted and copyable; Advanced view shows details.
- AC-UI-SY-03: Confirmations list all consequences; Cancel is the default focus and changes nothing; destructive actions require explicit action (AC-14-10).
- AC-UI-SY-04: Alerts never blink, sound, or open modals; severity has text and icon.
- AC-UI-SY-05: A job running longer than 1 second shows progress with text and can be cancelled; completion refreshes the page data.

---

## 17. Accessibility, language, and inclusive design

- **Standard:** WCAG 2.2 AA for all screens; automated check on every page for labels, contrast, focus order, and colour-only meaning; manual screen-reader pass on Dashboard, recommendation card, Practice ticket, Replay, Scoreboard, and Backup.
- **Keyboard:** every control reachable in logical order with visible focus ring; skip-to-content link; dialogs trap focus and return it on close; tab arrows in tablists; `Esc` closes popovers and dialogs; chart has keyboard-accessible table toggle.
- **Screen readers:** charts expose a summary table (last 10 candles and the active recommendation, AC-14-04); label chips read "BUY, up arrow"; live regions announce job completion, new alerts, and label changes; icon-only buttons have accessible names.
- **Colour and vision:** no meaning by colour alone (text + icon + colour); colour-blind safe palette; text scaling to 200% without clipped text or unreachable controls (AC-14-05 checks 150%); light and dark themes both pass contrast.
- **Motion and time:** reduced-motion honoured; no timed prompts; auto-refresh paused while the user reads or types; nothing moves under the pointer.
- **Simple language:** UI text and AI answers use short sentences, common words, active voice; reading level checked for templates; numbers always carry units and plain equivalents.
- **Cognitive load:** one primary action per screen; secondary options under menus; consistent button labels; forms ask only what is needed with "why we ask" notes; progress markers and the ability to go back without losing data.
- **Touch and targets:** minimum 44×44 px hit areas; 16 px input text on mobile to avoid zoom.

Acceptance:
- AC-UI-A11Y-01: Automated accessibility checks pass on every page in Beginner and Advanced modes; contrast tokens pass AA.
- AC-UI-A11Y-02: Full keyboard path exists for onboarding → scan → recommendation → explanation → practice trade → confirmation; dialogs trap and restore focus.
- AC-UI-A11Y-03: Chart table alternative announces summary data for last 10 candles and active recommendation.
- AC-UI-A11Y-04: At 200% font size every page keeps all controls reachable without clipping (checked at 150% and 200%).
- AC-UI-A11Y-05: Reduced-motion setting removes non-essential animation; no timed prompts or auto-scroll exist.
- AC-UI-A11Y-06: Label chips and alerts are understandable with colour removed (screenshot grayscale check).

---

## 18. Frontend non-functional rules

- **Performance:** navigation and filter response ≤ 200 ms for lists up to 2,000 instruments; charts render ≤ 1 s with cached data; dashboard usable within 5 s of launch; replay step ≤ 150 ms; first-load JS bundle stays lean (no framework, bundled assets only, no CDN).
- **Architecture:** static ES modules, hash routes, no build step; pages render server contracts; no financial calculation in the browser (only display formatting from API strings); SSE for job progress; all shared components in `web/js/components/`.
- **Privacy:** local server on 127.0.0.1 with per-launch token; no telemetry; no external assets, fonts, or analytics; assistant and all data local; CSP restricts to self.
- **Resilience:** API errors, SSE disconnects, and offline periods show shared states and recover automatically; long jobs are server-side and resume-safe.
- **Browser support:** current versions of Chrome, Edge, Firefox, and Safari.
- AC-UI-NF-01: performance targets are met on the reference laptop.
- AC-UI-NF-02: a network monitor confirms zero external requests outside the data-source allow-list, including from the assistant.
- AC-UI-NF-03: SSE reconnect and offline-state fixtures behave as specified.

---

## 19. Requirements and traceability

### 19.1 Requirements (FR-UI)
- FR-UI-01 (P0) Implement the design system, tokens, shared components, and layout/navigation with Beginner and Advanced modes.
- FR-UI-02 (P0) Implement the glossary registry, automatic first-use tips, label definitions, "Explain like I'm new", and the jargon scan test.
- FR-UI-03 (P0) Implement the financial onboarding wizard: disclaimer, money (available cash vs protected savings), goals, horizon, risk tolerance, maximum acceptable loss, market preferences, practice money, data download/skip-to-demo, tour, and summary.
- FR-UI-04 (P0) Implement profile versioning and impact confirmations for recommendation-affecting settings.
- FR-UI-05 (P0) Implement the Dashboard with daily brief, top ideas (max 5), "Why no BUY today", watchlist activity, practice snapshot, goals, alerts, jobs, and assistant nudge.
- FR-UI-06 (P0) Implement Scan & Markets with scan controls, counts, partial-failure list, filters, table view, browse markets, and CSV export.
- FR-UI-07 (P0) Implement the instrument page with Overview, News, Fundamentals, Forecasts, and Data tabs and data labels.
- FR-UI-08 (P0) Implement the recommendation card, list, and detail page with verbatim explanations, risk box, evidence with opposing views, lifecycle timeline, "Show the work", and label-specific actions.
- FR-UI-09 (P0) Implement Portfolio with money-at-risk strip, holdings, allocation, growth chart with table, held-position actions, optional manual real holdings, and protected-savings separation.
- FR-UI-10 (P0) Implement Watchlist with triggers, conditions, notes, alerts, empty state, and export.
- FR-UI-11 (P0) Implement Paper trading UI: accounts, two-step plain-language ticket and preview, orders, positions, history, ledger, journal, alerts, performance link, tax summary, and practice badges.
- FR-UI-12 (P0) Implement Historical Replay UI with setup, server-hidden future, controls, keyboard shortcuts, panels, gaps, replay practice account, session save/resume, and end summary.
- FR-UI-13 (P0) Implement the Prediction performance page with honesty strip, sample warnings, breakdowns, baseline comparisons, model scoreboards and calibration, outcome list, and export.
- FR-UI-14 (P0) Implement the AI Research Assistant: intent router, local read-only retrieval tools, template composer with citation chips, groundedness and banned-word validators, refusal-as-view patterns, context awareness (live vs replay), local history, and optional local LLM mode with safe fallback.
- FR-UI-15 (P0) Implement Settings sections with schema-generated forms, masked keys, confirmations, reset-to-defaults audit, and About page.
- FR-UI-16 (P0) Implement Help & Glossary with search, deep links, lessons, FAQ, and "How the App decides".
- FR-UI-17 (P0) Implement shared loading/empty/error/stale/offline/demo states, alerts style, job progress, and confirmations.
- FR-UI-18 (P0) Implement accessibility: WCAG 2.2 AA, keyboard paths, screen-reader chart tables, scaling to 200%, colour-blind-safe meaning, reduced motion.
- FR-UI-19 (P0) Meet frontend performance targets, local-only privacy, and no-CDN asset bundling.
- FR-UI-20 (P1) Implement lesson read markers, dark theme, and CSV export of visible tables across pages.

### 19.2 Traceability
| Area | Section | Also |
|---|---|---|
| Product feel and anti-terminal rules | 1 | MASTER 14.3 |
| Design system and components | 2 | TECH 22.1 |
| Terminology explanations and glossary | 3 | MASTER 21; TECH 22.3; prediction spec 11 |
| Financial onboarding and profile | 4 | MASTER 14.1; risk spec 2.2 |
| Dashboard | 5 | MASTER 14.2 (1) |
| Market scanner and instrument page | 6 | MASTER 14.2 (2, 3); prediction spec 4 |
| Recommendations | 7 | MASTER 14.2 (4); prediction spec 10, 11 |
| Portfolio | 8 | Risk spec 10, 12; paper spec 11, 12 |
| Watchlist | 9 | MASTER 14.2 (6) |
| Paper trading | 10 | Paper spec 4–17; MASTER 12, 14.2 (11) |
| Historical replay | 11 | MASTER 9.2; TECH 16; backtest spec 3 |
| Prediction performance | 12 | MASTER 10.3; backtest spec 11 |
| AI Research Assistant | 13 | MASTER 16.1 (AI transparency); this document |
| Settings | 14 | MASTER 14.2 (14); TECH 25 |
| Help and lessons | 15 | MASTER 14.2 (15), 21 |
| States and confirmations | 16 | TECH 22.3 |
| Accessibility | 17 | MASTER 14.3, 14.5; TECH 22.1 |
| Frontend non-functional | 18 | MASTER 15.1–15.2; TECH 22 |

### 19.3 Change notes
- **CN-UI-01:** The AI Research Assistant is introduced in this document. It is local, read-only, and grounded in stored records; it uses no external AI service and requires no key. Optional local-LLM rephrasing is P2, off by default, and must pass the groundedness validator. It is a research helper, not an adviser, and never fabricates numbers or probabilities (aligned with MASTER 16.1 and prediction spec 1).
- **CN-UI-02:** Plan automation checkbox default (checked for recommendation trades, unchecked for manual) follows `PAPER_TRADING_SPECIFICATION.md` CN-PT-01.
- **CN-UI-03:** Protected savings appear only in the separate net-worth view and are never used for sizing, limits, or "available to invest" numbers (risk spec 1, 2.4).
- **CN-UI-04:** All screens rely on the free, keyless data set; every optional source or model is off by default with a plain explanation, in line with `API_INTEGRATION_SPECIFICATION.md`.

**End of UI_UX_SPECIFICATION.md**

