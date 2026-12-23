# Rules and risk (short)

- No real order placement. No broker connection. All trades are simulated paper trades.
- Every price is labelled with its data type (end of day today; LIVE or DELAYED later) and
  its date or time.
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
