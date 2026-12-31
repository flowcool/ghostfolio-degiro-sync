"""Stock split proof and rolling reconciliation with synthetic data."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
from urllib.parse import urlsplit

import pytest
import requests

from ghostfolio_degiro_sync import app
from test_degiro_read import broker_http, credentials, response
from test_prospective import cash_statement, evidence, prospective_account, sync_account
from test_rolling import rolling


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
    from ghostfolio_degiro_sync import sync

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


def test_equal_raw_quantities(split_account):
    _, snapshot, destination = split_account
    before = deepcopy((snapshot, destination))
    result = sync_account(split_account)
    assert result["proposed"] == [] and result["rolling_verified"]
    assert (snapshot, destination) == before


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
