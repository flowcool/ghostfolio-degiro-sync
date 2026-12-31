"""Stock split proof and rolling reconciliation with synthetic data."""
from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
from types import SimpleNamespace
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
import requests

import ghostfolio_core as core
from ghostfolio_degiro_sync import app, degiro, ghostfolio, sync
from test_degiro_read import broker_http, credentials, response
from test_degiro_sync import activity_row
from test_prospective import MAPPING, QUOTES, cash_statement, evidence, prospective_account, sync_account
from test_rolling import rolling, state


@pytest.fixture
def split_account(rolling):
    config, snapshot, destination = deepcopy(rolling)
    snapshot["transactions"].clear()
    snapshot["cash_movements"].clear()
    add_pair(snapshot)
    snapshot["update"]["portfolio"]["value"][-1]["value"][-1]["value"] = 60
    destination["activities"]["activities"][0]["quantity"] = 60
    return config, snapshot, destination


def add_pair(snapshot, *, day="2026-01-02", legs=None):
    when = datetime.fromisoformat(day + "T10:00:00+00:00")
    cash_date = (when - timedelta(days=1)).isoformat()
    isin = snapshot["products"]["20"]["isin"]
    if legs is None:
        legs = [("S", -30, "3478", 104340), ("B", 60, "1739", -104340)]
    for index, (side, quantity, price, total) in enumerate(legs):
        snapshot["transactions"].append(dict(id=901 + index, productId=20,
            transactionTypeId=101, buysell=side, date=when.isoformat(), quantity=quantity,
            price=price, total=total, totalInBaseCurrency=total, fxRate=1, grossFxRate=1,
            autoFxFeeInBaseCurrency=0, totalFeesInBaseCurrency=0))
        integer, dot, decimals = price.partition(".")
        rendered_price = f"{int(integer):,}".replace(",", "\u202f") + ("," + decimals if dot else "")
        snapshot["cash_movements"].append(dict(id=911 + index, type="TRANSACTION",
            productId=20, date=cash_date, valueDate=cash_date, currency="USD", change=total,
            description=f"Ajustement fractionnement: {abs(quantity)} Lumen Orchard @ {rendered_price} USD ({isin})"))
    snapshot["account_report_csv"] = cash_statement(snapshot)


@pytest.mark.parametrize("defect", ["transaction", "cash", "extra", "duplicate_leg", "isin", "fractional_cash"])
def test_unproved_split_pair(split_account, defect):
    _, snapshot, _ = split_account
    cash = snapshot["cash_movements"]
    if defect == "transaction":
        snapshot["transactions"].pop()
    elif defect == "cash":
        cash.pop()
    elif defect == "extra":
        cash.append({**cash[0], "id": 913})
    elif defect == "duplicate_leg":
        cash[1] = {**cash[0], "id": 912}
    elif defect == "isin":
        cash[0]["description"] = cash[0]["description"].replace(snapshot["products"]["20"]["isin"], "JP0000007310")
    else:
        cash.append({**cash[0], "id": 913, "change": 2})
    snapshot["account_report_csv"] = cash_statement(snapshot)
    with pytest.raises(RuntimeError, match="^Unproved DEGIRO stock split$"):
        sync_account(split_account)


@pytest.mark.parametrize("mode", ["full_history", "prospective"])
def test_proven_pair_still_refused_outside_rolling(split_account, mode):
    config, snapshot, destination = split_account
    with pytest.raises(RuntimeError, match="incompatible execution financial fields"):
        sync.select_account_activities({**config, "sync_mode": mode}, snapshot,
            destination["account"], destination["activities"], {}, {},
            now=datetime.fromisoformat(snapshot["fetched_at"]))


@pytest.mark.parametrize("defect", ["incomplete_pair", "normal_trade"])
def test_unproved_split_pair_real_reader(split_account, credentials, monkeypatch, caplog, tmp_path, defect):
    _, snapshot, _ = split_account
    trades = snapshot["transactions"][:1]
    cash = snapshot["cash_movements"]
    if defect == "normal_trade":
        trades[0]["transactionTypeId"] = 71
        cash = []
    calls = broker_http(monkeypatch, "/transactions", response({"data": trades}))
    broker_send = requests.Session.send

    def send(session, request, **kwargs):
        path = urlsplit(request.url).path
        if path.endswith("/accountoverview"):
            return response({"data": {"cashMovements": cash}})
        if path.endswith("/products/info"):
            return response({"data": snapshot["products"]})
        return broker_send(session, request, **kwargs)

    monkeypatch.setattr(requests.Session, "send", send)
    output = tmp_path / "capture.json"
    assert app.main(["--read-only", "--from-date", "2026-01-01", "--to-date", "2026-01-04",
                     "--output", str(output)]) == 1
    assert "/logout;" in calls[-1][0].url
    assert not output.exists()
    if defect == "normal_trade":
        assert "incompatible execution financial fields" in caplog.text
        assert "feeInBaseCurrency/missing" in caplog.text
        assert "Unproved DEGIRO stock split" not in caplog.text
    else:
        assert "Unproved DEGIRO stock split" in caplog.text


@pytest.mark.parametrize("price,passes", [("17", True), ("17.02", False)])
def test_rounded_split_price(split_account, price, passes):
    _, snapshot, _ = split_account
    snapshot["transactions"].clear()
    snapshot["cash_movements"].clear()
    add_pair(snapshot, legs=[("S", -2, price, 34.01), ("B", 3, "11.34", -34.01)])
    if passes:
        assert sync_account(split_account)["proposed"] == []
    else:
        with pytest.raises(RuntimeError, match="Unproved DEGIRO stock split"):
            sync_account(split_account)


@pytest.mark.parametrize("day,cash_count,passes", [("13", 0, True), ("14", 0, False), ("13", 1, False)])
def test_split_window_edge(split_account, day, cash_count, passes):
    _, snapshot, _ = split_account
    snapshot["transactions"].clear()
    snapshot["cash_movements"].clear()
    add_pair(snapshot, day=f"2025-10-{day}")
    del snapshot["cash_movements"][cash_count:]
    snapshot["account_report_csv"] = cash_statement(snapshot)
    if passes:
        assert sync_account(split_account)["proposed"] == []
    else:
        with pytest.raises(RuntimeError, match="Unproved DEGIRO stock split"):
            sync_account(split_account)


def test_equal_raw_quantities(split_account, profile_sync):
    _, snapshot, destination = split_account
    before = deepcopy((snapshot, destination))
    result = sync_account(split_account)
    assert result["proposed"] == [] and result["rolling_verified"]
    assert (snapshot, destination) == before
    run, _, reads = profile_sync
    assert run()["proposed"] == []
    assert reads == ["/api/v1/account/target-a", "/api/v1/activities"]


@pytest.mark.parametrize("exact", [False, True])
def test_dry_run_split_report(split_account, rolling, exact):
    _, snapshot, destination = split_account
    fee = next(row for row in rolling[1]["cash_movements"] if row["id"] == 104)
    snapshot["cash_movements"].append(fee)
    snapshot["account_report_csv"] = cash_statement(snapshot)
    if exact:
        snapshot["_diagnostic_wire"] = [
            {"path": "/transactions", "body": json.dumps({"data": snapshot["transactions"]})},
            {"path": "/accountoverview", "body": json.dumps({"data": {"cashMovements": snapshot["cash_movements"]}})},
            {"path": "/products/info", "body": json.dumps({"data": snapshot["products"]})},
        ]
        destination["activities"]["_diagnostic_wire"] = json.dumps(destination["activities"])
    result = sync_account(split_account)
    assert [row["type"] for row in result["proposed"]] == ["FEE"]
    assert all(row["reason"] != "Source normalization unavailable" for row in result["reconciliation"])
    finding, = [row for row in result["reconciliation"] if (row["expected"] or {}).get("type") == "FEE"]
    assert finding["exact"] is exact
    assert result["accepted"] == []


@pytest.fixture
def profile_sync(monkeypatch, split_account):
    config, snapshot, destination = split_account
    reads = []
    now = datetime.now(ZoneInfo("Europe/Zurich"))
    shift = now.date() - datetime(2026, 1, 4).date()
    start = now.date() - timedelta(days=89)
    profiles = [{"date": (datetime(2026, 1, 2).date() + shift).isoformat(),
                 "numerator": 2, "denominator": 1}]
    monkeypatch.setattr(ghostfolio, "authenticate_ghostfolio", lambda *_: None)
    monkeypatch.setattr(core, "ghost_import_activities", lambda *_: pytest.fail("Unexpected POST"))
    monkeypatch.setattr(core, "ghost_update_cash_balance", lambda *_: pytest.fail("Unexpected PUT"))

    def run(*, profile=None, cli=False):
        source = deepcopy(snapshot)
        source.update(from_date=start.isoformat(), to_date=now.date().isoformat(),
                      fetched_at=now.isoformat(), fetch_started_at=(now - timedelta(seconds=1)).isoformat())
        for collection in ("transactions", "cash_movements"):
            for row in source[collection]:
                for key in ("date", "valueDate"):
                    if key in row:
                        row[key] = (datetime.fromisoformat(row[key]) + shift).isoformat()
        source["account_report_csv"] = cash_statement(source)
        monkeypatch.setattr(degiro, "read_degiro", lambda *args, **kwargs: source)

        def get(url):
            path = urlsplit(url).path
            reads.append(path)
            if path == "/api/v1/account/target-a":
                return response(destination["account"])
            if path == "/api/v1/activities":
                return response(destination["activities"])
            assert path == "/api/v1/asset-profiles/YAHOO/TEST"
            return response({"splits": profiles}) if profile is None else profile

        @contextmanager
        def transport(*_):
            yield SimpleNamespace(get=get)

        monkeypatch.setattr(ghostfolio, "ghost_transport", transport)
        monkeypatch.setattr(sync.config_module, "load_sync_config", lambda: (config, MAPPING, QUOTES))
        if cli:
            return app.main(["--sync", "--from-date", start.isoformat(), "--to-date", now.date().isoformat()])
        return sync.run_sync(start, now.date(), 90)

    return run, profiles, reads


def test_registered_forward_split(split_account, profile_sync):
    _, _, destination = split_account
    destination["activities"]["activities"][0]["quantity"] = 30
    before = deepcopy(destination)
    run, _, reads = profile_sync
    assert run()["proposed"] == []
    assert destination == before
    assert reads == ["/api/v1/account/target-a", "/api/v1/activities", "/api/v1/asset-profiles/YAHOO/TEST"]


REGISTER_SPLIT = "Register the stock split or correct its ratio on the Ghostfolio asset profile, then run again"


@pytest.mark.parametrize("body,status", [({"splits": []}, 200), ({}, 200), (None, 404)])
@pytest.mark.parametrize("sale", [None, "pending", "stored"])
def test_missing_split_registration(split_account, profile_sync, caplog, body, status, sale):
    _, _, destination = split_account
    run, _, _ = profile_sync
    destination["activities"]["activities"][0]["quantity"] = 30
    if sale:
        add_sale(split_account, 72)
    if sale == "stored":
        pending, = run()["proposed"]
        destination["activities"]["activities"].append(activity_row(pending, "stored-sale"))
        destination["activities"]["count"] += 1
    assert run(profile=response(body, status), cli=True) == 1
    assert REGISTER_SPLIT in caplog.text


def test_wrong_split_ratio(split_account, profile_sync):
    split_account[2]["activities"]["activities"][0]["quantity"] = 30
    run, profiles, _ = profile_sync
    profiles[0]["numerator"] = 3
    with pytest.raises(RuntimeError, match=REGISTER_SPLIT):
        run()


def test_pair_older_than_window(split_account, profile_sync):
    _, snapshot, destination = split_account
    snapshot["transactions"].clear()
    snapshot["cash_movements"].clear()
    destination["activities"]["activities"][0]["quantity"] = 30
    run, profiles, _ = profile_sync
    profiles[0]["date"] = (datetime.fromisoformat(profiles[0]["date"]) - timedelta(days=120)).date().isoformat()
    assert run()["proposed"] == []
    with pytest.raises(RuntimeError, match="Rolling broker holdings do not reconcile"):
        run(profile=response({}))


def add_sale(split_account, quantity):
    _, snapshot, destination = split_account
    destination["activities"]["activities"][0]["quantity"] = 48
    snapshot["update"]["portfolio"]["value"][-1]["value"][-1]["value"] = 96 - quantity
    sale = {**snapshot["transactions"][0], "id": 920, "transactionTypeId": 71,
            "date": "2026-01-03T10:00:00+00:00", "quantity": -quantity, "price": 2,
            "total": quantity * 2, "totalInBaseCurrency": quantity * 2, "feeInBaseCurrency": 0}
    snapshot["transactions"].append(sale)
    snapshot["cash_movements"].append({"id": 921, "type": "TRANSACTION", "productId": 20,
        "date": sale["date"], "valueDate": sale["date"], "currency": "USD", "change": sale["total"],
        "description": "Vente Lumen Orchard"})
    return snapshot


@pytest.mark.parametrize("quantity", [48, 72])
def test_sale_after_split(split_account, profile_sync, monkeypatch, quantity):
    add_sale(split_account, quantity)
    run, _, reads = profile_sync
    config, _, destination = split_account
    config["dry_run"] = False

    def importer(_, batch):
        assert [row["quantity"] for row in batch] == [quantity]
        destination["activities"]["activities"].append(activity_row(batch[0], "accepted-sale"))
        destination["activities"]["count"] += 1
        return batch, True

    monkeypatch.setattr(core, "ghost_import_activities", importer)
    monkeypatch.setattr(core, "ghost_update_cash_balance", lambda *_: True)
    assert len(run()["accepted"]) == 1
    assert reads[-1] == "/api/v1/asset-profiles/YAHOO/TEST"
    assert run()["proposed"] == []


def test_recover_interrupted_sale_after_split(split_account, profile_sync, monkeypatch):
    add_sale(split_account, 72)
    run, _, _ = profile_sync
    config, _, destination = split_account
    config["dry_run"] = False

    def interrupted(_, batch):
        destination["activities"]["activities"].append(activity_row(batch[0], "accepted-sale"))
        destination["activities"]["count"] += 1
        raise TimeoutError("Confirmation lost")

    monkeypatch.setattr(core, "ghost_import_activities", interrupted)
    with pytest.raises(RuntimeError, match="cash blocked"):
        run()
    assert state(config)["pending"]["kind"] == "import"
    monkeypatch.setattr(core, "ghost_import_activities", lambda *_: pytest.fail("Repeated POST"))
    monkeypatch.setattr(core, "ghost_update_cash_balance", lambda *_: True)
    assert run()["accepted"] == []
    assert state(config)["pending"] is None


def test_reverse_split_ratio(split_account, profile_sync):
    _, snapshot, destination = split_account
    snapshot["transactions"].clear()
    snapshot["cash_movements"].clear()
    add_pair(snapshot, legs=[("S", -3, "12", 36), ("B", 1, "36", -36)])
    destination["activities"]["activities"][0]["quantity"] = 180
    run, profiles, _ = profile_sync
    profiles[0].update(numerator=1, denominator=3)
    assert run()["proposed"] == []


@pytest.mark.parametrize("status,body,expected", [
    (403, {}, []), (404, None, []), (200, {}, []), (500, None, None),
    (200, {"splits": None}, None), (200, {"splits": [{}]}, None),
    (200, {"splits": [{"date": "2026-07-12", "numerator": 1.5, "denominator": 1}]}, None),
    (200, {"splits": [{"date": "2026-07-12", "numerator": True, "denominator": 1}]}, None),
    (200, {"splits": [{"date": "2026-07-12", "numerator": 1, "denominator": 0}]}, None),
    (200, {"splits": [{"date": "2026-02-31", "numerator": 1, "denominator": 2}]}, None),
])
def test_split_profile_transport(monkeypatch, status, body, expected):
    host = "https://portfolio.example"
    config = {"ghost_host": host, "ghost_token": "fixture-token", "dry_run": False}
    paths = []

    def send(_, request, **kwargs):
        assert request.method == "GET" and not kwargs["allow_redirects"]
        path = urlsplit(request.url).path
        paths.append(path)
        return response(body, status) if path.startswith("/api/v1/asset-profiles/") else response({"splits": []})

    monkeypatch.setattr(requests.Session, "send", send)
    with ghostfolio.ghost_transport(config, {"id": "target-a"}) as session:
        if expected is None:
            with pytest.raises(RuntimeError, match="Ghostfolio.*split"):
                ghostfolio.read_stock_splits(session, host, "TEST")
        else:
            assert ghostfolio.read_stock_splits(session, host, "TEST") == expected
        for method, path in (("GET", "/api/v1/asset/OTHER/TEST"), ("GET", "/api/v1/asset/YAHOO/TEST/more"),
                             ("GET", "/api%2Fv1%2Fasset%2FYAHOO%2FX"),
                             ("POST", "/api/v1/asset-profiles/YAHOO/TEST"), ("DELETE", "/api/v1/asset/YAHOO/TEST")):
            with pytest.raises(RuntimeError, match="approved sync boundary"):
                session.request(method, host + path)
    assert paths == ["/api/v1/asset-profiles/YAHOO/TEST"] + (["/api/v1/asset/YAHOO/TEST"] if status == 403 else [])
