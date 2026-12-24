"""Local FastAPI application. Loopback only, per-launch token, strict browser security headers."""

from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .adapters.database import Database, StorageError
from .config import default_data_dir, load_settings
from .core import picks as picks_core
from .core.models import iso, utcnow
from .core.paper import PaperError
from .adapters.data import providers as providers_adapter
from .live import service as live_service
from .services import (
    backup_service,
    explain_service,
    explore_service,
    fundamentals_service,
    market_data_service,
    search_service,
    model_service,
    news_service,
    paper_service,
    picks_service,
    profile_service,
    replay_service,
    scan_service,
    screener_service,
)
from .services.profile_service import ProfileError
from .services.risk_service import RiskInputError, calculate_risk

WEB_DIR = Path(__file__).resolve().parent / "web"
ALLOWED_HOSTNAMES = {"127.0.0.1", "localhost", "testserver"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class RiskRequest(BaseModel):
    entry: str
    atr: str
    market: str = "IN_STOCK"
    structure_stop: str | None = None
    resistances: list[str] | None = None
    capital: str | None = None
    risk_pct: str | None = None
    include_costs_in_budget: bool | None = None
    tick: str | None = None
    step: str | None = None


class OrderRequest(BaseModel):
    account_id: str
    instrument_id: str
    side: str
    quantity: str
    price: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=120)
    stop: str | None = None
    target_1: str | None = None
    target_2: str | None = None


class PositionPlanRequest(BaseModel):
    account_id: str
    instrument_id: str
    stop: str | None = None
    target_1: str | None = None
    target_2: str | None = None


class PicksRefreshRequest(BaseModel):
    run_scan: bool = True


class EraseRequest(BaseModel):
    confirm: str


class ProfileRequest(BaseModel):
    available_cash_inr: str | None = None
    available_cash_usdt: str | None = None
    protected_savings: str | None = None
    monthly_investment: str | None = None
    risk_tolerance: str | None = None
    notes: str | None = None


class HoldingRequest(BaseModel):
    symbol: str
    quantity: str
    avg_cost: str
    market: str | None = None
    name: str | None = None
    bought_on: str | None = None
    notes: str | None = None


class WatchlistRequest(BaseModel):
    name: str


class WatchlistItemRequest(BaseModel):
    watchlist_id: str | None = None
    instrument_id: str


class DataUpdateRequest(BaseModel):
    years: float | None = None
    limit: int | None = None
    include_stocks: bool = True


class TrainRequest(BaseModel):
    markets: list[str] | None = None
    horizons: list[int] | None = None
    algorithm: str = "auto"


class ReplayRequest(BaseModel):
    start_date: str | None = None
    end_date: str | None = None
    step_bars: int = 5
    markets: list[str] | None = None
    horizons: list[int] | None = None
    limit_instruments: int | None = None


class NewsRefreshRequest(BaseModel):
    instrument_id: str
    limit: int = 8


class LiveKeysRequest(BaseModel):
    broker: str = "angel"
    api_key: str | None = Field(default=None, max_length=400)
    client_code: str | None = Field(default=None, max_length=80)
    mpin: str | None = Field(default=None, max_length=40)
    totp_secret: str | None = Field(default=None, max_length=200)


class LiveModeRequest(BaseModel):
    mode: str = "free"


class LiveForgetRequest(BaseModel):
    broker: str | None = None


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(
    *,
    db_path: str | Path | None = None,
    token: str | None = None,
    settings: dict[str, Any] | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    path = Path(db_path) if db_path else default_data_dir() / "financer.db"
    token = token or secrets.token_urlsafe(24)
    app = FastAPI(title="AstraMarket", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db_path = path
    app.state.db = Database(path)
    app.state.token = token
    app.state.settings = settings

    def db(request: Request) -> Database:
        return request.app.state.db

    def require_token(request: Request, x_app_token: str | None = Header(default=None)) -> None:
        supplied = x_app_token or request.query_params.get("token")
        if not supplied or not hmac.compare_digest(supplied, request.app.state.token):
            raise ApiError(401, "AUTH_REQUIRED", "A valid launch token is required")

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        host = request.headers.get("host", "")
        hostname = urlparse(f"//{host}").hostname or ""
        if hostname not in ALLOWED_HOSTNAMES:
            return _err(403, "HOST_NOT_ALLOWED", "This app only accepts local connections")
        origin = request.headers.get("origin")
        if origin:
            o = urlparse(origin)
            if o.hostname not in ALLOWED_HOSTNAMES:
                return _err(403, "ORIGIN_NOT_ALLOWED", "Cross-site requests are not allowed")
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            ctype = request.headers.get("content-type", "")
            if request.headers.get("content-length", "0") != "0" and "application/json" not in ctype:
                return _err(415, "JSON_REQUIRED", "Send requests as JSON")
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
        return _err(exc.status, exc.code, exc.message)

    @app.exception_handler(PaperError)
    async def paper_error_handler(_: Request, exc: PaperError) -> JSONResponse:
        status = 400 if exc.code not in ("ACCOUNT_NOT_FOUND", "INSTRUMENT_NOT_FOUND") else 404
        return _err(status, exc.code, exc.message)

    @app.exception_handler(RiskInputError)
    async def risk_error_handler(_: Request, exc: RiskInputError) -> JSONResponse:
        return _err(400, exc.code, exc.message)

    @app.exception_handler(backup_service.BackupError)
    async def backup_error_handler(_: Request, exc: backup_service.BackupError) -> JSONResponse:
        return _err(400, exc.code, exc.message)

    @app.exception_handler(ProfileError)
    async def profile_error_handler(_: Request, exc: ProfileError) -> JSONResponse:
        status = 404 if exc.code.endswith("NOT_FOUND") else 400
        return _err(status, exc.code, exc.message)

    @app.exception_handler(StorageError)
    async def storage_error_handler(_: Request, exc: StorageError) -> JSONResponse:
        return _err(500, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _err(422, "BAD_REQUEST", "The request body is not valid")

    @app.exception_handler(Exception)
    async def generic_error_handler(_: Request, exc: Exception) -> JSONResponse:
        # Never leak stack traces or secrets in responses.
        return _err(500, "INTERNAL_ERROR", "Something went wrong inside the app. Check the local log.")

    # ------------------------------------------------------------------ public shell
    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__, "paper_only": True}

    if (WEB_DIR / "static").exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")

    # ------------------------------------------------------------------ status and data
    @app.get("/api/status", dependencies=[Depends(require_token)])
    async def status(request: Request) -> dict[str, Any]:
        d = db(request)
        inst_count = d.query_one("SELECT COUNT(*) AS n FROM instruments")["n"]
        candle_count = d.query_one("SELECT COUNT(*) AS n FROM candles")["n"]
        last_bar = d.query_one("SELECT MAX(open_time) AS t FROM candles")
        active = d.query_one("SELECT COUNT(*) AS n FROM prediction_status WHERE status='ACTIVE'")["n"]
        source_rows = d.query("SELECT source, status, last_success_at, last_error FROM source_health ORDER BY source")
        demo = d.query_one("SELECT COUNT(*) AS n FROM instruments WHERE metadata_json LIKE '%\"demo\": true%'")["n"] > 0
        return {
            "version": __version__,
            "paper_only": True,
            "instruments": inst_count,
            "candles": candle_count,
            "data_as_of": last_bar["t"] if last_bar else None,
            "active_recommendations": active,
            "demo_data_present": demo,
            "demo_disclaimer": "DEMO_SYNTHETIC data is generated for practice only. It is not real market data.",
            "sources": source_rows,
            "validation": {
                "probability_available": False,
                "reason": "No calibrated model has at least 30 scored outcomes.",
            },
            "as_of_server_time": iso(utcnow()),
        }

    @app.get("/api/settings", dependencies=[Depends(require_token)])
    async def get_settings(request: Request) -> dict[str, Any]:
        return request.app.state.settings

    @app.post("/api/demo/load", dependencies=[Depends(require_token)])
    async def load_demo(request: Request) -> dict[str, Any]:
        result = scan_service.load_demo_data(db(request))
        return result

    @app.get("/api/instruments", dependencies=[Depends(require_token)])
    async def instruments(request: Request) -> dict[str, Any]:
        rows = db(request).query(
            "SELECT id, market, exchange, symbol, name, currency, status, sector, metadata_json FROM instruments ORDER BY symbol"
        )
        for r in rows:
            meta = json.loads(r.pop("metadata_json") or "{}")
            r["data_origin"] = "DEMO_SYNTHETIC" if meta.get("demo") else None
        return {"instruments": rows}

    # ------------------------------------------------------------------ scans and recommendations
    @app.post("/api/scan", dependencies=[Depends(require_token)])
    async def scan(request: Request) -> dict[str, Any]:
        d = db(request)
        if d.query_one("SELECT COUNT(*) AS n FROM instruments")["n"] == 0:
            raise ApiError(400, "NO_DATA", "No instruments are stored. Load demo data or import real data first.")
        result = scan_service.run_scan(d, request.app.state.settings)
        return result

    @app.get("/api/recommendations", dependencies=[Depends(require_token)])
    async def recommendations(request: Request) -> dict[str, Any]:
        items = scan_service.latest_recommendations(db(request))
        return {"recommendations": items, "paper_only": True}

    @app.get("/api/recommendations/{prediction_id}", dependencies=[Depends(require_token)])
    async def recommendation_detail(prediction_id: str, request: Request) -> dict[str, Any]:
        item = scan_service.prediction_detail(db(request), prediction_id)
        if not item:
            raise ApiError(404, "NOT_FOUND", "Recommendation not found")
        return item

    # ------------------------------------------------------------------ risk calculator
    @app.post("/api/risk/calculate", dependencies=[Depends(require_token)])
    async def risk_calc(body: RiskRequest, request: Request) -> dict[str, Any]:
        payload = body.model_dump(exclude_none=True)
        return calculate_risk(payload, request.app.state.settings)

    # ------------------------------------------------------------------ paper trading
    @app.get("/api/paper/accounts", dependencies=[Depends(require_token)])
    async def paper_accounts(request: Request) -> dict[str, Any]:
        accounts = paper_service.ensure_main_accounts(db(request), request.app.state.settings)
        return {"accounts": accounts, "paper_only": True, "note": paper_service.PAPER_ONLY_NOTE}

    @app.get("/api/paper/accounts/{account_id}", dependencies=[Depends(require_token)])
    async def paper_account_detail(account_id: str, request: Request) -> dict[str, Any]:
        d = db(request)
        accounts = paper_service.ensure_main_accounts(d, request.app.state.settings)
        account = next((a for a in accounts if a["id"] == account_id), None)
        if not account:
            raise ApiError(404, "ACCOUNT_NOT_FOUND", "Paper account was not found")
        positions = paper_service.positions_view(d, account_id)
        invested = sum((float(p["market_value"]) for p in positions), 0.0)
        return {
            "account": account,
            "positions": positions,
            "trades": paper_service.trades_view(d, account_id),
            "cash_ledger": paper_service.cash_ledger_view(d, account_id),
            "equity": str(round(float(account["cash"]) + invested, 2)),
            "paper_only": True,
            "note": paper_service.PAPER_ONLY_NOTE,
        }

    @app.post("/api/paper/orders", dependencies=[Depends(require_token)])
    async def paper_order(body: OrderRequest, request: Request) -> dict[str, Any]:
        d = db(request)
        paper_service.ensure_main_accounts(d, request.app.state.settings)
        result = paper_service.place_order(
            d,
            account_id=body.account_id,
            instrument_id=body.instrument_id,
            side=body.side,
            quantity=body.quantity,
            price=body.price,
            idempotency_key=body.idempotency_key,
        )
        if body.side.upper() == "BUY" and not result.get("replayed") and (body.stop or body.target_1 or body.target_2):
            try:
                plan = paper_service.set_position_plan(
                    d,
                    account_id=body.account_id,
                    instrument_id=body.instrument_id,
                    stop=body.stop,
                    target_1=body.target_1,
                    target_2=body.target_2,
                )
                result["position_plan"] = plan
            except PaperError as exc:
                result["position_plan_warning"] = exc.message
        return result

    @app.post("/api/paper/accounts/{account_id}/reset", dependencies=[Depends(require_token)])
    async def paper_reset(account_id: str, request: Request) -> dict[str, Any]:
        result = paper_service.reset_account(db(request), account_id)
        paper_service.ensure_main_accounts(db(request), request.app.state.settings)
        return result

    # ------------------------------------------------------------------ ledger and scoreboard
    @app.post("/api/ledger/evaluate", dependencies=[Depends(require_token)])
    async def ledger_evaluate(request: Request) -> dict[str, Any]:
        return scan_service.evaluate_predictions(db(request))

    @app.get("/api/ledger/scoreboard", dependencies=[Depends(require_token)])
    async def ledger_scoreboard(request: Request) -> dict[str, Any]:
        return scan_service.live_scoreboard(db(request))

    @app.get("/api/ledger/verify", dependencies=[Depends(require_token)])
    async def ledger_verify(request: Request) -> dict[str, Any]:
        return scan_service.ledger_verify(db(request))

    @app.get("/api/ledger/predictions", dependencies=[Depends(require_token)])
    async def ledger_predictions(request: Request) -> dict[str, Any]:
        rows = db(request).query(
            """
            SELECT p.id, p.instrument_id, i.symbol, p.label, p.context, p.as_of, p.horizon_label, p.horizon_bars,
                   p.eval_due_at, p.created_at, ps.status AS lifecycle_status,
                   o.outcome, o.status_code, o.return_pct, o.return_r
            FROM predictions p
            JOIN instruments i ON i.id = p.instrument_id
            LEFT JOIN prediction_status ps ON ps.prediction_id = p.id
            LEFT JOIN outcomes o ON o.prediction_id = p.id AND o.kind='FINAL'
            ORDER BY p.rowid DESC LIMIT 200
            """
        )
        return {"predictions": rows}

    # ------------------------------------------------------------------ platform: dashboard, profile, holdings, watchlists
    @app.get("/api/dashboard", dependencies=[Depends(require_token)])
    async def dashboard(request: Request) -> dict[str, Any]:
        return screener_service.dashboard(db(request), request.app.state.settings)

    @app.get("/api/profile", dependencies=[Depends(require_token)])
    async def get_profile(request: Request) -> dict[str, Any]:
        return profile_service.get_profile(db(request))

    @app.put("/api/profile", dependencies=[Depends(require_token)])
    async def put_profile(body: ProfileRequest, request: Request) -> dict[str, Any]:
        return profile_service.update_profile(db(request), body.model_dump(exclude_none=True))

    @app.get("/api/holdings", dependencies=[Depends(require_token)])
    async def get_holdings(request: Request) -> dict[str, Any]:
        return {"holdings": profile_service.list_holdings(db(request)), "paper_only": True}

    @app.post("/api/holdings", dependencies=[Depends(require_token)])
    async def post_holding(body: HoldingRequest, request: Request) -> dict[str, Any]:
        return profile_service.add_holding(db(request), body.model_dump())

    @app.delete("/api/holdings/{holding_id}", dependencies=[Depends(require_token)])
    async def delete_holding(holding_id: str, request: Request) -> dict[str, Any]:
        if not profile_service.delete_holding(db(request), holding_id):
            raise ApiError(404, "HOLDING_NOT_FOUND", "Holding was not found")
        return {"deleted": True}

    @app.get("/api/watchlists", dependencies=[Depends(require_token)])
    async def get_watchlists(request: Request) -> dict[str, Any]:
        return {"watchlists": profile_service.list_watchlists(db(request))}

    @app.post("/api/watchlists", dependencies=[Depends(require_token)])
    async def post_watchlist(body: WatchlistRequest, request: Request) -> dict[str, Any]:
        return profile_service.create_watchlist(db(request), body.name)

    @app.delete("/api/watchlists/{watchlist_id}", dependencies=[Depends(require_token)])
    async def delete_watchlist(watchlist_id: str, request: Request) -> dict[str, Any]:
        if not profile_service.delete_watchlist(db(request), watchlist_id):
            raise ApiError(404, "WATCHLIST_NOT_FOUND", "Watchlist was not found")
        return {"deleted": True}

    @app.post("/api/watchlists/items", dependencies=[Depends(require_token)])
    async def post_watchlist_item(body: WatchlistItemRequest, request: Request) -> dict[str, Any]:
        return profile_service.add_watchlist_item(db(request), body.watchlist_id or "wl_default", body.instrument_id)

    @app.delete("/api/watchlists/{watchlist_id}/items/{instrument_id}", dependencies=[Depends(require_token)])
    async def delete_watchlist_item(watchlist_id: str, instrument_id: str, request: Request) -> dict[str, Any]:
        removed = profile_service.remove_watchlist_item(db(request), watchlist_id, instrument_id)
        return {"removed": removed}

    @app.get("/api/search", dependencies=[Depends(require_token)])
    async def search(request: Request, q: str = "") -> dict[str, Any]:
        return search_service.universal_search(db(request), q)

    @app.get("/api/search/suggestions", dependencies=[Depends(require_token)])
    async def search_suggestions(request: Request) -> dict[str, Any]:
        return search_service.suggestions(db(request))

    # ------------------------------------------------------------------ market research
    @app.get("/api/market/instruments", dependencies=[Depends(require_token)])
    async def market_instruments(request: Request) -> dict[str, Any]:
        return {"instruments": screener_service.enrich_instruments(db(request))}

    @app.get("/api/market/movers", dependencies=[Depends(require_token)])
    async def market_movers(request: Request) -> dict[str, Any]:
        return screener_service.movers(db(request))

    @app.get("/api/market/sectors", dependencies=[Depends(require_token)])
    async def market_sectors(request: Request) -> dict[str, Any]:
        return {"sectors": screener_service.sector_performance(db(request))}

    @app.get("/api/market/regime", dependencies=[Depends(require_token)])
    async def market_regime(request: Request) -> dict[str, Any]:
        return screener_service.market_regime(db(request))

    @app.get("/api/screener", dependencies=[Depends(require_token)])
    async def screener(request: Request) -> dict[str, Any]:
        return screener_service.screen(db(request), dict(request.query_params))

    @app.get("/api/compare", dependencies=[Depends(require_token)])
    async def compare(request: Request, ids: str = "") -> dict[str, Any]:
        wanted = [x.strip() for x in ids.split(",") if x.strip()]
        return screener_service.compare(db(request), wanted, request.app.state.settings)

    @app.get("/api/assets/{instrument_id}", dependencies=[Depends(require_token)])
    async def asset_detail(instrument_id: str, request: Request, range: str = "1y") -> dict[str, Any]:
        data = screener_service.asset_overview(db(request), instrument_id, request.app.state.settings, range_key=range)
        if not data:
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        return data

    @app.get("/api/assets/{instrument_id}/candles", dependencies=[Depends(require_token)])
    async def asset_candles(instrument_id: str, request: Request, range: str = "1y") -> dict[str, Any]:
        row = db(request).query_one("SELECT id, symbol FROM instruments WHERE id=?", (instrument_id,))
        if not row:
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        return {"instrument_id": instrument_id, "symbol": row["symbol"], "range": range, "candles": screener_service.candles_slice(db(request), instrument_id, range)}

    @app.get("/api/portfolio", dependencies=[Depends(require_token)])
    async def get_portfolio(request: Request, currency: str | None = None) -> dict[str, Any]:
        return profile_service.portfolio(db(request), request.app.state.settings, currency=currency)

    @app.get("/api/news", dependencies=[Depends(require_token)])
    async def get_news(request: Request, instrument_id: str | None = None, limit: int = 20) -> dict[str, Any]:
        if instrument_id:
            return news_service.get_news(db(request), instrument_id, limit=min(limit, 50))
        return {"items": news_service.latest_news(db(request), limit=min(limit, 100)), "note": "Headlines come from Google News RSS. Tone is a keyword score."}

    @app.post("/api/news/refresh", dependencies=[Depends(require_token)])
    async def refresh_news(body: NewsRefreshRequest, request: Request) -> dict[str, Any]:
        d = db(request)
        row = d.query_one("SELECT * FROM instruments WHERE id=?", (body.instrument_id,))
        if not row:
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        inst = scan_service.row_to_instrument(row)
        return news_service.refresh_news(d, inst, limit=min(body.limit, 20))

    # ------------------------------------------------------------------ real data, models, replay
    @app.post("/api/data/update", dependencies=[Depends(require_token)])
    async def data_update(body: DataUpdateRequest, request: Request) -> dict[str, Any]:
        result = market_data_service.update_market_data(
            db(request),
            request.app.state.settings,
            years=body.years or 10.0,
            include_stocks=body.include_stocks,
            limit=body.limit,
        )
        if body.limit is None and result.get("status") in ("DONE", "PARTIAL"):
            # New daily bars can change the view: evaluate open picks and build a new pick run.
            try:
                result["picks"] = picks_service.refresh_picks(db(request), request.app.state.settings)
            except Exception as exc:  # data update result stays valid even if picks fail
                result["picks"] = {"status": "FAILED", "error": str(exc)}
        return result

    @app.get("/api/data/status", dependencies=[Depends(require_token)])
    async def data_status(request: Request) -> dict[str, Any]:
        return market_data_service.data_status(db(request))

    @app.post("/api/models/train", dependencies=[Depends(require_token)])
    async def train_models(body: TrainRequest, request: Request) -> dict[str, Any]:
        markets = tuple(body.markets) if body.markets else ("IN_STOCK",)
        horizons = tuple(body.horizons) if body.horizons else model_service.HORIZONS
        return model_service.train_all(db(request), request.app.state.settings, markets=markets, horizons=horizons, algorithm=body.algorithm)

    @app.get("/api/models", dependencies=[Depends(require_token)])
    async def get_models(request: Request) -> dict[str, Any]:
        return {"versions": model_service.list_versions(db(request), limit=100), "promotions": model_service.promotions(db(request))}

    @app.get("/api/models/performance", dependencies=[Depends(require_token)])
    async def model_performance(request: Request) -> dict[str, Any]:
        return model_service.performance(db(request))

    @app.get("/api/models/predictions", dependencies=[Depends(require_token)])
    async def model_predictions(request: Request, instrument_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        return {"predictions": model_service.forecast_history(db(request), instrument_id=instrument_id, limit=min(limit, 500))}

    @app.post("/api/replay/run", dependencies=[Depends(require_token)])
    async def replay_run(body: ReplayRequest, request: Request) -> dict[str, Any]:
        return replay_service.run_replay(
            db(request),
            request.app.state.settings,
            start_date=body.start_date or replay_service.DEFAULT_START,
            end_date=body.end_date,
            step_bars=body.step_bars,
            markets=tuple(body.markets) if body.markets else ("IN_STOCK",),
            horizons=tuple(body.horizons) if body.horizons else (5,),
            limit_instruments=body.limit_instruments,
        )

    @app.get("/api/replay/runs", dependencies=[Depends(require_token)])
    async def replay_runs(request: Request) -> dict[str, Any]:
        return {"runs": replay_service.list_runs(db(request))}

    @app.get("/api/replay/predictions", dependencies=[Depends(require_token)])
    async def replay_predictions(request: Request, run_id: str | None = None, instrument_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        return {
            "predictions": replay_service.run_predictions(
                db(request), run_id=run_id, instrument_id=instrument_id, limit=min(limit, 500)
            )
        }

    @app.post("/api/paper/positions/plan", dependencies=[Depends(require_token)])
    async def paper_position_plan(body: PositionPlanRequest, request: Request) -> dict[str, Any]:
        return paper_service.set_position_plan(
            db(request),
            account_id=body.account_id,
            instrument_id=body.instrument_id,
            stop=body.stop,
            target_1=body.target_1,
            target_2=body.target_2,
        )

    # ------------------------------------------------------------------ discovery and research
    @app.get("/api/discover", dependencies=[Depends(require_token)])
    async def discover(request: Request, view: str = "stocks") -> dict[str, Any]:
        try:
            return explore_service.discover(db(request), view, dict(request.query_params))
        except ValueError as exc:
            raise ApiError(400, "BAD_VIEW", str(exc)) from exc

    @app.get("/api/providers", dependencies=[Depends(require_token)])
    async def providers(request: Request) -> dict[str, Any]:
        return {**providers_adapter.provider_list(), "coverage": explore_service.coverage(db(request))}

    @app.get("/api/assets/{instrument_id}/explain", dependencies=[Depends(require_token)])
    async def asset_explain(instrument_id: str, request: Request) -> dict[str, Any]:
        data = explain_service.explain_asset(db(request), request.app.state.settings, instrument_id)
        if not data:
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        return data

    @app.get("/api/assets/{instrument_id}/fundamentals", dependencies=[Depends(require_token)])
    async def asset_fundamentals(instrument_id: str, request: Request) -> dict[str, Any]:
        d = db(request)
        row = d.query_one("SELECT id, metadata_json FROM instruments WHERE id=?", (instrument_id,))
        if not row:
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        last = d.query_one("SELECT close, open_time FROM candles WHERE instrument_id=? AND timeframe='1d' ORDER BY open_time DESC LIMIT 1", (instrument_id,))
        price = float(last["close"]) if last else None
        as_of = str(last["open_time"])[:10] if last else None
        return fundamentals_service.summary(d, instrument_id, price=price, as_of_day=as_of)

    @app.post("/api/assets/{instrument_id}/fundamentals/refresh", dependencies=[Depends(require_token)])
    async def asset_fundamentals_refresh(instrument_id: str, request: Request) -> dict[str, Any]:
        d = db(request)
        if not d.query_one("SELECT id FROM instruments WHERE id=?", (instrument_id,)):
            raise ApiError(404, "INSTRUMENT_NOT_FOUND", "Instrument was not found")
        try:
            return fundamentals_service.refresh_fundamentals(d, instrument_id)
        except Exception as exc:
            raise ApiError(502, "FUNDAMENTALS_SOURCE_ERROR", f"Could not load fundamentals: {exc}") from exc

    # ------------------------------------------------------------------ AI stock picks
    @app.post("/api/picks/refresh", dependencies=[Depends(require_token)])
    async def picks_refresh(request: Request, body: PicksRefreshRequest | None = None) -> dict[str, Any]:
        run_scan = body.run_scan if body is not None else True
        return picks_service.refresh_picks(db(request), request.app.state.settings, run_scan_first=run_scan)

    @app.post("/api/picks/evaluate", dependencies=[Depends(require_token)])
    async def picks_evaluate(request: Request) -> dict[str, Any]:
        return picks_service.evaluate_open_picks(db(request))

    @app.get("/api/picks", dependencies=[Depends(require_token)])
    async def get_picks(
        request: Request,
        strategy: str | None = None,
        action: str | None = None,
        horizon: str | None = None,
        risk: str | None = None,
        sector: str | None = None,
        min_confidence: float | None = None,
        min_conviction: float | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        q: str | None = None,
        limit: int = 200,
    ) -> dict[str, Any]:
        filters = {
            "strategy": strategy,
            "action": action,
            "horizon": horizon,
            "risk": risk,
            "sector": sector,
            "min_confidence": min_confidence,
            "min_conviction": min_conviction,
            "min_price": min_price,
            "max_price": max_price,
            "q": q,
            "limit": limit,
        }
        return picks_service.list_picks(db(request), request.app.state.settings, filters)

    @app.get("/api/picks/performance", dependencies=[Depends(require_token)])
    async def picks_performance(request: Request) -> dict[str, Any]:
        return picks_service.performance(db(request), request.app.state.settings)

    @app.get("/api/picks/strategies", dependencies=[Depends(require_token)])
    async def picks_strategies() -> dict[str, Any]:
        return {"strategies": picks_service.all_strategy_meta(), "data_freshness": picks_core.DATA_FRESHNESS, "data_note": picks_core.DATA_FRESHNESS_NOTE}

    @app.get("/api/picks/{pick_id}", dependencies=[Depends(require_token)])
    async def pick_detail(pick_id: str, request: Request) -> dict[str, Any]:
        item = picks_service.pick_detail(db(request), request.app.state.settings, pick_id)
        if not item:
            raise ApiError(404, "PICK_NOT_FOUND", "This stock pick was not found")
        return item

    # ------------------------------------------------------------------ live screen (market data only, paper only)
    @app.get("/api/live/snapshot", dependencies=[Depends(require_token)])
    async def live_snapshot(request: Request) -> dict[str, Any]:
        return live_service.snapshot(request.app.state.settings, db(request))

    @app.get("/api/live/chart", dependencies=[Depends(require_token)])
    async def live_chart(sym: str = "NIFTY", tf: str = "5m", date: str | None = None, m: int | None = None) -> dict[str, Any]:
        return live_service.chart(sym, tf, date, m)

    @app.get("/api/live/replay/dates", dependencies=[Depends(require_token)])
    async def live_replay_dates() -> dict[str, Any]:
        return live_service.replay_dates()

    @app.get("/api/live/replay", dependencies=[Depends(require_token)])
    async def live_replay(request: Request, date: str = "", m: int = 375) -> dict[str, Any]:
        try:
            return live_service.replay_frame(date, m, request.app.state.settings, db(request))
        except ValueError as exc:
            raise ApiError(400, "BAD_REPLAY", str(exc)) from exc

    @app.get("/api/live/source", dependencies=[Depends(require_token)])
    async def live_source() -> dict[str, Any]:
        return live_service.source_status()

    @app.post("/api/live/keys", dependencies=[Depends(require_token)])
    async def live_keys(body: LiveKeysRequest) -> dict[str, Any]:
        try:
            return live_service.save_keys({k: v for k, v in body.model_dump().items() if v is not None})
        except ValueError as exc:
            raise ApiError(400, "LIVE_KEYS", str(exc)) from exc

    @app.post("/api/live/mode", dependencies=[Depends(require_token)])
    async def live_mode(body: LiveModeRequest) -> dict[str, Any]:
        try:
            return live_service.set_mode(body.mode)
        except ValueError as exc:
            raise ApiError(400, "LIVE_MODE", str(exc)) from exc

    @app.post("/api/live/forget", dependencies=[Depends(require_token)])
    async def live_forget(body: LiveForgetRequest | None = None) -> dict[str, Any]:
        return live_service.forget_keys(body.broker if body else None)

    # ------------------------------------------------------------------ backup and privacy
    @app.post("/api/backup/export", dependencies=[Depends(require_token)])
    async def backup_export(request: Request) -> dict[str, Any]:
        d = db(request)
        backup_dir = Path(request.app.state.db_path).parent / "backups"
        return backup_service.export_backup(d, backup_dir)

    @app.post("/api/privacy/erase", dependencies=[Depends(require_token)])
    async def erase(body: EraseRequest, request: Request) -> dict[str, Any]:
        if body.confirm != "ERASE":
            raise ApiError(400, "CONFIRMATION_REQUIRED", "Type ERASE to confirm that all local data will be deleted")
        d: Database = request.app.state.db
        d.close()
        result = backup_service.erase_all_data(request.app.state.db_path)
        request.app.state.db = Database(request.app.state.db_path)
        return result

    return app


def main() -> None:
    import uvicorn

    from .logging_setup import setup_logging

    port = 8810
    settings = load_settings()
    app = create_app(settings=settings)
    data_dir = Path(app.state.db_path).parent
    log_path = setup_logging(data_dir)
    live_service.start_background(log=lambda message: print(f"[live] {message}", flush=True))
    print(f"AstraMarket {__version__} is starting (paper trading only).")
    print(f"Open this address in your browser: http://127.0.0.1:{port}/?token={app.state.token}")
    print(f"Data folder: {data_dir}")
    print(f"Log file: {log_path}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
