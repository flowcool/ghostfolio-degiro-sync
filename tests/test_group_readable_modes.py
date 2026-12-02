import os
import stat

import pytest

from ghostfolio_degiro_sync import app, journal


def _file(tmp_path, mode):
    path = tmp_path / "f"
    path.write_text("x")
    path.chmod(mode)
    return os.open(path, os.O_RDONLY)


@pytest.mark.parametrize("mode", [0o600, 0o640])
def test_state_file_check_accepts_group_read(tmp_path, mode):
    descriptor = _file(tmp_path, mode)
    try:
        journal.private_state_file(descriptor)
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("mode", [0o660, 0o604, 0o644, 0o620])
def test_state_file_check_rejects_group_write_and_other_access(tmp_path, mode):
    descriptor = _file(tmp_path, mode)
    try:
        with pytest.raises(RuntimeError):
            journal.private_state_file(descriptor)
    finally:
        os.close(descriptor)


def test_journal_write_and_snapshot_modes(tmp_path):
    state = tmp_path / "state"
    state.mkdir(mode=0o750)
    document = {"version": 1, "owner": {}, "pending": None, "resolved": {}}
    target = state / "j.yaml"
    journal.write_journal({"document": document, "directory": str(state), "path": str(target)})
    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    assert not list(state.glob(".intent-*"))

    previous = os.umask(0o022)
    try:
        app.save_private_snapshot({"a": 1}, tmp_path / "snap" / "s.json")
    finally:
        os.umask(previous)
    assert stat.S_IMODE((tmp_path / "snap").stat().st_mode) == 0o750
    assert stat.S_IMODE((tmp_path / "snap" / "s.json").stat().st_mode) == 0o640
