"""Secret-free API contract diagnosis without age-based acceptance or writes."""
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest
import yaml

from ghostfolio_degiro_sync import app as adapter
from ghostfolio_degiro_sync import accounting as accounting_module
from ghostfolio_degiro_sync import degiro as degiro_module
from ghostfolio_degiro_sync import diagnostics as diagnostics_module
from ghostfolio_degiro_sync import sync as sync_module

from test_degiro_read import broker_http, credentials, response, assert_no_secrets


@pytest.fixture
def snapshot():
    data = yaml.safe_load((Path(__file__).parent / 'fixtures/degiro_contract.yaml').read_text())
    data['cash_movements'] = []
    return data


@pytest.mark.parametrize('year', ['2019', '2026'])
def test_supported_contract_does_not_depend_on_calendar_age(snapshot, year, caplog):
    snapshot['transactions'][0]['date'] = year + '-01-02T10:00:00+01:00'
    snapshot['transactions'][0].update(price='10.00', autoFxFeeInBaseCurrency=0,
                                       unexpectedValidRowKey='PRIVATE_VALUE')
    before = deepcopy(snapshot)
    accounting_module.check_api_import_format(snapshot)
    assert snapshot == before
    assert 'DEGIRO execution format' not in caplog.text


@pytest.mark.parametrize('case,reason', [
    ('CASH_FUND_NAV_CHANGE', 'legacy_cash'),
    ('CASH_FUND_TRANSACTION', 'legacy_cash'),
    ('financial', 'financial_schema'),
    ('fx', 'fx_schema'),
    ('transactions', 'unknown'),
    ('cash_movements', 'unknown'),
])
@pytest.mark.parametrize('dry_run', [True, False])
def test_incompatible_formats_block_before_dispatch(snapshot, case, reason, dry_run):
    if reason == 'legacy_cash':
        snapshot['cash_movements'].append({'id': 0, 'type': case})
    elif case == 'financial':
        snapshot['transactions'][0]['price'] = 'CREDENTIAL_SENTINEL'
    elif case == 'fx':
        snapshot['transactions'][0]['fxRate'] = 0
    else:
        snapshot[case] = ['CREDENTIAL_SENTINEL']
    before = deepcopy(snapshot)
    with pytest.raises(RuntimeError) as caught:
        sync_module.synchronize_locked({'dry_run': dry_run}, snapshot, {}, {}, {}, {},
            lambda *a: pytest.fail('Import dispatched'), lambda *a: pytest.fail('Cash dispatched'))
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS[reason]
    assert 'CREDENTIAL_SENTINEL' not in str(caught.value)
    assert snapshot == before


@pytest.mark.parametrize('field,value', [
    ('feeInBaseCurrency', None), ('price', 'CREDENTIAL_SENTINEL'),
    ('quantity', float('nan')), ('grossFxRate', True),
    ('feeInBaseCurrency', True), ('feeInBaseCurrency', 'CREDENTIAL_SENTINEL'),
    ('feeInBaseCurrency', float('inf')), ('feeInBaseCurrency', '1e16'),
])
def test_incompatible_fields_are_not_defaulted_or_echoed(snapshot, field, value):
    snapshot['transactions'][0][field] = value
    with pytest.raises(RuntimeError) as caught:
        accounting_module.check_api_import_format(snapshot)
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS['financial_schema']
    assert 'CREDENTIAL_SENTINEL' not in str(caught.value)
    assert snapshot['transactions'][0][field] is value


@pytest.mark.parametrize('field', [
    'quantity', 'price', 'total', 'totalInBaseCurrency', 'fxRate', 'grossFxRate',
    'autoFxFeeInBaseCurrency', 'totalFeesInBaseCurrency',
])
def test_missing_brokerage_does_not_make_other_execution_fields_optional(snapshot, field):
    del snapshot['transactions'][0]['feeInBaseCurrency'], snapshot['transactions'][0][field]
    with pytest.raises(RuntimeError, match='incompatible execution financial fields'):
        accounting_module.check_api_import_format(snapshot)


@pytest.mark.parametrize('field', ['fxRate', 'grossFxRate'])
def test_zero_rate_is_incompatible_not_invented_legacy_version(snapshot, field):
    snapshot['transactions'][0][field] = 0
    with pytest.raises(RuntimeError) as caught:
        accounting_module.check_api_import_format(snapshot)
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS['fx_schema']
    assert snapshot['transactions'][0][field] == 0


def test_execution_format_summary_covers_all_rejected_rows_without_values(snapshot, caplog):
    good = snapshot['transactions'][0]
    good['onlyInAcceptedRow'] = 'PRIVATE_VALUE'
    first = {**good, 'fxRate': -1, 'transactionTypeId': None}
    del first['onlyInAcceptedRow']
    later = {
        **first, 'fxRate': float('inf'), 'grossFxRate': False, 'total': 'PRIVATE_PRICE',
        'totalInBaseCurrency': '1e-300', 'feeInBaseCurrency': None,
        'totalFeesInBaseCurrency': {'nestedPrivateKey': 'PRIVATE_VALUE'},
        'novelField': 'PRIVATE_VALUE', 'A' * 41: 42, 'B' * 42: 42,
        'PRIVATE KEY\nline': 42, 'éPrivateKey': 42, '_privateKey': 42, 42: 42,
    }
    del later['quantity'], later['productId'], later['transactionTypeId']
    last = {**first, 'fxRate': 1, 'total': 'PRIVATE_PRICE', 'transactionTypeId': 'PRIVATE_ID'}
    snapshot['transactions'] = [good, first, later, last]

    with pytest.raises(RuntimeError) as caught:
        accounting_module.check_api_import_format(snapshot)
    message = accounting_module.API_FORMAT_ERRORS['fx_schema']
    assert str(caught.value) == message
    diagnostics_module.log_failure(message, caught.value, fallback=('broker', 'api_format'))
    assert [record.getMessage() for record in caplog.records] == [
        message + '; stage=broker reason=api_format',
        'DEGIRO execution format: rejected_rows=3/4 fields=feeInBaseCurrency/null=1,'
        'fxRate/not_finite=1,fxRate/not_positive=1,grossFxRate/boolean=1,quantity/missing=1,'
        'total/text=2,totalFeesInBaseCurrency/other_type=1,totalInBaseCurrency/out_of_range=1 '
        f'transactionTypeId_present=2 productId_present=2 unexpected_keys={"A" * 41},novelField',
    ]


def test_execution_format_summary_caps_unique_unexpected_keys(snapshot, caplog):
    row = snapshot['transactions'][0]
    del row['productId']
    row.update(fxRate=0, price='PRIVATE_VALUE')
    row.update({f'extra{i:02d}': i for i in range(25)})
    snapshot['transactions'].append({**row, 'anotherKey': 'PRIVATE_VALUE'})
    with pytest.raises(RuntimeError) as caught:
        accounting_module.check_api_import_format(snapshot)
    message = accounting_module.API_FORMAT_ERRORS['financial_schema']
    assert str(caught.value) == message
    diagnostics_module.log_failure(message, caught.value)
    summary = caplog.records[-1].getMessage()
    assert 'rejected_rows=2/2 fields=fxRate/not_positive=2,price/text=2' in summary
    assert 'transactionTypeId_present=0 productId_present=0' in summary
    assert summary.split('unexpected_keys=')[1].split(',') == [f'extra{i:02d}' for i in range(20)]


@pytest.mark.parametrize('bad', [None, {}, {'transactions': None, 'cash_movements': []},
                                 {'transactions': [None], 'cash_movements': []}])
def test_unknown_history_is_not_called_legacy(bad):
    with pytest.raises(RuntimeError) as caught:
        accounting_module.check_api_import_format(bad)
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS['unknown']


@pytest.mark.parametrize('body', [{}, {'data': {'unexpected': []}}, {'data': {'cashMovements': None}},
                                   {'data': {'cashMovements': ['CREDENTIAL_SENTINEL']}}])
def test_unknown_cash_envelope_is_not_invented_as_empty_or_legacy(body):
    with pytest.raises(RuntimeError) as caught:
        degiro_module.raw_rows(body, 'cashMovements')
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS['unknown']


def test_legacy_reader_error_survives_sanitization_and_logs_out(credentials, monkeypatch, caplog):
    calls = broker_http(monkeypatch, '/accountoverview', response({'data': {'cashMovements': [
        {'id': 0, 'type': 'CASH_FUND_NAV_CHANGE', 'description': 'CREDENTIAL_SENTINEL'}]}}))
    with pytest.raises(RuntimeError) as caught:
        degiro_module.read_degiro(date(2019, 1, 1), date(2019, 1, 2))
    assert str(caught.value) == accounting_module.API_FORMAT_ERRORS['legacy_cash']
    assert '/logout;' in calls[-1][0].url
    assert_no_secrets(caplog.text + str(caught.value))
    assert 'CREDENTIAL_SENTINEL' not in caplog.text + str(caught.value)


def test_readonly_cli_reports_legacy_format_without_saving_bad_snapshot(
        credentials, monkeypatch, caplog, tmp_path):
    calls = broker_http(monkeypatch, '/accountoverview', response({'data': {'cashMovements': [
        {'id': 0, 'type': 'CASH_FUND_NAV_CHANGE', 'description': 'CREDENTIAL_SENTINEL'}]}}))
    output = tmp_path / 'snapshot.json'
    assert adapter.main(['--read-only', '--from-date', '2019-01-01',
                         '--to-date', '2019-01-02', '--output', str(output)]) == 1
    assert accounting_module.API_FORMAT_ERRORS['legacy_cash'] in caplog.text
    assert 'CREDENTIAL_SENTINEL' not in caplog.text
    assert_no_secrets(caplog.text)
    assert not output.exists()
    assert '/logout;' in calls[-1][0].url


@pytest.mark.parametrize('mode', ['--read-only', '--sync'])
@pytest.mark.parametrize('field,value,reason,kind', [
    ('price', 'CREDENTIAL_SENTINEL', 'financial_schema', 'text'),
    ('feeInBaseCurrency', None, 'financial_schema', 'null'),
    ('fxRate', 0, 'fx_schema', 'not_positive'),
])
def test_cli_rejects_execution_format_before_saving_or_writing(
        snapshot, credentials, monkeypatch, caplog, tmp_path, mode, field, value, reason, kind):
    snapshot['transactions'][0][field] = value
    snapshot['transactions'][0].update(transactionTypeId=87654321, newType='PRIVATE_ROW_VALUE')
    calls = broker_http(monkeypatch, '/transactions', response({'data': snapshot['transactions']}))
    monkeypatch.setattr(sync_module.config_module, 'load_sync_config',
                        lambda: ({'dry_run': True}, {}, {}))
    monkeypatch.setattr(sync_module.ghostfolio_module, 'authenticate_ghostfolio', lambda config: None)
    monkeypatch.setattr(sync_module.ghostfolio_module, 'ghost_transport',
                        lambda *args: pytest.fail('Reached Ghostfolio after incompatible broker data'))
    output = tmp_path / 'snapshot.json'
    args = [mode, '--from-date', '2026-01-01', '--to-date', '2026-01-02']
    if mode == '--read-only':
        args += ['--output', str(output)]
    assert adapter.main(args) == 1
    assert [record.getMessage() for record in caplog.records if record.levelname == 'ERROR'] == [
        accounting_module.API_FORMAT_ERRORS[reason] + '; stage=broker reason=api_format',
        f'DEGIRO execution format: rejected_rows=1/1 fields={field}/{kind}=1 '
        'transactionTypeId_present=1 productId_present=1 unexpected_keys=newType',
    ]
    assert_no_secrets(caplog.text)
    assert not output.exists()
    assert '/logout;' in calls[-1][0].url


@pytest.mark.parametrize('reason', list(accounting_module.API_FORMAT_ERRORS.values()) + ['CREDENTIAL_SENTINEL'])
def test_sync_cli_exposes_only_fixed_format_diagnostics(monkeypatch, caplog, reason):
    def failed(*args):
        raise RuntimeError(reason)
    monkeypatch.setattr(sync_module, 'run_sync', failed)
    assert adapter.main(['--sync']) == 1
    assert 'CREDENTIAL_SENTINEL' not in caplog.text
    if reason in accounting_module.API_FORMAT_ERRORS.values():
        assert reason in caplog.text
    else:
        assert 'unknown, incomplete or uncertain' in caplog.text
