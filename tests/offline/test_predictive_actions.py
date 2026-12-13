import hashlib
from pathlib import Path

import pytest

from gigaforge.predictive_actions import (ABSENT, MAX_BYTES, digest, feedback,
    mutation_contract, predict_mode, snapshot, visible_read_identity)


def contract(path, content='next', mode='active', action='write_file', **kw):
    writer = kw.pop('writer', lambda: path.write_text(content, encoding='utf-8'))
    existed = kw.pop('existed', path.exists())
    return mutation_contract(path=path, content=content, mode=mode, action=action,
                             existed=existed, writer=writer, **kw)


def test_modes(monkeypatch):
    monkeypatch.delenv('GIGAFORGE_PREDICT', raising=False)
    assert predict_mode() == 'off'
    assert predict_mode(' ACTIVE ') == 'active'
    with pytest.raises(ValueError):
        predict_mode('invalid')


def test_snapshot_byte_identity_and_normalized_text(tmp_path):
    p = tmp_path / 'x'
    p.write_bytes(b'a\r\nb\r')
    assert snapshot(p).identity == hashlib.sha256(b'a\r\nb\r').hexdigest()
    assert visible_read_identity(p, 'a\nb\n') == snapshot(p).identity
    assert visible_read_identity(p, 'a\nb') is None
    assert snapshot(tmp_path / 'absent').identity == ABSENT
    assert snapshot(tmp_path).identity is None


def test_snapshot_refuses_large_and_invalid_utf8(tmp_path):
    p = tmp_path / 'x'
    p.write_bytes(b'\xff')
    assert visible_read_identity(p, '\ufffd') is None
    p.write_bytes(b'x' * (MAX_BYTES + 1))
    assert snapshot(p).identity is None


def test_snapshot_refuses_symlink_and_fifo(tmp_path):
    import os
    p = tmp_path / 'x'
    p.write_text('a')
    link = tmp_path / 'link'
    try:
        link.symlink_to(p)
    except (OSError, NotImplementedError):
        pytest.skip('no symlink support')
    assert snapshot(link).identity is None
    if hasattr(os, 'mkfifo'):
        fifo = tmp_path / 'fifo'
        os.mkfifo(fifo)
        assert snapshot(fifo).identity is None


def test_create_has_verified_expected_bytes(tmp_path):
    p = tmp_path / 'x'
    error, receipt = contract(p)
    assert error is None and receipt['status'] == 'matched'
    assert receipt['before_sha256'] == ABSENT
    assert receipt['expected_sha256'] == receipt['actual_sha256'] == digest(b'next')


def test_stale_full_read_blocks_without_writer(tmp_path):
    p = tmp_path / 'x'
    p.write_text('newer')
    error, receipt = contract(p, prior_read=digest(b'old'), writer=lambda: pytest.fail('must not execute'))
    assert 'stale_or_unverified_read' in error and receipt['status'] == 'blocked'
    assert p.read_text() == 'newer'


def test_fresh_full_read_allows_write(tmp_path):
    p = tmp_path / 'x'
    p.write_text('old')
    error, receipt = contract(p, prior_read=digest(b'old'))
    assert error is None and receipt['status'] == 'matched'


def test_shadow_records_stale_but_keeps_legacy_write(tmp_path):
    p = tmp_path / 'x'
    p.write_text('changed')
    error, receipt = contract(p, mode='shadow', prior_read=digest(b'old'))
    assert error is None and receipt['precondition'] == 'stale_or_unverified_read'
    assert receipt['status'] == 'matched' and p.read_text() == 'next'
    assert feedback(receipt, 'shadow') == ''


@pytest.mark.parametrize('bad', [None, 42, 'abc', 'A' * 64, {}, ''])
def test_invalid_explicit_guard_even_off(tmp_path, bad):
    p = tmp_path / 'x'
    error, receipt = contract(p, mode='off', explicit=bad, explicit_present=True)
    assert error.startswith('ERROR:') and receipt['status'] == 'blocked' and not p.exists()


def test_explicit_mismatch_even_shadow(tmp_path):
    p = tmp_path / 'x'
    p.write_text('a')
    error, receipt = contract(p, mode='shadow', action='edit_file', edit_source='a',
                              explicit=digest(b'b'), explicit_present=True)
    assert error and receipt['precondition'] == 'explicit_identity_mismatch'
    assert p.read_text() == 'a'


def test_creation_guard_detects_appeared_file(tmp_path):
    p = tmp_path / 'x'
    p.write_text('unrelated')
    error, receipt = contract(p, existed=False)
    assert error and receipt['precondition'] == 'creation_target_changed'
    assert p.read_text() == 'unrelated'


def test_edit_source_changed(tmp_path):
    p = tmp_path / 'x'
    p.write_text('concurrent')
    error, receipt = contract(p, action='edit_file', edit_source='old')
    assert error and receipt['precondition'] == 'edit_source_changed'
    assert p.read_text() == 'concurrent'


def test_postcondition_mismatch_does_not_repeat_or_rollback(tmp_path):
    p = tmp_path / 'x'
    calls = []
    def writer():
        calls.append(1)
        p.write_text('unexpected')
    error, receipt = contract(p, writer=writer)
    assert 'do not blindly retry' in error and receipt['status'] == 'mismatch'
    assert receipt['actual_sha256'] == digest(b'unexpected')
    assert calls == [1] and p.read_text() == 'unexpected'


def test_failed_write_may_have_changed_file(tmp_path):
    p = tmp_path / 'x'
    def writer():
        p.write_text('partial')
        raise OSError('injected')
    error, receipt = contract(p, writer=writer)
    assert 'may have changed' in error and receipt['status'] == 'write_outcome_unknown'
    assert p.read_text() == 'partial'


def test_shadow_mismatch_only_telemetry(tmp_path):
    p = tmp_path / 'x'
    error, receipt = contract(p, mode='shadow', writer=lambda: p.write_text('wrong'))
    assert error is None and receipt['status'] == 'mismatch'


def test_off_without_guard_does_not_snapshot(tmp_path, monkeypatch):
    import gigaforge.predictive_actions as mod
    monkeypatch.setattr(mod, 'snapshot', lambda p: pytest.fail('off must not read'))
    p = tmp_path / 'x'
    assert contract(p, mode='off') == (None, None)
    assert p.read_text() == 'next'


def test_unavailable_output_blocks_active(tmp_path):
    p = tmp_path / 'x'
    error, receipt = contract(p, content='x' * (MAX_BYTES+1))
    assert error and receipt['precondition'] == 'unavailable' and not p.exists()


def test_edit_detects_byte_change_even_if_normalized_text_same(tmp_path):
    p = tmp_path / 'x'
    p.write_bytes(b'a\r\n')
    error, receipt = contract(p, action='edit_file', edit_source='a\n',
                              edit_source_identity=digest(b'a\n'))
    assert error and receipt['precondition'] == 'edit_source_changed'
    assert p.read_bytes() == b'a\r\n'


def test_vanished_existing_target_cannot_be_recreated_by_explicit_guard(tmp_path):
    p = tmp_path / 'x'
    error, receipt = contract(p, existed=True, explicit=ABSENT, explicit_present=True,
                              prior_read=ABSENT)
    assert error and receipt['status'] == 'blocked' and not p.exists()
