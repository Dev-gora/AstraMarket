# Rules and risk (short)

- No real order placement. All trades are simulated paper trades. The optional Angel One login
  reads market data only and cannot place, change or cancel an order.
- Every price is labelled with its data type (end of day, LIVE, DELAYED or REPLAY) and its date
  or time.
- A score, confidence or conviction is **not** a chance of profit. Never show it as one.
- No "guaranteed" wording anywhere. A stop-loss is a planned exit, not a cap on loss:
  a price gap can make the real loss larger.
- Default risk per trade is 1% of your capital. The app warns on oversized or concentrated
  positions.
- The Intraday and F&O tab is for watching and paper practice only. It carries a clear risk
  warning and gives no option-buying tips.
- A forecast model is shown as a signal input only after it passes the promotion gate on
  unseen data after costs. Otherwise it is marked research or unproven.
- Keys go in `.env` or the local data folder, never in git and never in logs.
- Every saved pick, forecast and outcome is append-only and scored later against real later
  bars.

## Live screen money rules

- Ideas are ranked by signal quality (out of 100) and reward-to-risk **after** costs. An idea needs
  quality 55+ and net reward-to-risk 1.5+.
- If nothing qualifies, the screen shows no idea. It never fills the list with weak ideas.
- Position size comes from your capital and your risk per trade. One idea can use at most 20% of
  your capital. Rupees at risk include the cost estimate.
- No new intraday entries after 2:45 PM IST. Open ideas get a notice to close before the broker
  square-off at about 3:15 PM.
- Daily loss limit: when the paper idea log loses 2% of your capital in a day, no new ideas show.
- Every idea is marked **PRACTICE ONLY** until the rule has a tested record. Every live idea is
  logged with its result in R (risk units) and rupees.
- An old feed (more than 45 seconds), a feed that is told to slow down, a failed feed or a closed
  market hides new ideas and shows the reason.
