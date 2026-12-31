"""Approved bounded sync and restart, synthetic account state only."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pytest
import yaml

from ghostfolio_degiro_sync import app as adapter
import ghostfolio_core as core
from ghostfolio_degiro_sync import accounting as accounting_module
from ghostfolio_degiro_sync import degiro as degiro_module
from ghostfolio_degiro_sync import ghostfolio as ghostfolio_module
from ghostfolio_degiro_sync import journal as journal_module
from ghostfolio_degiro_sync import sync as sync_module

from test_prospective import evidence, prospective_account, sync_account, cash_statement
from test_degiro_sync import activity_row


@pytest.fixture
def rolling(prospective_account):
    config, snapshot, destination = prospective_account
    config["sync_mode"] = "rolling"
    config.pop("cutover_manifest")
    config.pop("cutover_sha256")
    snapshot["from_date"] = "2025-10-07"
    return prospective_account


def state(config):
    paths = list(Path(config["state_dir"]).glob("*.yaml"))
    return yaml.safe_load(paths[0].read_bytes()) if paths else None


def test_first_dry_run_proposes_pre_service_events_and_preserves_state(rolling):
    config, snapshot, destination = rolling
    before = deepcopy(destination)
    result = sync_account(rolling)
    assert len(result["proposed"]) == 3
    assert result["rolling_verified"] and not result["history_verified"]
    assert not result["prospective_verified"] and result["accepted"] == []
    assert destination == before and state(config) is None


@pytest.mark.parametrize('relevant', [False, True])
def test_unknown_historical_monetary_units_block_only_relevant_controls(rolling, relevant):
    config, snapshot, destination = rolling
    row = activity_row({'accountId': 'target-a', 'comment': None, 'currency': None,
        'dataSource': 'YAHOO', 'symbol': 'TEST', 'type': 'DIVIDEND', 'quantity': 1,
        'unitPrice': 10, 'fee': 1, 'date': '2026-01-01T00:00:00Z' if relevant else '2025-01-01T00:00:00Z'})
    row['assetProfile']['currency'] = 'ZZZ'
    destination['activities']['activities'].append(row)
    destination['activities']['count'] += 1
    before = deepcopy(destination)
    if relevant:
        with pytest.raises(RuntimeError, match='currency'):
            sync_account(rolling)
    else:
        assert len(sync_account(rolling)['proposed']) == 3
    assert destination == before


def test_first_live_repeat_and_success_coverage(rolling):
    config, snapshot, destination = rolling
    config["dry_run"] = False
    def importer(batch):
        for a in batch:
            destination["activities"]["activities"].append(activity_row(a, a["comment"]))
        destination["activities"]["count"] = len(destination["activities"]["activities"])
        return deepcopy(batch), True
    result = sync_account(rolling, importer, lambda *args: True)
    assert len(result["accepted"]) == 3
    assert state(config)["coverage"] == {"from_date": snapshot["from_date"], "through": snapshot["fetched_at"]}
    config["dry_run"] = True
    before = deepcopy(state(config))
    assert sync_account(rolling)["proposed"] == []
    assert state(config) == before


@pytest.mark.parametrize("change,message", [
    ("gap", "coverage gap"), ("future", "outside verified interval"),
    ("holdings", "holdings do not reconcile"), ("conflict", "changed financial evidence"),
    ("statement", "statement header"), ("missing_execution", "missing from trade feed")])
def test_bad_evidence_refuses_before_writes(rolling, change, message):
    config, snapshot, destination = rolling
    config["dry_run"] = False
    if change == "gap":
        with journal_module.account_journal(config) as journal:
            journal["document"]["coverage"] = {"from_date": "2025-01-01", "through": "2025-10-06T12:00:00Z"}
            journal_module.write_journal(journal)
    elif change == "future":
        snapshot["transactions"][0]["date"] = "2026-01-05T00:00:00Z"
    elif change == "holdings":
        snapshot["update"]["portfolio"]["value"][-1]["value"][-1]["value"] = 99
    elif change == "conflict":
        activities = accounting_module.normalize_trades(snapshot, "target-a", {"US0378331005": "TEST"}, {"TEST": "USD"})
        row = activity_row(activities[0], "changed")
        row["fee"] += 1
        destination["activities"]["activities"].append(row)
        destination["activities"]["count"] += 1
    elif change == "statement":
        snapshot["account_report_csv"] = "broken"
    else:
        snapshot["transactions"] = []
    before = deepcopy(state(config))
    with pytest.raises(RuntimeError, match=message):
        sync_account(rolling)
    assert state(config) == before


def test_explicit_catchup_covers_gap(rolling):
    config, snapshot, destination = rolling
    with journal_module.account_journal(config) as journal:
        journal["document"]["coverage"] = {"from_date": "2025-01-01", "through": "2025-10-06T12:00:00Z"}
        journal_module.write_journal(journal)
    snapshot["from_date"] = "2025-10-06"
    assert len(sync_account(rolling)["proposed"]) == 3
    assert state(config)["coverage"]["through"] == "2025-10-06T12:00:00Z"


@pytest.mark.parametrize("readback", ["complete", "absent", "partial", "changed", "duplicate"])
def test_restart_only_complete_exact_readback_can_continue(rolling, readback):
    config, snapshot, destination = rolling
    config["dry_run"] = False
    def lost(batch):
        rows = [activity_row(a, a["comment"]) for a in batch]
        if readback == "absent":
            rows = []
        elif readback == "partial":
            rows = rows[:-1]
        elif readback == "changed":
            rows[0]["unitPrice"] += 1
        elif readback == "duplicate":
            rows.append({**rows[0], "id": "duplicate"})
        destination["activities"]["activities"].extend(rows)
        destination["activities"]["count"] = len(destination["activities"]["activities"])
        raise TimeoutError("lost confirmation")
    with pytest.raises(RuntimeError, match="cash blocked"):
        sync_account(rolling, lost)
    config.pop("_uncertain_import_accounts", None)
    original = deepcopy(state(config))
    config["dry_run"] = True
    if readback == "complete":
        assert len(sync_account(rolling)["proposed"]) == 1  # remaining SELL
        assert state(config) == original
        config["dry_run"] = False
        def remainder(batch):
            assert [a["type"] for a in batch] == ["SELL"]
            return deepcopy(batch), True
        assert len(sync_account(rolling, remainder, lambda *a: True)["accepted"]) == 1
        assert state(config)["pending"] is None and "coverage" in state(config)
    else:
        with pytest.raises(RuntimeError):
            sync_account(rolling)
        assert state(config) == original


def test_cash_uncertainty_is_not_automatically_resolved(rolling):
    config, snapshot, destination = rolling
    with journal_module.account_journal(config) as journal:
        journal_module.begin_intent(journal, "cash", {"account": "target-a", "balance": 12.3})
    before = deepcopy(state(config))
    with pytest.raises(RuntimeError, match="durable write intent"):
        sync_account(rolling)
    assert state(config) == before


@pytest.mark.parametrize("kind,gap,qty,expected", [
    ("BUY", 2, "2", True), ("BUY", 3, "2", False),
    ("BUY", 1, "2.0009", True), ("BUY", 1, "2.001", "refuse"),
    ("SELL", -2, "2", True), ("DIVIDEND", 3, "99", True),
    ("DIVIDEND", 4, "2", False)])
def test_ibkr_manual_matching_boundaries(kind, gap, qty, expected):
    activity = {"accountId": "target-a", "type": kind, "symbol": "TEST", "quantity": 2,
                "date": "2026-01-01T00:00:00Z"}
    row = {**activity, "quantity": qty,
           "date": (datetime(2026, 1, 1) + timedelta(days=gap)).isoformat() + "Z"}
    entries = [row]
    if expected == "refuse":
        with pytest.raises(RuntimeError, match="manual trade"):
            ghostfolio_module.match_manual_activity(activity, entries)
    else:
        assert ghostfolio_module.match_manual_activity(activity, entries) is expected
        if expected and kind != "DIVIDEND":
            assert entries == []


def test_matching_manual_sell_prevents_duplicate_and_preserves_holdings(rolling):
    config, snapshot, destination = rolling
    activity = accounting_module.normalize_trades(snapshot, "target-a", {"US0378331005": "TEST"}, {"TEST": "USD"})[0]
    activity["comment"] = None
    row = activity_row(activity, "manual-sell")
    row["date"] = "2026-01-03T00:00:00Z"
    destination["activities"]["activities"].append(row)
    destination["activities"]["count"] += 1
    result = sync_account(rolling)
    assert {a["type"] for a in result["proposed"]} == {"DIVIDEND", "FEE"}
    assert result["exclusions"] == {"manual_match": 1, "already_imported": 0, "duplicate_candidate": 0}


@pytest.mark.parametrize('credential_mode', ['bearer', 'access'])
def test_actual_command_uses_rolling_today_and_private_read_only_plan(rolling, monkeypatch, tmp_path, credential_mode):
    from types import SimpleNamespace
    from contextlib import contextmanager
    from test_degiro_sync import response
    config, snapshot, destination = rolling
    today = datetime.now(ZoneInfo("Europe/Zurich")).date()
    shift = today - datetime(2026, 1, 4).date()
    for collection in ('transactions', 'cash_movements'):
        for row in snapshot[collection]:
            for key in ('date', 'valueDate'):
                if key in row:
                    row[key] = (datetime.fromisoformat(row[key]) + shift).isoformat()
    now = datetime.now(timezone.utc)
    snapshot['fetch_started_at'] = (now - timedelta(seconds=1)).isoformat()
    snapshot['fetched_at'] = now.isoformat()
    snapshot['from_date'] = (today - timedelta(days=89)).isoformat()
    snapshot['to_date'] = today.isoformat()
    snapshot['account_report_csv'] = cash_statement(snapshot)
    monkeypatch.setenv('SYNC_MODE', 'rolling')
    monkeypatch.setenv('DRY_RUN', '1')
    monkeypatch.setenv('GHOST_HOST', config['ghost_host'])
    monkeypatch.setenv('GHOST_TOKEN', 'synthetic-token')
    monkeypatch.delenv('GHOST_ACCESS_TOKEN', raising=False)
    auth_calls = []
    def exchange(host, token):
        auth_calls.append((host, token))
        return 'synthetic-token'
    monkeypatch.setattr(ghostfolio_module, 'ghost_exchange_access_token', exchange)
    if credential_mode == 'access':
        monkeypatch.delenv('GHOST_TOKEN')
        monkeypatch.setenv('GHOST_ACCESS_TOKEN', 'synthetic-security-token')
    monkeypatch.setenv('GHOST_ACCOUNT_ID', config['target_account'])
    monkeypatch.setenv('DEGIRO_ACCOUNT_ID', config['source_account'])
    monkeypatch.setenv('STATE_DIR', config['state_dir'])
    mapping = tmp_path / 'mapping.yaml'
    mapping.write_text(yaml.safe_dump({'US0378331005': {'symbol': 'TEST', 'currency': 'USD'}}))
    monkeypatch.setenv('MAPPING_FILE', str(mapping))
    queried = []
    def acquire(start, end, window_days, **kwargs):
        assert len(auth_calls) == (1 if credential_mode == 'access' else 0)
        queried.append((start.isoformat(), end.isoformat(), kwargs))
        return deepcopy(snapshot)
    monkeypatch.setattr(degiro_module, 'read_degiro', acquire)
    reads = []
    def get(url):
        reads.append(url)
        return response({
            f"{config['ghost_host']}/api/v1/account/{config['target_account']}": destination['account'],
            f"{config['ghost_host']}/api/v1/activities": destination['activities'],
            f"{config['ghost_host']}/api/v1/asset-profiles/YAHOO/TEST": {"splits": []},
        }[url])
    @contextmanager
    def transport(cfg, target):
        assert cfg['dry_run'] is True
        assert cfg['ghost_token'] == 'synthetic-token' and 'ghost_access_token' not in cfg
        yield SimpleNamespace(get=get)
    monkeypatch.setattr(ghostfolio_module, 'ghost_transport', transport)
    monkeypatch.setattr(core, 'ghost_import_activities', lambda *a: pytest.fail('POST'))
    monkeypatch.setattr(core, 'ghost_update_cash_balance', lambda *a: pytest.fail('PUT'))
    assert adapter.main(['--sync']) == 0
    assert queried == [(snapshot['from_date'], snapshot['to_date'], {'report_locale': ('fr', 'fr'), 'holdings': True})]
    assert reads == [
        f"{config['ghost_host']}/api/v1/account/{config['target_account']}",
        f"{config['ghost_host']}/api/v1/activities",
        f"{config['ghost_host']}/api/v1/asset-profiles/YAHOO/TEST",
    ] and state(config) is None
    assert adapter.main(['--sync', '--from-date', today.isoformat()]) == 1
    assert len(queried) == 1
    assert auth_calls == ([(config['ghost_host'], 'synthetic-security-token')] if credential_mode == 'access' else [])
    monkeypatch.setenv('LOOKBACK_DAYS', '30')
    assert adapter.main(['--sync']) == 1
    assert len(queried) == 1


def test_manual_match_never_hides_changed_canonical_identity(rolling):
    config, snapshot, destination = rolling
    a = accounting_module.normalize_trades(snapshot, 'target-a', {'US0378331005': 'TEST'}, {'TEST': 'USD'})[0]
    manual = activity_row({**a, 'comment': None}, 'manual')
    canonical = activity_row({**a, 'fee': a['fee'] + 1}, 'canonical')
    destination['activities']['activities'].extend([manual, canonical])
    destination['activities']['count'] += 2
    with pytest.raises(RuntimeError, match='changed financial evidence'):
        sync_account(rolling)


def test_repeated_source_identity_does_not_consume_manual_entry_twice():
    a = {'accountId': 'target-a', 'comment': 'DEGIRO#123:TRADE:10', 'currency': 'USD',
         'dataSource': 'YAHOO', 'date': '2026-01-01T00:00:00Z', 'fee': 0,
         'quantity': 2, 'symbol': 'TEST', 'type': 'BUY', 'unitPrice': 10}
    manual = {**a, 'comment': None}
    assert ghostfolio_module.pending_activities([a, deepcopy(a)], [manual], {'id': 'target-a'}, '123',
                                      manual_matching=True) == []


@pytest.mark.parametrize("message", sorted(adapter.ROLLING_FAILURES))
def test_rolling_failure_diagnostics_are_visible_in_dry_run(monkeypatch, caplog, message):
    monkeypatch.setenv("DRY_RUN", "1")
    def refused(*args):
        raise RuntimeError(message)
    monkeypatch.setattr(sync_module, "run_sync", refused)
    assert adapter.main(["--sync"]) == 1
    assert message in caplog.text


@pytest.mark.parametrize('field,value', [('symbol', ''), ('dataSource', ''), ('dataSource', None)])
def test_foreign_incomplete_profile_does_not_block_rolling(rolling, field, value):
    _, _, destination = rolling
    foreign = deepcopy(destination['activities']['activities'][0])
    foreign.update(id='foreign-profile', accountId='other-account', comment=None)
    foreign['assetProfile'][field] = value
    destination['activities']['activities'].append(foreign)
    destination['activities']['count'] += 1
    before = deepcopy(destination)
    result = sync_account(rolling)
    assert len(result['proposed']) == 3 and result['rolling_verified']
    assert destination == before


@pytest.mark.parametrize('currency', ['USD', 'GBP', 'KWD'])
def test_typed_cash_is_not_a_security_but_still_requires_cash_proof(rolling, currency):
    config, snapshot, destination = rolling
    snapshot['update']['portfolio']['value'].append({'id': currency, 'value': [
        {'name': 'id', 'value': currency}, {'name': 'positionType', 'value': 'CASH'},
        {'name': 'size', 'value': 4.25}]})
    assert sync_module.broker_stock_holdings(snapshot, destination['account'],
        {'US0378331005': 'TEST'}, {'TEST': 'USD'})
    with pytest.raises(RuntimeError, match='cash'):
        sync_account(rolling)


@pytest.mark.parametrize('identity', ['1001', '1002'])
def test_empty_numeric_cash_positions_do_not_change_rolling_proposals(rolling, identity):
    config, snapshot, destination = rolling
    before = deepcopy(destination)
    snapshot['update']['portfolio']['value'].append({'id': identity, 'value': [
        {'name': 'id', 'value': identity}, {'name': 'positionType', 'value': 'CASH'},
        {'name': 'size', 'value': 0}]})
    assert len(sync_account(rolling)['proposed']) == 3
    assert destination == before and state(config) is None


@pytest.mark.parametrize('instant,owned,blocked', [
    ('2025-10-02T23:59:59Z', False, False),
    ('2025-10-03T00:00:00Z', False, True),
    ('2025-01-01T00:00:00Z', True, True),
])
def test_unknown_currency_respects_utc_dividend_margin_and_ownership(rolling, instant, owned, blocked):
    config, snapshot, destination = rolling
    row = activity_row({'accountId': 'target-a',
        'comment': 'DEGIRO#123:DIVIDEND:999' if owned else None,
        'currency': None, 'dataSource': 'YAHOO', 'symbol': 'TEST', 'type': 'DIVIDEND',
        'quantity': 1, 'unitPrice': 10, 'fee': 1, 'date': instant})
    row['assetProfile']['currency'] = 'ZZZ'
    destination['activities']['activities'].append(row)
    destination['activities']['count'] += 1
    if blocked:
        with pytest.raises(RuntimeError, match='currency'):
            sync_account(rolling)
    else:
        assert len(sync_account(rolling)['proposed']) == 3
