# AI MODELS SPECIFICATION — Analytical and Machine-Learning Models

Version: 1.0 (model baseline)
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md`, `TECHNICAL_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`
Reference repositories studied: `shiyu-coder/Kronos` (MIT, AAAI 2026), `heysanjeevv/market-lab` (MIT; rule-based technical and smart-money analysis)

---

## 1. Purpose and non-negotiable rules

This document specifies every analytical and machine-learning (ML) model in the App: what each model does, its inputs and outputs, how it is trained or obtained, how it is evaluated, calibrated, versioned, and compared. It also states clearly which models are **pretrained**, which are **trained locally**, and which are **developed from scratch**.

Rules that bind every model:

1. **No model is trusted by default.** This includes Kronos. Each model is scored independently against simple baselines (random walk, drift, majority class, historical volatility, buy-and-hold) on unseen data and on live outcomes.
2. **A model earns weight only by measured skill.** Default weights are conservative. A model that does not beat its baseline on a statistically meaningful sample gets zero weight in the recommendation score. The user sees this.
3. **All models share one evaluation harness.** Same data splits, same costs, same metrics, same tests. No model gets a friendlier test.
4. **Point-in-time by construction.** Models read only through `DataView(as_of)`; features assert `known_at <= t`; results are deterministic for a given seed and version.
5. **Models never make the final decision.** Engines produce scores and evidence; the fusion and decision table in `MASTER_REQUIREMENTS.md` section 6 produce the label. A model cannot alone create BUY or BUY MORE (labels v2; the old STRONG_BUY label maps to BUY with high conviction, prediction spec CN-01).
6. **Models do not place orders.** Models feed recommendations and paper-trade suggestions; they never call a broker.
7. **Plain-language disclosure.** Every model output in the UI shows its name, version, horizon, latest scoreboard link, and known limits.
8. **Honest uncertainty.** Probabilities and intervals are calibrated before display; uncalibrated raw outputs are internal only.
9. **Free and local.** Only free, permissively licensed tools are used. Optional components with restrictive or heavy licenses (for example FinBERT weights, CC BY-NC-SA 4.0) stay optional, user-downloaded, and off by default.
10. **Nothing overwritten.** Predictions, forecasts, calibration snapshots, and model evaluations are append-only (see `DATABASE_SCHEMA.md` section 7).

---

## 2. Model inventory

Families and IDs (names are stable; versions are separate):

| ID | Model | Task | Method | Markets | Horizons | Training mode | Library / license | Prio |
|---|---|---|---|---|---|---|---|---|
| B-NAIVE | Random walk | Price baseline | Last price | Both | All | From scratch (trivial rule) | none | P0 |
| B-DRIFT | Drift baseline | Price baseline | Mean return drift | Both | All | From scratch | none | P0 |
| B-MAJ | Majority class | Direction baseline | Most frequent class | Both | All | From scratch | none | P0 |
| B-HOLD | Buy-and-hold | Benchmark | Nifty 50 / BTC | Both | All | Rule | none | P0 |
| T-RULES | Technical rule model | Score + setup type | Deterministic indicator rules (market-lab lineage) | Both | Swing/Medium/Short | Developed from scratch | numpy/pandas (BSD) | P0 |
| T-PATTERN | Pattern & structure detectors | Evidence flags | Rule-based detection (candles, SMC, chart patterns) | Both | Swing/Medium | Developed from scratch | numpy/pandas | P0/P1 |
| F-SCORE | Fundamental scoring model | Quality/value score | Rules + sector percentile ranking | Stocks only | Medium/Long tilt | Developed from scratch | pandas | P0 |
| F-ML | Fundamental rank model (optional) | Cross-sectional rank | LightGBM/XGBoost on fundamental features | Stocks only | 1–3 months | Trained locally | xgboost/lightgbm | P2 |
| S-LEX | Sentiment lexicon scorer | Headline score [-1,1] | Finance lexicon + negation/intensity rules | Both | Event-driven | Developed from scratch (in-house lexicon) | none | P0 |
| S-VADER | VADER comparison | Headline score | Rule/lexicon baseline | Both | Event-driven | Pretrained lexicon (no training) | vaderSentiment (MIT) | P1 (comparison only) |
| S-FINBERT | FinBERT comparison | Headline score + class | BERT fine-tuned on financial news | Both (English) | Event-driven | **Pretrained** (weights CC BY-NC-SA 4.0) | transformers (Apache-2.0) + torch | P2, optional |
| S-AGG | Sentiment aggregator | Instrument sentiment score | Recency-weighted aggregation + event flags | Both | 1–14 days | Developed from scratch (rules) | pandas | P0 |
| V-EWMA | EWMA volatility | Vol forecast baseline | RiskMetrics λ=0.94 | Both | 1/5/20 days | From scratch | numpy | P0 |
| V-ATR | ATR volatility proxy | Vol baseline | ATR(14)/close | Both | 1/5/20 days | From scratch | pandas | P0 |
| V-GARCH | GARCH(1,1), GJR-GARCH | Vol forecast | Parametric GARCH with Student-t | Both | 1/5/20 days | Trained locally (fit per instrument, rolling) | arch (NCSA) | P1 |
| V-HAR | HAR-RV | Vol forecast baseline/strong baseline | Linear regression on realized vol lags | Both | 1/5/20 days | Trained locally | statsmodels / numpy | P1 |
| V-XGB | Volatility boosting | Vol forecast | XGBoost/LightGBM regression on vol features | Both (pooled) | 1/5/20 days | Trained locally | xgboost/lightgbm | P1 |
| V-KRONOS | Kronos-implied uncertainty | Path dispersion | Spread of sampled forecast paths | Both | Horizon | Pretrained (derived) | torch + Kronos | P1 (research) |
| C-LR | Direction classifier | P(up/flat/down) | Multinomial logistic regression (L2) | Both | Swing/Medium/Short | Trained locally | scikit-learn (BSD) | P1 |
| C-XGB | Direction classifier | P(up/flat/down) | **XGBoost** multi:softprob, shallow trees | Both | Swing/Medium/Short | Trained locally | xgboost (Apache-2.0) | P1 |
| C-LGBM | Direction classifier | P(up/flat/down) | LightGBM multiclass (comparison/challenger) | Both | Swing/Medium/Short | Trained locally | lightgbm (MIT) | P1 |
| R-XGB | Return quantile regressor | Return distribution | XGBoost quantile regression (α=0.1,0.5,0.9) | Both | Swing/Medium/Short | Trained locally | xgboost | P1 |
| R-LGBM | Return regressor | Expected return | LightGBM regression (comparison) | Both | Swing/Medium/Short | Trained locally | lightgbm | P1 |
| M-REGIME | Market regime model | Regime label | Rules + optional Markov-switching | Both (index/BTC) | Weekly/Monthly | From scratch / locally fit (statsmodels) | numpy, statsmodels | P0 rules, P1 HMM |
| K-MINI | Kronos-mini | Candlestick forecast | 4.1M decoder-only Transformer + tokenizer | Both | Chosen bars | **Pretrained** zero-shot; optional local fine-tune | torch + Kronos (MIT) | P1 inference |
| K-SMALL | Kronos-small | Candlestick forecast | 24.7M model, context 512 | Both | Chosen bars | **Pretrained** zero-shot; optional local fine-tune | torch + Kronos | P1 inference |
| K-BASE | Kronos-base | Candlestick forecast | 102.3M model, context 512 | Both | Chosen bars | **Pretrained** zero-shot; optional local fine-tune | torch + Kronos | P2 opt-in |
| K-MINI-FT / K-SMALL-FT | Fine-tuned Kronos | Adapted forecast | Same architecture, fine-tuned on local data | One market/horizon | Chosen bars | Trained locally (on GPU, explicit) | torch + Kronos | P2 |

Kronos-large (499.2M parameters) is **not** open-source and is not supported.

---

## 3. Pretrained, locally trained, and from-scratch models

### 3.1 Classification

| Category | Models | Meaning |
|---|---|---|
| **Pretrained (downloaded weights, no local training by default)** | Kronos-mini, Kronos-small, Kronos-base, Kronos tokenizers; optional comparison-only FinBERT and VADER lexicon | Made by others, free/open weights, used zero-shot. Downloaded only on explicit user action, verified by hash, then offline. |
| **Trained locally on the user's data** | C-LR, C-XGB, C-LGBM, R-XGB, R-LGBM, V-GARCH, V-HAR, V-XGB, M-REGIME (HMM), F-ML (P2), fine-tuned Kronos (P2, GPU only) | Parameters fitted from the local database through the controlled training workflow. Never shipped in the installer (except small default candidate models? No — no trained ML weights are shipped; the App trains on first run when enough data exists). |
| **Developed from scratch (our own code and rules, no learned weights)** | All baselines (B-*), T-RULES, T-PATTERN, F-SCORE, S-LEX, S-VADER adapter logic, S-AGG, V-EWMA, V-ATR, M-REGIME rules, calibration and scoring transforms, explanation rules, risk formulas | Logic written for this App. Deterministic, auditable, testable. No third-party model risk. |

### 3.2 Why this split
- **Kronos** is a large foundation model pretrained on 12 billion candlestick records from 45 exchanges (authors' claim). Training it from scratch is impossible on a user laptop. It is used as a pretrained, zero-shot forecaster, with optional light fine-tuning later.
- **XGBoost, logistic regression, GARCH, HAR, LightGBM** are small tabular/statistical models. They train in seconds to minutes on a laptop CPU with local data and adapt to the specific markets and horizons in use. Shipping general pretrained versions would not fit Indian stocks or CoinDCX pairs, so they are trained locally.
- **Technical rules, fundamental scoring, lexicon sentiment, aggregation, risk, evaluation** encode transparent domain logic. Building them from scratch keeps behavior explainable, testable against reference values, and free of hidden vendor behavior.
- **FinBERT** is pretrained but its weights are CC BY-NC-SA 4.0 (non-commercial, ShareAlike). The App is personal and non-commercial, so it may be offered as an optional comparison model after the user reads the license. It is never bundled, never the default, and never required. The default scorer is our own lexicon (S-LEX), which has no such restriction.
- **VADER** is a small, widely used, MIT-licensed lexicon/rule sentiment tool; used only as a comparison baseline, not as the primary scorer.

### 3.3 Dependency groups
`core`: numpy, pandas, scipy, scikit-learn, statsmodels, arch, xgboost, lightgbm, joblib.
`kronos` (optional): torch (CPU wheel default), einops, safetensors, huggingface_hub, Kronos code (vendored MIT).
`finbert` (optional): transformers, tokenizers, torch (shares torch with kronos group), plus the user-downloaded weights.
Pin versions in lock files. Note: recent XGBoost 3.4.x wheels require Python 3.12+; pin the newest xgboost release compatible with the App's Python (or target Python 3.12+). Never upgrade libraries silently; model metadata stores library versions and inference checks the major version.

---

## 4. Kronos integration (K-MINI, K-SMALL, K-BASE, and fine-tuned variants)

### 4.1 What Kronos is (verified from the repository, model configs, and paper)
- **Type:** a family of decoder-only Transformer foundation models for candlestick (K-line) sequences, with a separate tokenizer. MIT license. Accepted at AAAI 2026 (paper arXiv:2508.02739).
- **Architecture:** a two-stage design. (1) A specialized tokenizer turns continuous OHLCV(+amount) bars into hierarchical discrete tokens using binary spherical quantization (`s1_bits=10`, `s2_bits=10` per config); tokenizer base config: input dim 6 (open, high, low, close, volume, amount), model dim 256, 4 encoder + 4 decoder layers, 4 heads, group size 4. (2) An autoregressive Transformer predicts future tokens; the tokenizer decodes them into future OHLCV bars.
- **Model zoo (open weights on Hugging Face `NeoQuasar`):**
  - `Kronos-mini`: 4.1M parameters, context length 2048, tokenizer `Kronos-Tokenizer-2k`.
  - `Kronos-small`: 24.7M parameters, context 512, tokenizer `Kronos-Tokenizer-base`. Model config: `d_model=512`, 8 layers, 8 heads, `ff_dim=1024`, dropouts 0.1–0.25, `s1_bits=s2_bits=10`. About 94–110 MB on disk plus tokenizer.
  - `Kronos-base`: 102.3M parameters, context 512, same tokenizer.
  - `Kronos-large`: 499.2M parameters, **not open-source** (not used).
- **Authors' claims (not reproduced by us; must be independently tested):** pretrained on over 12 billion K-line records from 45 global exchanges; zero-shot RankIC improvement of 93% over the leading time-series foundation model and 87% over the best non-pretrained baseline; 9% lower MAE on volatility forecasting; 22% better generative fidelity for synthetic K-lines.
- **Inputs/outputs:** input DataFrame with `open, high, low, close` (volume and amount optional, filled with zeros if missing), `x_timestamp` (past bars), `y_timestamp` (future bars), `pred_len`, and sampling parameters `T` (temperature), `top_p`, `sample_count`. Output: predicted `open, high, low, close, volume, amount` for the future timestamps. `predict_batch` runs several series. The upstream fine-tune demo uses lookback 90, predict 10, max context 512, OHLCV+amount plus time features (minute, hour, weekday, day, month), clip 5.0, 30 epochs, batch 50, tokenizer LR 2e-4, predictor LR 4e-5, AdamW (β 0.9/0.95, weight decay 0.1), seed 100, inference T=0.6, top_p=0.9, sample_count=5, and Qlib data plus multi-GPU `torchrun`.

### 4.2 Independent evidence of limits (why Kronos is not trusted by default)
Independent tests published after the release (2026) report:
- Direction accuracy near a coin flip: about 46–51% across BTC, SPY, US stocks, and NSE stocks; one 40-forecast BTC walk-forward found no edge over "price stays where it is".
- Point error often worse than a random walk; a 53-week US large-cap test found day-1 mean error 2.75% for Kronos-small versus 2.02% for the naive baseline, and 5-day error 8.62% versus 4.60%.
- Forecast intervals are too narrow: nominal 80% intervals covered the real outcome only about 41% of the time in an NSE test; another test found 21–43% coverage. Raw intervals must not be presented as confidence ranges.
- Daily forecasts are pulled back toward the recent average (GitHub issue #422), and an upstream timestamp-handling bug was reported by practitioners. The App builds its own future timestamps and tests them.
- Academic work on about 5,000 Chinese stocks found zero-shot Kronos lost to a simple HAR volatility model and that fine-tuning can degrade accuracy ("fine-tuning collapse").
- A user-facing note must state these limits in plain words.

Consequence: Kronos is **one optional input** to the ML engine. Its default effective weight is bounded (25–30% of the ML module weight), it starts behind a skill gate, and it is automatically zeroed if its rolling live hit rate does not beat the random-walk baseline by the configured test. A Kronos forecast can never create BUY or BUY MORE alone.

### 4.3 Where Kronos is used
1. **Price path forecast (primary):** median forecast return over the horizon, up-probability from sampled paths, calibrated interval, path range.
2. **Kronos-implied uncertainty (V-KRONOS, research):** dispersion of sampled paths as an extra volatility signal; evaluated against V-HAR/V-GARCH before any use.
3. **Synthetic data / scenario display (optional, P2):** show a few sampled paths in the forecast tab labelled "model scenarios, not predictions" if the forecast cache holds them; never stored as evidence of probability.
4. **Not used for:** fundamentals, news, execution, risk sizing (stops stay rule-based), or final labels.

### 4.4 Integration architecture (maps to TECHNICAL_ARCHITECTURE section 11)
- **Vendoring:** unmodified Kronos model code + tokenizer code + MIT LICENSE + citation under `adapters/models/kronos_third_party/`. We add only an adapter layer around it (`adapters/models/kronos_runtime.py`, `kronos_worker.py`).
- **Model manifest** (`config/model_manifest.json`): for each model: HF repo ids, params, context, disk size, license, citation, default lookback, supported sampling defaults, expected sha256 per file. Download is a user-started job with progress and hash verification; offline loading afterwards (`HF_HUB_OFFLINE=1` in the worker).
- **Worker isolation:** dedicated spawned process; torch imported only there; model loaded once per worker; one model resident at a time; CPU threads capped (default min(4, cores−1)); GPU opt-in.
- **Input builder (ours, deterministic):**
  - Bars: last `lookback` final bars at the horizon's timeframe on adjusted prices (default lookback 400 for mini/small/base within context; mini up to 2048). Never include a forming bar unless `is_final=1`.
  - Columns: open, high, low, close, volume; `amount` = volume × typical price if the source lacks traded value, flagged as derived.
  - Timestamps: `x_timestamps` from stored bars; `y_timestamps` generated by the App from the market calendar (next N trading days for stocks, skipping holidays and weekends; next N interval steps for crypto, UTC-aligned). Strictly after the last input bar. A dedicated test covers weekends, holidays, timezone conversion, ordering, and partial days (upstream timestamp issue).
  - Horizon bars: stocks Swing 5 trading days, Medium 20 trading days; crypto Short 7 daily bars, Medium 20–30 daily bars (or intraday equivalent per horizon config). The same horizon bars are used across all models for fair comparison.
- **Sampling parameters (recorded per forecast):** default `T=1.0` (stocks) or `0.6` (matching upstream demo), `top_p=0.9`, `sample_count=5` for decisions (minimum 3 for probability, max 20), explicit `seed`. Determinism test: same seed + same inputs + same model = identical outputs within tolerance.
- **Output post-processing (`core/engines/ml/kronos_post.py`, pure, unit-tested with fixture paths):**
  - `median_return` = median over paths of (final close ÷ last close − 1).
  - `up_probability` = share of paths with final close > last close.
  - `q10/q50/q90` per step from path quantiles; `interval_low/high` = calibrated q10/q90 at horizon.
  - `expected_range` = median (max high − min low) over path divided by last close.
  - `paths_hash` = hash of sampled path summary for audit (full paths not stored by default to keep DB small).
- **Calibration of intervals (mandatory):** raw Kronos intervals are known too narrow. Apply a multiplicative width factor `k(model, timeframe, horizon)` stored in `calibration_factors`, initialized at 2.0 (conservative) and updated from the model's own scored outcomes (empirical coverage matching when ≥ 30 outcomes). Display wording: "calibrated spread of sampled paths" — never "80% confident".
- **Storage mapping:** each run creates one `predictions` row per model variant with `kind='MODEL_FORECAST'`, `context='LIVE'|'BACKTEST'|'REPLAY'`, `model_id` pointing to the registered `model_versions` row, plus one `forecast_details` row (predicted return, up-probability, quantiles, interval, calibration factor, sample count, seed, temperature, top-p, lookback, runtime ms, device, paths hash, params). Predictions are never updated. `model_skill_checks` and `calibration_factors` record evaluations.
- **Caching:** forecast cache key = hash(model id + artifact sha256 + input hash + params including seed + future timestamp hash + horizon). Reuse only within the same day/session for identical inputs; ledger rows still record every stored forecast.
- **Time and memory budget:** per-forecast timeout default 10 minutes on CPU; pre-scan estimate from a calibration run per machine; Kronos inference jobs run one at a time and never during training; memory cap enforced by worker bounds. If the worker dies or times out, the forecast is marked FAILED with error, remaining models continue, and the ML engine reports reduced coverage.

### 4.5 Fine-tuning Kronos locally (K-MINI-FT / K-SMALL-FT, P2, explicit only)
- **Preconditions:** supported NVIDIA GPU (or explicit long-CPU consent with warning), at least 2 years of stored history for the market, ≥ 500 usable training windows, ≥ 50 test windows, free disk for checkpoints, no running inference/training job, user has read a plain-language note on cost and risk.
- **Pipeline (ours, adapted from the MIT fine-tune scripts):** build point-in-time windows from local data (lookback window configurable, predict window = horizon bars, features OHLCV + amount, optional time features as upstream does) → chronological split with embargo ≥ horizon (do **not** copy upstream's overlapping train/val/test date ranges; they overlap deliberately for lookback reasons, which we handle by splitting on prediction timestamps and purging overlaps) → fine-tune the predictor first (tokenizer fine-tuning is optional and separate) → evaluate on the frozen test window → register candidate → user decides promotion.
- **Anti-collapse checks (required before promotion):** compare test direction accuracy, MAE vs random walk, interval coverage, and mean-reversion bias (correlation of forecast return with distance from input-window mean) against the zero-shot parent and baselines; reject on degradation or collapse. Fine-tuned models never auto-promote and never replace the zero-shot model (separate model id, parent link kept).
- **Artifacts:** local checkpoint under `models/kronos_finetuned/<id>/` with metadata: base model repo + file hashes, training config, data hash, split ranges, seed, hardware, metrics, calibration. Zero-shot weights are never modified.
- **Not default:** if GPU is absent the option is disabled with an explanation. CPU fine-tuning is blocked in normal builds (only via an explicitly typed confirmation) because it can take hours to days.

### 4.6 Evaluation protocol for Kronos (must pass independently)
1. **Fixed test windows:** walk-forward, at least 12 forecast dates per market/horizon, 30+ instruments for stocks (or entire beginner universe), with 20+ live outcomes before weight adjustment.
2. **Metrics:** direction accuracy and balanced accuracy with deadband classes; MAE/MAPE of close at horizon vs B-Naive and B-Drift; RankIC (Spearman) across instruments per date; interval coverage at nominal 80% before and after calibration; QLIKE/RMSE of Kronos-implied volatility vs V-HAR (if V-KRONOS is used); runtime; failure rate.
3. **Economic check (secondary):** top-decile long-only paper/backtest strategy using only Kronos signals, after costs, vs buy-and-hold. A model can have statistical edge and still lose after costs; both are reported.
4. **Gates:** weight stays zero unless the rolling hit rate beats B-NAIVE by the significance rule (one-sided p < 0.10 over ≥ 30 scored outcomes) and calibration error is acceptable; otherwise auto-zero with a visible banner and re-check schedule.
5. **Per-variant scoreboards:** mini, small, base, and each fine-tuned variant are scored separately (never pooled).

### 4.7 Kronos requirements and acceptance criteria
- FR-K-01 (P1) The App must offer Kronos-mini as the default optional model, with small/base selectable, showing size, license, and limits before download.
- FR-K-02 (P1) The App must run Kronos on CPU without crashing the service, with progress, cancel, and timeout.
- FR-K-03 (P1) The App must generate future timestamps itself and pass them correctly (tested across weekends, holidays, timezones).
- FR-K-04 (P1) The App must store every Kronos forecast as an immutable prediction + forecast_details row with all parameters and the model hash.
- FR-K-05 (P1) The App must calibrate intervals and label them as path spread; raw 80% claims are forbidden.
- FR-K-06 (P1) The App must zero Kronos weight automatically when it fails the skill gate, and show why.
- FR-K-07 (P2) The App may fine-tune only on explicit request with preconditions and anti-collapse checks; the zero-shot model is never overwritten.
- FR-K-08 (P1) The App must include the MIT license text and Kronos citation in About/Models.
- AC-K-01: Given Kronos is not installed, scans complete using baselines/classical models and the UI shows an optional download.
- AC-K-02: Given lookback 400 and horizon 5 trading days before a long weekend, the generated `y_timestamps` are the next 5 valid trading days in UTC and ordering is strictly increasing.
- AC-K-03: Given identical inputs, seed, T, top_p, sample_count, two runs match within tolerance and both records store the same parameters.
- AC-K-04: Given 30 live Kronos outcomes with hit rate not better than random walk (p ≥ 0.10), Kronos weight becomes 0 and a reason banner appears.
- AC-K-05: Given 30 outcomes where Kronos beats random walk significantly, its weight may rise up to the configured cap (default 50% of the ML module), never more.
- AC-K-06: Given raw path q10/q90 of width w, displayed interval width equals w × calibration factor, and the label says calibrated spread.
- AC-K-07: Given a worker crash or timeout, the forecast is marked FAILED with a message, other models still produce scores, and the scan finishes as PARTIAL or DONE.
- AC-K-08: Given the user has no GPU, Kronos fine-tuning is disabled with a clear explanation; CPU inference still works.
- AC-K-09: Given a fine-tuned candidate that degrades direction accuracy or fails calibration checks versus the zero-shot parent, promotion is blocked with reasons.
- AC-K-10: Given the user deletes Kronos weights, models are listed as not installed and the App never tries to download without consent.

---

## 5. Technical analysis models (T-RULES, T-PATTERN)

### 5.1 What kind of "model" this is
Deterministic, versioned rules, not learned weights. Lineage: the rule-based swing, smart-money, and feature work in `heysanjeevv/market-lab` (MIT), extended to crypto, multi-timeframe scoring, and auditable evidence. Every sub-score is computed from documented formulas and evaluated for incremental value; a sub-score that does not add information is reduced or removed by weight configuration (not by silently changing formulas).

### 5.2 Model decomposition (each sub-score in [-100, 100])
| Sub-model | Inputs (adjusted prices unless stated) | Signals | Default weight in technical score |
|---|---|---|---|
| T-TREND | Daily/weekly closes, SMA 20/50/200, EMA 9/20/50/200, ADX(14), ±DI, higher-high/higher-low structure | Distance and slopes of MAs, golden/death cross, ADX strength, structure direction | 25% |
| T-MOM | RSI(14), MACD(12,26,9), Stochastic(14,3,3), ROC(12), divergences | Zones, crossovers, momentum trend, divergence warnings | 20% |
| T-VOLSETUP | ATR(14), Bollinger(20,2), historical volatility, bandwidth, %B | Squeeze/expansion, stretch from bands, volatility regime | 10% |
| T-VOLUME | Volume MA(20), volume z-score, OBV, VWAP (intraday), delivery % (stocks) | Confirmation of price moves, unusual volume, accumulation/distribution proxy | 15% |
| T-STRUCT | Pivot highs/lows, support/resistance clusters, 52-week range, round numbers, Fibonacci levels | Breakout/breakdown levels, distance to support/resistance, trendline context | 20% |
| T-RELSTR | Instrument return vs benchmark (1m/3m/6m) | Outperformance/underperformance | 10% |

Additional evidence-only detectors (T-PATTERN; affect structure/volume sub-scores, never standalone signals): candlestick patterns (engulfing, hammer, shooting star, doji, morning/evening star, harami, marubozu, tweezer), chart patterns (double top/bottom, head and shoulders, triangles, flags, cup and handle), smart-money structure (BOS, CHoCH, order blocks, fair-value gaps, liquidity sweeps), multi-timeframe alignment.

### 5.3 Rules and constraints
- Setup classification: TREND_FOLLOWING, PULLBACK_IN_UPTREND, BREAKOUT, REVERSAL; each setup has its own evidence template and risk logic. Setup type is stored with the recommendation.
- Multi-timeframe: primary timeframe drives direction; weekly context can add conflict penalty; lower timeframe only refines entry zone/trigger and adds evidence, never flips direction alone.
- Closed bars only. No indicator value from a forming bar. Divergence/pattern detection returns the bar range and requires a minimum number of bars.
- Indicator formulas and weights are versioned (`FORMULA_VERSION`). Reference-value tests protect every indicator (SMA, EMA, RSI, MACD, ATR, Bollinger, ADX, Stochastic, OBV, ROC, VWAP).
- No single indicator creates a label. RSI ≥ 70 in a strong uptrend is "strong but stretched" evidence, not SELL.
- Crypto uses same rules with crypto-specific thresholds (e.g., ATR stop 2.5× and wider volatility bands), stored in config and versioned.

### 5.4 Independent evaluation of T-RULES
Although rule-based, it is evaluated like a model on stored history:
- **Sub-score information test:** for each sub-score, compute cross-sectional rank IC (Spearman) with forward returns over 5 and 20 trading days (stocks) and 7 and 30 days (crypto); report mean IC, IC standard deviation, ICIR, t-stat, and decay by horizon. Minimum 2 years of history and 100+ instruments for stocks; full sample for crypto.
- **Incremental value (ablation):** scoreboard hit-rate of full technical vs ablated technical (one sub-score removed) on walk-forward historical decisions. Sub-scores that consistently add nothing get default weight reduced (with a logged change note), never a formula rewiring mid-version.
- **Setup-type evaluation:** separate hit rate, average R, MFE/MAE by setup type; the fusion uses these per-setup track records in confidence and can cap poorly performing setups.
- **Regime split:** performance in trending vs range-bound regimes (from M-REGIME) must be shown; a trend model that loses in ranges is expected, not hidden.
- **Live ledger:** every technical score is in the stored recommendation; outcomes by sub-score decile are reported.

### 5.5 Acceptance criteria
- AC-T-01: Indicator reference tests pass on fixed fixtures for all indicators.
- AC-T-02: The technical engine returns score, coverage, and evidence items from all six sub-models (or explicit unavailable reasons).
- AC-T-03: Removing all intraday data leaves daily scoring functional with a lower coverage note.
- AC-T-04: Ablation report exists for each sub-score with rank IC and t-stat; re-running it reproduces the numbers.
- AC-T-05: No technical-only path can produce BUY or BUY MORE without the decision table and risk gates.

---

## 6. Fundamental analysis models (F-SCORE, F-ML)

### 6.1 F-SCORE (P0, rules + ranking)
- **Type:** deterministic scoring model with sector-relative percentile ranking. Not ML.
- **Inputs:** normalized `fundamentals_snapshots` (point-in-time by filing date) and sector peer set with at least 5 peers.
- **Rule sets (versioned):** DEFAULT_MANUFACTURING_SERVICES, BANK, NBFC, INSURER. The sector rule set decides which metrics are valid (for example, banks are not scored on debt-to-equity or EV/EBITDA).
- **Sub-scores in [-100, 100]:** Growth 25% (revenue/profit YoY, QoQ, 3y/5y CAGR), Profitability 25% (OPM, NPM, ROE, ROCE, margin trend), Valuation 20% (P/E vs sector median and own 5-year range, P/B, EV/EBITDA, dividend yield, PEG only with positive growth), Balance-sheet 20% (D/E, interest coverage, current ratio, FCF, net worth), Ownership/Quality 10% (promoter holding/pledge, FII/DII trend where available).
- **Hard rules:** loss-making companies get a valuation penalty and red flag (not a silent zero); negative net worth or auditor qualification caps fundamental score; promoter pledge > 25% raises a red flag; sector-relative percentiles only when peer set exists, otherwise documented absolute thresholds; coverage is based on required metrics present and filing recency (≤ 180 days).
- **Data-quality gates:** each metric stores value, unit, period, basis, filing date, source URL; restatements create a new snapshot, never overwrite; missing stays missing (coverage drops).

### 6.2 F-ML (P2, optional learned ranker)
- **Purpose:** test whether a learned cross-sectional model beats F-SCORE at ranking stocks by forward 1–3 month return. It never replaces F-SCORE unless it passes the same promotion rules against F-SCORE and a simple baseline.
- **Model:** LightGBM or XGBoost ranker/regressor with monotonic constraints where sensible (e.g., higher debt/equity should not increase score) or plain regression; shallow trees; trained per market (stocks) pooled across instruments; sector-neutral features.
- **Features:** F-SCORE sub-scores and components, growth, margins, valuation ratios, balance-sheet ratios, size (log market cap), sector one-hots, lagged price momentum (as control), earnings surprise proxy, filing age days.
- **Target:** forward return rank (or excess return vs sector/Nifty) over 20 and 60 trading days; cross-sectional normalization per date; earnings-date alignment (features only known at filing date, label window after).
- **Evaluation:** Rank IC, ICIR, decile spread, long-short gross and net of costs, turnover; must beat F-SCORE and sector benchmark; very low data frequency (quarterly) means at least 5 years of history; small sample warnings always shown.
- **Anti-leakage:** filing date, not period end date, is `known_at`; no use of restated numbers; survivorship warning in every report.

### 6.3 Acceptance criteria
- AC-F-01: Each sector rule set is covered by tests with a fixture company; banks never get manufacturer debt ratios.
- AC-F-02: F-SCORE returns sub-scores with peer list and thresholds displayed.
- AC-F-03: Missing metrics reduce coverage and are listed; no default-to-zero behavior.
- AC-F-04: F-ML is absent unless enough data exists; the UI shows the reason. If present, its report includes Rank IC and decile spreads vs F-SCORE and sector benchmark.
- AC-F-05: Restatements and filing-date-only features pass the leakage tests.
- AC-F-06: Crypto instruments skip fundamental models with weight redistribution recorded.

---

## 7. News sentiment models (S-LEX, S-VADER, S-FINBERT, S-AGG)

### 7.1 Pipeline and models
1. **Ingest and match (rules, P0):** Google News RSS per instrument and market; dedupe by normalized-title similarity ≥ 0.85; map to instruments by alias table with rule logging; false-positive tests required. Not a learned model.
2. **S-LEX (primary, from scratch, P0):** finance-tuned lexicon and rule model. Positive/negative word lists with weights, negation window rules (e.g., "not good" flips), intensity modifiers ("sharply", "slightly"), uncertainty words. Score per headline in [-1, 1]; returns matched tokens for audit and a stored lexicon version. Small enough to inspect; no external service. Extended with crypto vocabulary (hack, exploit, delisting, unlock, regulation, ETF, halving) and Indian-market terms (results, QIP, block deal, promoter pledge).
3. **S-VADER (comparison only, P1):** VADER sentiment (MIT, lexicon-based, no training). Used to check our lexicon against a known baseline on the local labeled set; not the production scorer.
4. **S-FINBERT (optional comparison, P2):** pretrained FinBERT (109M parameters, BERT, 512-token limit, three classes: positive/neutral/negative). Weights are CC BY-NC-SA 4.0 (non-commercial; ShareAlike); code is Apache-2.0. Offered only as a user-downloaded optional component with the license shown, disabled by default, excluded from any distributable build. Requires the optional `finbert` group (transformers + torch). Runs in a worker process, cached per headline, CPU-capable but slower; headlines only (title + short snippet if present; no full-article scraping).
5. **Event classifier (rules, P0; optional learned later):** keyword/regex event types (results, dividend, bonus/split, management change, regulatory action, fraud/insolvency, upgrade/downgrade, order win, partnership, hack/exploit, regulation, listing/delisting, token unlock, other) with severity INFO/WARNING/CRITICAL. Feeds red-flag rules and context; sentiment never triggers a red flag without the rule in requirements 6.5.
6. **S-AGG (aggregation, from scratch, P0):** per instrument: recency-weighted mean with half-life (48h stocks, 24h crypto), buzz vs 30-day baseline, source diversity, counts by class, coverage (items in 14 days, source diversity), event counts. Score mapped to [-100, 100]. No news → score 0 and coverage 0 (neutral, not bearish).

### 7.2 Limits to display
Headlines only; English sources in v1; lexicon rules can misread sarcasm and complex sentences; news is often already priced in; sample sizes are small; sentiment is a mood indicator, not a forecast. Every displayed sentiment score links to the exact headlines, matched tokens, and individual scores.

### 7.3 Independent evaluation
- **Item level (offline):** a hand-labeled local evaluation set (recommended 300–500 headlines: Indian stocks, crypto, neutral market news) created during development and stored under tests/fixtures with labels. Metrics per model: accuracy, macro-F1, per-class precision/recall, agreement between S-LEX and S-VADER/S-FINBERT (Cohen's kappa, not "accuracy" because there is no ground truth there). The labeled set is never used for training or lexicon tuning until a held-out split is defined; report on the held-out split.
- **Aggregate level (downstream value):** does sentiment add information beyond price? Evaluate: Rank IC of daily sentiment score with next 1–5 day returns (Fama-MacBeth style per date, cross-sectional for stocks; time-series for crypto), hit rate in stored recommendations when sentiment is supportive vs contradictory, ablation (recommendation-engine scoreboards with sentiment weight on vs off). Sentiment weight is reduced/zeroed if it adds nothing; results shown.
- **FinBERT as optional:** if enabled, it is scored on the same labeled set and gets its own model version and scoreboard. If it agrees with S-LEX more than with labels, S-LEX remains primary. Its output is never blended without calibration.
- **Event classification:** precision/recall per event type on the labeled set; CRITICAL events require high precision (fraud/hack flags trigger risk overrides, so false positives hurt users).

### 7.4 Acceptance criteria
- AC-S-01: On the held-out labeled headline set, S-LEX reports macro-F1 and per-class metrics with the dataset hash and lexicon version; S-VADER comparison reported on the same set.
- AC-S-02: Every item score is reproducible from stored lexicon version and headline text.
- AC-S-03: Downstream ablation report exists; if sentiment adds no significant value, its default weight is reduced/zeroed with a logged note.
- AC-S-04: FinBERT is absent by default, its license (CC BY-NC-SA 4.0) is shown before download, and it never affects scores unless the user enabled it and its calibration exists.
- AC-S-05: CRITICAL event flags reach precision ≥ 0.9 on the labeled set before they may trigger risk overrides; otherwise they are shown as WARNING evidence only.
- AC-S-06: With no news in 14 days, score is 0 with coverage 0 and the UI says no recent news.
- AC-S-07: Changing the lexicon version creates new scores; old scores and past recommendations keep their recorded version.

---

## 8. Volatility forecasting models

### 8.1 Why separate volatility models
Price direction is close to unpredictable; volatility is more predictable. Volatility forecasts improve risk warnings, confidence, stop-multiplier context, and position-size caution. They do **not** replace the rule-based stop in section 8.2 of the requirements (stop stays ATR/structure-capped); they inform risk notes and confidence.

### 8.2 Target definition
- **Target:** log realized volatility over the next h bars, h ∈ {1, 5, 20} (stocks, trading days) and {1, 7, 30} (crypto days).
- **Realized volatility proxies:** close-to-close squared returns (default), Parkinson (high-low range), Garman-Klass when OHLC available. Use log of annualized variance or standard deviation; define in formula appendix. Store target definition version with every evaluation.
- **Minimum data:** 500 daily bars for GARCH/HAR fitting per instrument; pooled ML models need ≥ 20,000 instrument-day rows and ≥ 100 instruments (stocks) or full crypto history with ≥ 10 pairs.

### 8.3 Models
| Model | Type | Spec | Training | Role |
|---|---|---|---|---|
| V-EWMA | Baseline | exponentially weighted variance, λ = 0.94 (0.97 for crypto if verified better OOS) | None (rule) | Naive vol benchmark |
| V-ATR | Baseline/proxy | ATR(14)/close scaled | None | Consistency with risk stops |
| V-HAR | Strong linear baseline | HAR-RV: regression of future log RV on daily, weekly, monthly realized vol lags (log-RV HAR); optional leverage term (negative return days) | Locally fit OLS per instrument or pooled panel, rolling | Primary benchmark (literature shows HAR is hard to beat) |
| V-GARCH | Parametric | GARCH(1,1) and GJR-GARCH with Student-t errors via `arch` (NCSA); fit on daily log returns (×100); forecast 1/5/20 steps | Locally fit, rolling refit every 20 bars | Captures volatility clustering and asymmetry |
| V-XGB | ML | XGBoost regression on log RV (objective reg:squarederror) with features: lagged RV (1,5,20,60), |returns|, squared returns, ATR/close, Bollinger width, volume z-score, market RV (index/BTC), day-of-week, event flags (results); optional quantile models for vol bands | Locally trained, pooled per market, walk-forward | Test whether boosting beats HAR |
| V-KRONOS | Derived (research) | path dispersion (median range or IQR of predicted closes) from Kronos paths; calibrated via regression on realized vol | No training of Kronos; mapping fitted locally on past forecasts | Extra signal only if it beats V-HAR on QLIKE |
| V-ENS | Combination | inverse-MSE weighted average of V-HAR, V-GARCH, V-XGB (weights fit on validation only, capped 0–60% each), or simple median if weights unstable | Locally fit weights | Optional final vol forecast |

### 8.4 Evaluation
- **Metrics:** RMSE and MAE on log RV; **QLIKE** (preferred, robust to noisy vol proxy); Mincer-Zarnowitz R² (regression of realized on forecast: slope near 1, intercept near 0); directional accuracy of vol up/down vs last RV. Diebold-Mariano test vs V-HAR and V-EWMA.
- **Protocol:** rolling walk-forward (refit every 20 bars, forecast next h bars), at least 2 years stocks and full crypto history; report by instrument and pooled; segment by volatility regime (high/low).
- **Promotion:** a model is used in risk notes/confidence only if QLIKE beats V-HAR by a significant margin on the test window (Diebold-Mariano p < 0.10); otherwise V-HAR/V-EWMA remain the reference and V-XGB is reported as not better. Never hide losses.
- **Live scoring:** every vol forecast is stored with its target definition and scored; calibration of quantile vol bands checked by coverage.

### 8.5 Use in scoring and risk
- ML volatility score maps to confidence penalty when forecast volatility is high relative to history ("expected move is large; use smaller size"), never to a direction score.
- Risk notes show predicted daily move (currency and %) with uncertainty; stop multiplier remains rule-based.
- For Kronos, calibrated path intervals must be consistent with vol forecast; contradictions are shown as uncertainty, not hidden.

### 8.6 Acceptance criteria
- AC-V-01: V-EWMA, V-ATR, V-HAR, V-GARCH forecasts are reproducible on fixtures with hand-checked values.
- AC-V-02: Evaluation table reports QLIKE, RMSE, MZ R², and DM test vs V-HAR for every model, with sample counts and a small-sample warning.
- AC-V-03: If V-XGB or V-KRONOS does not beat V-HAR at p < 0.10, its weight is zero and the UI says so.
- AC-V-04: GARCH fit failures (non-convergence) fall back to V-EWMA with a logged reason; no crash.
- AC-V-05: Vol forecasts never alter the rule-based stop price formula; they only affect confidence, risk notes, and warnings.
- AC-V-06: CPU time for fitting the full beginner universe stays within the configured job budget (default 5 minutes; GARCH fits are cached by last bar).

---

## 9. Trend classification and market regime models

### 9.1 Trend/regime definitions (used consistently)
- **Instrument trend (rules, T-RULES):** UP if price > SMA200 and SMA50 > SMA200 and structure shows higher highs/higher lows; DOWN if mirror; SIDEWAYS otherwise; STRONG variants if ADX(14) ≥ 25 with aligned DI. This label is descriptive evidence, not a forecast.
- **Market regime (M-REGIME, P0 rules):** for benchmark (Nifty 50 / Bank Nifty for stocks; BTC/USDT for crypto): BULL, BEAR, SIDEWAYS, HIGH_VOL based on price vs SMA200, SMA200 slope, drawdown from 52-week high, volatility percentile (realized vol vs its 1-year distribution), and crypto breadth (% of pairs above SMA50) where available. Outputs a regime label, a context score (for crypto weight 10%), and override flags used by the decision table (market downtrend raises BUY bar; BTC bear reduces crypto confidence by 10).
- **M-REGIME-HMM (P1, optional research):** statsmodels Markov-switching (MarkovRegression with 2–3 regimes, switching variance) on benchmark daily returns and realized volatility; fit on rolling 3-year windows; used only as a confirmation evidence item, labels mapped to risk-on/risk-off; must show regime stability and agreement with the rule regime before use. Main regimes used for scoring remain the rule-based ones until the HMM passes validation.

### 9.2 Supervised trend/direction classifiers (C-LR, C-XGB, C-LGBM)
- **Target (per market and horizon):** class of forward return from bar t close to t+h close using the stored deadband: UP (return ≥ +band), DOWN (≤ −band), FLAT (between). Default bands: stocks 5d ±2%, stocks 20d ±5%; crypto 7d ±3%, crypto 30d ±8% (crypto short ±1.5%). Timeframe: daily bars for swing/medium; hourly for crypto short if enough history. Horizon bars stored in the model spec.
- **Training scope:** pooled per market × horizon (one model serves all instruments of a market). Instrument identity is not a feature (avoid memorizing tickers). Optional market-cluster models only if validated later.
- **Features (all lagged, point-in-time; feature_set_version = F1.0):**
  - Price/momentum: log returns 1/2/5/10/20 bars, distance from SMA20/50/200 (%), RSI(14), MACD histogram normalized by price, Stochastic %K, ROC(12), 52-week-high distance.
  - Volatility: ATR(14)/close, realized vol 5/20/60, Bollinger %B and bandwidth, log of vol forecast (V-HAR) if available.
  - Volume/flow: volume z-score (20), OBV slope 5, delivery % (stocks) where available, VWAP distance (intraday).
  - Cross-sectional/relative: return vs benchmark over 5/20/60, rank of momentum within market (stocks), BTC trend distance (crypto).
  - Regime context: benchmark above SMA200, benchmark drawdown, regime one-hot (rule-based), volatility regime percentile.
  - Sentiment (lagged): aggregate sentiment score, buzz, coverage, event flag counts (known at t only).
  - Fundamentals (stocks, lagged): F-SCORE sub-scores and quality flags (known at t only; values carried forward from filing date).
  - Calendar: day of week, days to known results date (if available), month (may be dropped if unstable).
- **Preprocessing:** no look-ahead scaling; winsorize inputs at 1st/99th percentile computed on training window only; missing values handled by explicit per-feature indicators where possible (trees) or median imputation fit on train only; class weights balanced for FLAT-heavy classes or sample weights; drop rows with label window beyond data end; store feature schema and version with each model.
- **Models:**
  - **C-LR (P1):** multinomial logistic regression, L2 regularization, `C` tuned on validation, scaled features; interpretable coefficients; strong simple baseline.
  - **C-XGB (P1, primary candidate):** `XGBClassifier` with `objective='multi:softprob'`, `num_class=3`, `tree_method='hist'`, shallow trees (`max_depth` 3–5), `learning_rate` 0.02–0.05, `n_estimators` with early stopping on validation logloss, `subsample` 0.7–0.8, `colsample_bytree` 0.6–0.8, `min_child_weight` 5–20, `gamma`, `reg_lambda` 1–10, `max_bin` default, `n_jobs` capped, fixed `seed`; class weights or `sample_weight` on train. Small grid (≤ 24 combinations) on validation only.
  - **C-LGBM (P1, challenger/comparison):** LightGBM multiclass (MIT), `num_leaves` 7–31, `min_data_in_leaf` 50–200, `feature_fraction` 0.6–0.8, `bagging_fraction` 0.7–0.8, early stopping, deterministic (`deterministic=true`, fixed seed), used to check whether XGBoost's edge is real or library noise. Only one of them becomes champion per slot.
  - **R-XGB / R-LGBM (P1):** return regression `reg:squarederror` and quantile regression (`reg:quantileerror`, quantile α ∈ {0.1, 0.5, 0.9}) to produce expected return and intervals; same features; target scaled by ATR(t) (predict return ÷ ATR%) so errors are comparable across volatility levels.
- **Minimum data:** ≥ 500 labeled rows for a market/horizon and ≥ 50 test rows; at least 2 classes present in train and test; otherwise no model for that slot. Stocks: recommend ≥ 3 years daily across ≥ 100 instruments; crypto: full stored history for ≥ 10 pairs. Class distribution and sample sizes are stored.
- **Outputs:** calibrated probabilities per class; expected return (median forecast) and q10/q90; mapped to Inbox score/confidence by the generic output contract (section 11).

### 9.3 Acceptance criteria
- AC-C-01: Feature rows assert `max(known_at) <= t`; the leakage test fails the build on violation.
- AC-C-02: C-XGB trained on a fixture dataset reproduces metrics for a fixed seed; changing seed is recorded.
- AC-C-03: Model spec stores horizon bars, deadband, feature_set_version, label rule version, library versions, grid, and chosen hyperparameters.
- AC-C-04: If fewer than 500 rows or fewer than 50 test rows exist, no classifier is trained and the UI explains why.
- AC-C-05: C-LR, C-XGB, and C-LGBM are evaluated on the same frozen test window; the report shows all three plus baselines with sample counts.
- AC-C-06: A class missing from train or test blocks training with a clear reason.
- AC-C-07: Trend classification (rule-based) appears as evidence with its definition; it never alone generates BUY/SELL.
- AC-C-08: M-REGIME-HMM, if enabled, is shown only as confirmation and does not change decision-table overrides until validated.

---

## 10. XGBoost and other ML models: detailed requirements

### 10.1 XGBoost as the primary candidate
- **Why XGBoost:** strong on small/medium tabular data, handles non-linear interactions, built-in regularization, deterministic hist method, CPU friendly, Apache-2.0. LightGBM is the comparison/challenger; logistic regression is the interpretable baseline.
- **XGBoost hyperparameter guardrails (defaults; editable only by version bump + tests):** `max_depth` ≤ 6, `learning_rate` ≤ 0.1, `min_child_weight` ≥ 5, `subsample` ≤ 1.0, `colsample_bytree` ≤ 1.0, `reg_lambda` ≥ 1.0, early stopping `early_stopping_rounds` = 50 on validation; no GPU required; `nthread` capped to worker budget; `seed` fixed; `tree_method='hist'`; `max_cat_to_onehot` defaults. Never use `gpu_hist` by default.
- **Interpretability:** compute gain/cover feature importance on validation; store top-20 features; the UI can show which inputs mattered most (plain summary) with a warning that importance is not causation. Optional SHAP later (P2).
- **Failure handling:** missing feature at inference → fill with training median (recorded) or mark missingness indicator; if required features are missing beyond threshold, output coverage drops and no score is used. Model library version mismatch on load → refuse to load and report, never silently predict.
- **Resource:** training within configured CPU/memory budget (default 5 minutes, 2 GB for classical); inference < 20 ms per instrument; batch prediction for scans.

### 10.2 Model slots and champion policy
- Slot = (task, market, horizon). Tasks: DIRECTION (multiclass), RETURN (point + quantile), VOLATILITY. Each slot may have one champion and one fallback. XGBoost and LightGBM compete in the same slot; only one champion.
- Baselines are always computed and shown next to champions; a slot with no champion above baseline has weight 0.
- Model weights inside the ML engine: initial defaults (documented, versioned): direction model 60% of ML directional score, return model 25%, Kronos 15% if enabled and passes gate, volatility model used for confidence only. After ≥ 30 live outcomes, weights shift by measured skill within caps (max 70% for one model, 0% for any model that fails its skill gate). Exact weight formula and caps are stored in settings snapshot.
- If no model has a champion for a slot, the ML engine uses baselines for scoreboard comparison only and reports coverage 0 for ML scoring; fusion redistributes weight and records it.

### 10.3 Scoring contract for all ML models (maps to core/engines/ml)
Each model output becomes a `ForecastOutput`:
- `direction_score` in [-100, 100] from calibrated class probabilities: `score = 100 * (p_up − p_down)` (for 3-class). For binary up/down: `score = 100 * (2*p_up − 1)`.
- `return_score` from predicted return ÷ expected move (ATR% at horizon, scaled), clipped to [-100, 100]; mapped with a documented sensitivity and version.
- `up_probability` (calibrated) and `confidence_component` = distance of calibrated probability from 0.5 scaled; calibration quality factor multiplies it; sample-size factor (no strong confidence when bucket outcomes < 30).
- `coverage` = required features/data present; missing data lowers it.
- `uncertainty` = calibrated interval width; wide intervals reduce confidence and may cap the label (handled by fusion).
- All scores, probabilities, intervals, model version, seed, and feature timestamps are stored in the prediction snapshot.

### 10.4 Acceptance criteria
- AC-M-01: Each model output maps to the common `ForecastOutput` contract and unit tests cover score/confidence transforms at boundaries (p=0.5, p=1, score clipping).
- AC-M-02: A model that fails its skill gate contributes 0 weight and the recommendation record shows that.
- AC-M-03: XGBoost/LightGBM version pins are checked at load; mismatch refuses prediction with a clear error and no partial result.
- AC-M-04: Feature importance top-20 is stored per champion model and can be viewed in plain language.
- AC-M-05: Inference time per instrument stays under 50 ms on the reference laptop for classical models; training stays within budget or is stopped with a logged reason.
- AC-M-06: ML engine never exceeds its weight share in the composite score; no single ML output can force BUY.

---

## 11. Model comparison framework (independent evaluation)

### 11.1 One harness for everything
`core/evaluation/harness.py` runs every model against the same frozen data windows, targets, deadbands, costs, and metrics. Inputs: model spec, evaluation window, universe, horizon, benchmark. Outputs: a comparison report row stored as a `scoreboard_snapshots`-like artifact (model comparison table) with all versions hashes.

### 11.2 Metrics (all reported, not cherry-picked)
- **Direction:** accuracy, balanced accuracy, macro-F1, per-class precision/recall, confusion matrix, log loss, Brier score, ROC-AUC (binary up vs not-up as secondary).
- **Ranking (cross-sectional):** mean Rank IC (Spearman) per date, IC standard deviation, ICIR, t-stat, hit rate of top-decile vs bottom-decile.
- **Point/interval:** MAE, MAPE, RMSE by horizon vs B-Naive and B-Drift; interval coverage at nominal 80% and mean interval width; calibration error (ECE).
- **Volatility:** QLIKE, RMSE, MZ R², DM test vs V-HAR.
- **Calibration quality:** reliability curve points, ECE, Brier decomposition.
- **Economic (secondary but required):** simulated top-decile long-only or signal-following strategy after costs (shared cost presets), CAGR, max drawdown, Sharpe, hit rate, average R, turnover; vs buy-and-hold. Must state that this is hypothetical and uses stored history.
- **Operational:** runtime per forecast, failure rate, memory, artifact size.

### 11.3 Statistical tests and honesty rules
- Baselines per fold: B-NAIVE, B-DRIFT, B-MAJ, B-HOLD; volatility baselines V-EWMA, V-HAR.
- Tests: Diebold-Mariano for forecast errors; paired bootstrap or binomial sign test for direction hits; block bootstrap for economic returns (preserve autocorrelation); model confidence set (optional P2). Report effect size, p-value, sample count, and confidence interval.
- Multiple comparisons: the harness records how many models were compared; p-values are shown as exploratory and require independent confirmation (new frozen window or live outcomes) before promotion. Pre-register metric set and primary endpoint (direction accuracy / QLIKE) in the report header.
- Small samples: < 30 outcomes per bucket or < 100 test observations → warning, no promotion, no weight change. Live weight changes require ≥ 30 scored outcomes, and ≥ 60 for raising weights above defaults.
- Negative results are shown with the same prominence as positive ones (model cards and scoreboard).
- No tuning on the frozen test window. If the test window is looked at and parameters are changed, the run is flagged OOS_REUSED and the results cannot be used for promotion until a new unseen window is scored.

### 11.4 Comparison report format (stored + UI)
A table with one row per model version and one column per metric group, plus the baselines; a plain-language summary ("XGBoost direction model beat the majority baseline on unseen data by 3 points; sample 240; p=0.08; not better than buy-and-hold after costs"); limits and warnings; links to raw predictions and the frozen data hashes. All five model families (technical rules, fundamentals, sentiment, classical ML, Kronos) appear in one place where comparable, with the correct metric per task (RankIC for cross-sectional, QLIKE for vol, hit rate for direction, R-multiple for recommendations).

### 11.5 Acceptance criteria
- AC-CMP-01: Running the harness on a fixture dataset produces the same table twice (deterministic).
- AC-CMP-02: Every promoted champion has a comparison report with baselines, sample counts, tests, and effect sizes.
- AC-CMP-03: A model with n < 30 or below baseline cannot receive weight; the UI shows why.
- AC-CMP-04: Reusing a frozen test window after parameter changes flags the run and blocks promotion.
- AC-CMP-05: Negative results are present in scoreboards (no filtering that hides losing models).

---

## 12. Model calibration

### 12.1 Probability calibration (classification)
- Fit on the validation window only: Shannon Platt (sigmoid) scaling for logistic regression; isotonic or temperature scaling for boosted trees; compare Brier/log loss on validation before choosing; store the calibrator object with the model artifact.
- Evaluate on the frozen test window: reliability curve (bins with counts), ECE, Brier score, class-wise calibration. Report per confidence bucket.
- Live calibration: rolling reliability from the ledger (calibration_factors/scoreboards), recomputed after each outcome batch. Calibration quality factor feeds the confidence formula. If live ECE exceeds the configured threshold (default 0.10) with ≥ 30 outcomes, model confidence is reduced and a retrain/calibration job is queued.
- For 3-class direction scores, calibrate each class probability with the multiclass calibrator; normalized so they sum to 1; score uses calibrated p_up and p_down.

### 12.2 Interval calibration
- Quantile regression outputs: check empirical coverage per nominal level on validation and test; if under-covered, apply conformal correction.
- Conformal prediction: split conformal on a calibration window (or MAPIE, BSD-3); adaptive conformal for time series where distribution shift is likely. Store the conformal quantiles in the model artifact and update only through a new calibration snapshot.
- Kronos: multiplicative interval width factor per model/timeframe/horizon, default 2.0, updated from empirical coverage (section 4.4). The displayed interval is always the calibrated one, labelled as sampled-path spread.
- Volatility intervals (quantile vol models): coverage checked with the same bins; under-covered → widen, over-covered → report but do not falsely narrow without validation evidence.

### 12.3 Score mapping calibration
- Direction probabilities → score mapping (section 10.3) has two parameters: sensitivity (how many points per probability edge) and clip. Chosen once on validation, versioned, and never tuned on test or on live ledger by hand. A recalibration only happens through the workflow and is logged.
- Expected-return model outputs are standardized by volatility and winsorized; mapping to score is linear with clipping and documented.

### 12.4 Calibration data model
- `model_versions.calibration_json`: calibrator parameters, fitted window, method, metrics at fit time.
- `calibration_factors`: append-only rows per model, scope (probability/interval/quantile), nominal coverage, factor/parameters, sample count, method, computed_at.
- Every forecast stores the calibration version/factor used in `forecast_details.calibration_factor` and the snapshot.

### 12.5 Acceptance criteria
- AC-CAL-01: Reliability curves and ECE appear on every model scoreboard; small samples show warnings and CIs.
- AC-CAL-02: Calibrators are fit only on validation/calibration windows; tests assert no test-window rows are used.
- AC-CAL-03: Kronos displayed intervals are always multiplied by the stored calibration factor; the factor updates only from scored outcomes or documented validation.
- AC-CAL-04: Live ECE above threshold with enough outcomes reduces confidence and queues calibration/retraining; the reason is visible.
- AC-CAL-05: Recalibration creates new calibration rows; old predictions keep the calibration they used.

---

## 13. Training and validation protocol

### 13.1 Data preparation
- Dataset builder (`core/training/dataset.py` + `features.py`) iterates stored history chronologically and builds rows through `DataView(as_of=t)` only. Each row stores `as_of_bar`, feature JSON/columns, label fields, `label_end_bar`, `known_at_max`, feature_set_version, and dataset hash.
- Labels: forward return from bar t close to t+h close (adjusted prices); class via stored deadband; volatility labels from realized vol proxies over h bars (section 8.2); all label definitions versioned.
- Exclusions: instruments with insufficient history, suspended/no-trade periods, data-quality failures, rows whose label window crosses missing bars, rows with `known_at_max > t` (must never exist; assertion aborts the build).
- Corporate actions handled on adjusted series; delisted instruments kept with correct history where stored (survivorship warning otherwise).
- Dataset cached in Parquet with hash; rebuild deterministic for same data and code version. Rows grouped chronologically.

### 13.2 Splits and validation
- **Chronological split only:** train / validation / frozen test. Defaults: test = last 20% of dates or last 12 months (whichever is larger); validation = 15% before test; train = the rest. For stocks, split by dates across all instruments (no same-date leakage between train and test across instruments); for crypto, same date-based split.
- **Embargo/purge:** gap of at least the label horizon between train/validation and validation/test so no label window overlaps the next set.
- **Walk-forward:** rolling or expanding windows for model selection and final evaluation; refit cadence per model (classical monthly or per config; volatility models every 20 bars).
- **Purged K-fold (optional P2):** combinatorial purged CV for hyperparameter stability; never as the only evaluation.
- **Minimums:** ≥ 500 rows and ≥ 50 test rows per market/horizon (classical); ≥ 20,000 instrument-days and ≥ 100 instruments for pooled models (stocks); vol ≥ 500 bars per instrument; fundamental F-ML ≥ 5 years; fine-tuned Kronos per section 4.5. Failing minimums means no training and a logged reason.
- **Class balance:** FLAT-heavy classes handled with weights, not by relabeling; report class counts and disable training if a class is missing in train or test.

### 13.3 Hyperparameter tuning
- Small, documented search space (≤ 24 configs for XGBoost/LightGBM; ≤ 12 for logistic C; GARCH orders limited to (1,1) with GJR/EGARCH variants; HAR fixed structure). Validation-only selection; early stopping on validation.
- No per-instrument hyperparameters for pooled ML models. No instrument-specific labels in features. Seeds fixed and recorded.
- Compute budget per training run: default 5 minutes CPU and 2 GB RAM for classical models; training job cancellable and checkpointed; exceeding budget stops training with a logged reason and no candidate.
- Search results (including bad trials) stored in `training_runs.config_json`/`metrics_json`.

### 13.4 Final evaluation and promotion
- Frozen test window evaluated once per candidate; metrics from the comparison harness (section 11); calibration fitted before validation-only; test used only for final numbers.
- **Promotion rule (same as architecture; restated):** candidate must beat current champion by margin (hit-rate +2 points or Brier −0.02 for direction; QLIKE improvement with DM p < 0.10 for volatility; Rank IC improvement with t-stat > 2 for rankers) AND beat the naive baseline by a significant margin AND not fail calibration/coverage checks. Otherwise rejected with reason logged.
- Beginner mode requires user approval; Advanced auto-promote only if enabled. One champion per slot; previous champion becomes fallback; one-click rollback. All promotions/rollbacks go to `model_skill_checks`/`training_runs`/audit log.
- Post-promotion monitoring: daily scoreboard update; skill gate; degradation alert (default: rolling 30/60-outcome hit rate below baseline−10 points, or calibration drift). Trigger retraining check.
- No auto-training on the frozen test window or on live outcomes without going through the split workflow. Live outcomes are a separate scoreboard, not training labels for the current model version (they become training rows only for future retrains, after enough time passes and label windows close).

### 13.5 Acceptance criteria
- AC-TR-01: Dataset build asserts `known_at_max <= as_of_bar`; a deliberately planted future feature aborts the build with a test failure.
- AC-TR-02: Splits are chronological, non-overlapping, with embargo ≥ horizon (tested by date arithmetic). Random shuffle options do not exist.
- AC-TR-03: Re-running a training job with the same data, code, and seed gives identical metrics within tolerance; the run stores dataset hash and library versions.
- AC-TR-04: A candidate that fails margin, significance, or calibration checks is rejected and the champion is untouched.
- AC-TR-05: A training run that exceeds budget or is cancelled leaves no candidate in the registry.
- AC-TR-06: Live outcomes are never used as features or labels in the same model version; tests check prediction snapshot timestamps against training ranges.
- AC-TR-07: Promotion in Beginner mode requires explicit user approval; declining keeps the champion and logs the decision.
- AC-TR-08: Retraining triggers (schedule, sample threshold, degradation, drift, manual) all write a training_runs row with trigger, even when gates fail and nothing is trained.

---

## 14. Model versioning and registry

### 14.1 Naming
`<family>.<task>.<market>.<horizon>.v<semver>` e.g. `xgb.direction.in_stock.swing.v1.2.0`, `kronos.small.zero_shot.v1.0.0`, `garch.vol.crypto.medium.v1.1.0`, `sent.lex.v1.4.0`, `tech.rules.v1.3.0`. The registry `model_versions` stores kind, name, version, market, timeframe, horizon_bars, spec_json, feature_set_version, dataset_hash, split ranges, metrics_json, calibration_json, parent_model_id, status, artifact_path + sha256.

### 14.2 What a version freezes
- Model artifact bytes (weights/joblib/JSON) and sha256; spec (hyperparameters, features, target rule, deadband, horizon bars, sampling parameters); library versions (numpy, pandas, sklearn, xgboost/lightgbm, torch, Kronos code commit); feature set version; label rule version; calibration; training data hash and split dates; evaluation report id; model card text.
- Changing any of these creates a new version. Model rows are not edited after promotion except status pointers (`promoted_at`, `retired_at`, `status`).

### 14.3 Lifecycle
- `CANDIDATE → CHAMPION → FALLBACK → RETIRED` (plus `REJECTED` for failed candidates). One champion per slot; artifacts for retired models kept while any prediction references them.
- Every live forecast stores model_id and a hash of model metadata; ledger evaluation always scores against the version that made the prediction, never the current champion.
- Rollback = atomic registry swap to the fallback; both versions continue to be scored.
- Version changes are logged in audit; the UI shows the active champion, installed optional models, and recent changes.

### 14.4 Model cards (plain language, required per version)
Each model version gets a card stored with the artifact and shown in the UI: what it predicts, horizon and market, how it was trained or where the pretrained weights came from, license, training data period, test metrics vs baselines (with sample size and p-values), calibration summary, known limits and failure cases, resource needs, and one paragraph a beginner can read.

### 14.5 Storage mapping (DATABASE_SCHEMA)
- Registry: `model_versions`, `training_runs`, `calibration_factors`, `model_downloads`, `model_skill_checks`, `scoreboard_snapshots`.
- Forecasts: `predictions` (kind MODEL_FORECAST, model_id, horizon, band, as_of) + `forecast_details`; immutable.
- Evaluations: `outcomes` per prediction; `calibration_factors` for recalibration; `backtest_runs` store model_versions_json; `recommendations` store module_scores_json and weights used.

### 14.6 Acceptance criteria
- AC-VER-01: Every forecast links to a model version whose artifacts and metadata hash exist; missing artifact blocks loading with a clear error.
- AC-VER-02: Changing a hyperparameter or library version creates a new model id; old scoreboards unchanged.
- AC-VER-03: Retiring a model with existing predictions keeps the artifact readable; deleting artifacts is blocked while references exist.
- AC-VER-04: Every model version has a readable model card with test metrics, baselines, sample sizes, license, and limits.
- AC-VER-05: Rollback restores the fallback as champion and the UI shows the change with time and reason.
- AC-VER-06: The Models screen lists each active version, status, size, and scoreboard link, and never shows an unregistered artifact as usable.

---

## 15. Build order by model

- **P0 (MVP, no ML weights required):** baselines B-*; T-RULES and T-PATTERN (core indicators + evidence); F-SCORE (with filing parser); S-LEX and S-AGG (with RSS pipeline); M-REGIME rules; V-EWMA, V-ATR, V-HAR evaluation harness scaffolding; scoring contract, calibration storage, ledger outcome scoring, model registry tables. The App is fully usable with zero trained models: the ML module shows "no trained model yet — baselines only" and its weight is redistributed.
- **P1:** C-LR, C-XGB, C-LGBM, R-XGB, R-LGBM; V-GARCH, V-XGB; training/evaluation harness; calibration; skill gates; comparison report UI; S-VADER comparison; Kronos-mini inference (optional download, worker, post-processing, calibration, storage); fine-tune workflow scaffolding (disabled without GPU).
- **P2:** Kronos-small/base opt-in, fine-tuned Kronos, F-ML, V-KRONOS, M-REGIME-HMM, S-FINBERT (optional, license-gated), conformal/purged CV extras, SHAP-style importance.

---

## 16. Runtime and resource plan

| Component | CPU (reference 4-core laptop) | Memory | Disk | Optional group |
|---|---|---|---|---|
| Baselines, T-RULES, F-SCORE, S-LEX, S-AGG | milliseconds per instrument | < 200 MB | tiny | core |
| V-EWMA/V-ATR/V-HAR | < 50 ms per instrument (OLS) | < 100 MB | tiny | core |
| V-GARCH/GJR | 0.1–1 s per instrument fit; cached; full universe in a background job ≤ 5 min budget | < 300 MB | tiny | core (arch) |
| C-LR/C-XGB/C-LGBM/R-XGB training | seconds to ~5 min per slot; inference < 50 ms/instrument | ≤ 2 GB training cap | artifact < 10 MB each | core (xgboost/lightgbm) |
| C-XGB inference on whole beginner universe | < 10 s | < 300 MB | — | core |
| Kronos-mini inference (1 instrument, 5 paths) | seconds to ~1 min | ~0.8–1.5 GB worker peak | ~tens of MB weights | optional kronos (torch) |
| Kronos-small inference (lookback 400, 5 paths) | about 1–3 minutes per forecast on CPU; batch opt-in with estimate | ~1.5–3 GB worker peak | ~110 MB weights | optional kronos |
| Kronos-base inference | roughly 3–4× slower than small; opt-in only | more than small | — | optional kronos |
| Kronos fine-tuning | GPU strongly recommended; hours on GPU; CPU blocked by default | GPU VRAM or heavy RAM | checkpoints several GB | optional kronos + CUDA |
| FinBERT inference (optional) | ∼50–300 ms per headline on CPU; cached per headline | +~0.5 GB in its worker | ~440 MB weights + library | optional finbert |
| Evaluation harness | seconds to minutes per model slot; background job | ≤ 2 GB | reports small | core |

Hardware detection at startup determines defaults: no GPU → CPU threads capped, Kronos-small/base flagged with time estimates; low RAM (< 8 GB) → heavy scans and Kronos-base disabled with explanation; disk check before model download. All heavy jobs are background, cancellable, and resumable.

---

## 17. Testing requirements for models

1. **Unit tests:** indicator reference values; feature builder timestamps; score/confidence transforms; calibration functions; deadband label logic; split arithmetic (embargo, chronological order); transformation formulas for Kronos statistics with fixture paths; metric calculations (Brier, ECE, QLIKE, RankIC, DM test) against hand-computed values.
2. **Leakage tests:** planted future feature aborts dataset build; truncated-data decision equality; no test-window calibration; no live-outcome training; chronological splits only.
3. **Fixture tests:** tiny synthetic dataset trains C-LR/C-XGB/C-LGBM and reproduces metrics with fixed seed; GARCH/HAR fit on deterministic synthetic series; Kronos worker tested with a stub runtime (no torch in CI); FinBERT adapter tested with a stub classifier and license gate.
4. **Calibration tests:** known synthetic probabilities produce known reliability curves; conformal coverage on exchangeable synthetic data is near nominal; Kronos factor update math.
5. **Promotion/rollback tests:** rule boundaries (margin, p-value, baseline floor, calibration gate, majority-class floor); no auto-promote in Beginner; rollback restores champion.
6. **Skill gate tests:** synthetic ledger outcomes trigger zero-weight, partial weight, restore; banners and audit records.
7. **Robustness tests:** missing features/data → coverage drop (no crash, no silent zero); corrupted artifact → refuse load; library version mismatch → refuse; OOM/timeout in worker → FAILED with others continuing; NaN/inf inputs rejected; zero/negative prices rejected; empty news set neutral.
8. **Determinism tests:** seeds fixed; repeated inference matches within tolerance; dataset hash stable for same inputs.
9. **Model comparison test:** fixture world with planted signal/noise models produces the expected ranking and warnings; small samples warn.
10. **Opt-in live smoke tests (not CI):** one real Kronos-mini short forecast (shape/stats only, not accuracy); one FinBERT headline if enabled; one real GARCH fit. Tagged `live`.
11. **Performance tests:** inference and training budgets from section 16 measured on the reference profile; failures reported.
12. **UI tests:** model card, scoreboard links, limits text, license display for FinBERT, download/license/disk dialogs, skill-gate banner, calibration labels ("calibrated spread", never "80% confidence").

---

## 18. Known failure modes and safeguards

| Failure mode | Model(s) | Safeguard |
|---|---|---|
| Direction near coin flip | Kronos, all classifiers in efficient markets | Baselines, skill gate, honest scoreboards, no single-model BUY |
| Overconfident probabilities | Boosted trees, Kronos paths | Validation-only calibration, ECE checks, confidence penalty, small-sample floors |
| Too-narrow forecast intervals | Kronos (documented), quantile models | Multiplicative calibration / conformal correction, coverage monitoring |
| Mean-reversion pull in daily forecasts | Kronos issue #422 | Independent evaluation on daily bars, documented limit, weight gate, do not use raw paths as targets |
| Timestamp misuse | Kronos upstream issue | App builds future timestamps from calendar; dedicated tests |
| Fine-tuning collapse | Kronos fine-tune, boosted trees | Frozen test window, comparison to parent and baselines, anti-collapse checks, no auto-promote |
| Overfitting / p-hacking | All ML | Small grids, chronological splits, embargo, frozen test, pre-registered metrics, OOS reuse flag, multiple-comparison note |
| Survivorship bias | Historical ML and backtests | Delisted handling if data present, explicit warning when using today's universe |
| Look-ahead leakage | Features, labels, fundamentals, news | DataView cut-off, known_at assertions, event-time alignment, automated tests |
| Class imbalance (FLAT dominates) | Direction classifiers | Class weights, balanced accuracy, majority-class floor, report per-class metrics |
| Regime shift / drift | All ML | Rolling performance, calibration drift, PSI optional, retraining triggers, fallback champion |
| Sarcasm/negation misread | S-LEX, VADER, FinBERT | Human-labeled eval set, plain limits shown, labeled headlines, coverage gating |
| False CRITICAL news flags | Event classifier | Precision threshold for overrides; otherwise WARNING evidence only |
| GARCH non-convergence | V-GARCH/GJR | Fall back to V-EWMA with reason; bounded optimizer settings; timeout |
| XGBoost/LightGBM version drift | Boosted models | Pinned versions, load-time check, artifact metadata; no silent prediction |
| FinBERT license breach in distribution | S-FINBERT | Optional, user-downloaded, excluded from distributable builds, license shown |
| Torch missing/crash/CPU too slow | Kronos | Optional group, separate worker, timeouts, CPU-only default mini, clear errors, other models continue |
| Small data on day one | All ML | Minimum sample gates, baselines-only mode, honest empty scoreboards |
| User over-trust in model output | All | Plain labels ("forecast is uncertain"), explanation limits, model cards, calibration wording, no certainty language |

---

## 19. Open research questions (tracked experiments)

1. Does XGBoost beat LightGBM and logistic regression out of sample after costs on Indian stocks and CoinDCX pairs? (Pre-registered comparison on frozen windows.)
2. Do technical sub-scores add incremental RankIC over price momentum alone? Which are redundant?
3. Does sentiment add information beyond price over 1–5 days, and does lexicon or FinBERT score better on the local labeled set?
4. Does a Kronos-implied uncertainty signal beat V-HAR on QLIKE? (Likely no per literature; test locally.)
5. Does fine-tuned Kronos-small beat zero-shot Kronos-mini and baselines on the local market and horizon, or show collapse?
6. Are regime-conditioned models (separate models for high/low volatility regimes) better than one pooled model with regime features?
7. Do fundamental scores add value over medium horizons when combined with technical timing, and does F-ML beat F-SCORE?
8. Optimal deadbands and horizons per market (test sensitivity; watch for overfitting).
9. Does the HMM regime add anything over the rule-based regime in decision quality or drawdown?
10. Calibration stability: how often do calibrators need refitting across volatility regimes?

Each experiment must be pre-registered in the evaluation harness header, run on frozen windows, and stored with the comparison report; negative results stay in the log.

---

## 20. Traceability

| Requirement / architecture area | This document |
|---|---|
| Kronos integration, limits, fine-tuning | Section 4; architecture 11; DB 5.7, 5.8 |
| Technical analysis models | Section 5; requirements 7.1 |
| Fundamental analysis | Section 6; requirements 7.2 |
| News sentiment analysis | Section 7; requirements 7.3 |
| Volatility forecasting | Section 8 |
| Trend / regime classification | Sections 9, 10 |
| XGBoost and other ML models | Sections 9.2, 10 |
| Model comparison | Section 11 |
| Model calibration | Section 12 |
| Training and validation | Section 13; architecture 12, 19 |
| Model versioning | Section 14; DB 5.8 |
| Pretrained vs local vs from scratch | Section 3 |
| Independent evaluation of all models | Sections 4.6, 5.4, 6.2, 7.3, 8.4, 11 |
| Runtime, resources, packaging | Section 16; architecture 28 |
| Testing | Section 17; requirements 17; architecture 27 |
| Risks and safeguards | Section 18 |

**End of AI_MODELS_SPECIFICATION.md**

