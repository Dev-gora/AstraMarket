"""Phase 1 tests: AstraMarket rename, five-item navigation and removed features."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from app.adapters.data import providers as providers_adapter
from app.config import load_settings
from app.main import create_app

ROOT = Path(__file__).resolve().parent.parent


def test_index_and_health_use_the_new_name() -> None:
    with TemporaryDirectory() as tmp:
        app = create_app(db_path=Path(tmp) / "p1.db", token="t1", settings=load_settings())
        with TestClient(app) as client:
            html = client.get("/").text
            assert "AstraMarket" in html and "Financer" not in html
            health = client.get("/api/health").json()
            assert health["status"] == "ok" and health["paper_only"] is True
        app.state.db.close()

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.lstrip().startswith("# AstraMarket")


def test_navigation_has_five_main_items() -> None:
    js = (ROOT / "app" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    nav_block = js[js.index("const NAV = [") : js.index("function renderNav")]
    for label in ("Live", "Today", "Stocks", "Intraday and F&O", "My Portfolio", "Learn and Practice"):
        assert f'"{label}"' in nav_block, label
    for gone in ("Mutual Funds", "Cryptocurrency", "IPO & New Listings", "ETFs", "Dividend Stocks", "Value Stocks", "High-Growth Companies"):
        assert f'"{gone}"' not in nav_block, gone
    assert "Advanced" in js and "#/settings/advanced" in js


def test_removed_features_are_gone_from_routes_and_providers() -> None:
    with TemporaryDirectory() as tmp:
        app = create_app(db_path=Path(tmp) / "p2.db", token="t2", settings=load_settings())
        with TestClient(app) as client:
            headers = {"X-App-Token": "t2"}
            for path in ("/api/mutual-funds", "/api/ipos"):
                assert client.get(path, headers=headers).status_code == 404, path
            for path in ("/api/mutual-funds/refresh", "/api/ipos/refresh"):
                assert client.post(path, headers=headers, json={}).status_code == 404, path
            for view in ("crypto", "etfs", "dividends", "high_growth", "value", "indices"):
                r = client.get(f"/api/discover?view={view}", headers=headers)
                assert r.status_code == 400 and r.json()["error"]["code"] == "BAD_VIEW", view
        app.state.db.close()

    keys = {p["key"] for p in providers_adapter.provider_list()["providers"]}
    assert "amfi_nav" not in keys and "nse_ipo" not in keys and "coindcx" not in keys
    limits = " ".join(providers_adapter.COVERAGE_LIMITS).lower()
    assert "mutual fund" not in limits and "ipo" not in limits
