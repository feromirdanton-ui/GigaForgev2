import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from gigaforge.collective import Blackboard, Range, collective_mode, shareable_path, MAX_ENTRIES


def digest(text):
    normalized = text.replace('\r\n', '\n').replace('\n', os.linesep)
    return hashlib.sha256(normalized.encode()).hexdigest()


def board(mode='active', paths=('src.py',), actors=2):
    b = Blackboard(mode, paths, actors)
    for i in range(actors):
        b.start(i)
    return b


@pytest.mark.parametrize('bad', ['../a.py', '/etc/passwd', 'a/../b.py', 'a//b.py', 'a/.git/x', 'a\\b.py', '.env', 'credentials.json', 'a\n.py', 'x.pem'])
def test_scope_rejects_bad_paths(bad):
    assert not shareable_path(bad)
    b = board(paths=(bad,))
    assert not b.endpoint(0).publish_range(bad, 1, 1, digest('x'))


def test_scope_and_recipient_revalidate(tmp_path):
    (tmp_path/'src.py').write_text('first\nsecond\n')
    b = board()
    e, peer = b.endpoint(0), b.endpoint(1)
    assert not e.publish_range('other.py', 1, 1, digest('x'))
    assert e.publish_range('src.py', 2, 2, digest('first\nsecond\n'))
    assert e.snapshot(tmp_path)['hints'] == []
    assert peer.snapshot(tmp_path)['hints'][0]['start'] == 2
    (tmp_path/'src.py').write_text('first\nchanged\n')
    snap = peer.snapshot(tmp_path)
    assert snap['hints'] == [] and snap['stale_paths_checked'] == 1
    (tmp_path/'src.py').write_text('first\nsecond\n')
    assert peer.snapshot(tmp_path)['hints']


def test_conflicts_are_quarantined_not_voted_away(tmp_path):
    (tmp_path/'src.py').write_text('a\nb\n')
    b = board(actors=3)
    sha = digest('a\nb\n')
    assert b.endpoint(0).publish_range('src.py', 1, 2, sha)
    assert b.endpoint(1).publish_range('src.py', 1, 2, sha)
    assert b.endpoint(2).snapshot(tmp_path)['hints'][0]['peer_sources'] == 2
    assert b.endpoint(2).publish_range('src.py', 1, 1, digest('wrong'))
    snap = b.endpoint(None).snapshot(tmp_path)
    assert snap['conflicting_paths'] == 1 and not snap['hints']
    assert b.endpoint(0).publish_range('src.py', 1, 2, sha)
    assert not b.endpoint(None).snapshot(tmp_path)['hints']


def test_lifecycle_and_dedup(tmp_path):
    (tmp_path/'src.py').write_text('x\n')
    b = Blackboard('shadow', ['src.py'], 2)
    a = b.endpoint(0)
    sha = digest('x\n')
    assert not a.publish_range('src.py', 1, 1, sha)
    b.start(0)
    for _ in range(10):
        assert a.publish_range('src.py', 1, 1, sha)
    assert b.endpoint(1).snapshot(tmp_path)['hints'][0]['peer_sources'] == 1
    b.finish(0, True)
    b.finish(0, False)
    assert not a.publish_range('src.py', 1, 1, sha)
    assert not b.endpoint(None).publish_range('src.py', 1, 1, sha)
    assert b.endpoint(None).snapshot(tmp_path)['batch_status'] == {'pending':1,'running':0,'reported_ok':1,'reported_failed':0}


def test_symlink_and_inconsistent_range(tmp_path):
    outside = tmp_path/'target.txt'
    outside.write_text('text\n')
    try:
        (tmp_path/'src.py').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('no symlink support')
    b = board()
    a = b.endpoint(0)
    assert a.publish_range('src.py', 1, 1, digest('text\n'))
    assert not b.endpoint(1).snapshot(tmp_path)['hints']
    (tmp_path/'src.py').unlink()
    (tmp_path/'src.py').write_text('text\n')
    assert a.publish_range('src.py', 10, 10, digest('text\n'))
    hints = b.endpoint(1).snapshot(tmp_path)['hints']
    assert [h['start'] for h in hints] == [1]


def test_saturation_fail_closed(tmp_path):
    (tmp_path/'src.py').write_text('x\n' * (MAX_ENTRIES+1))
    b = board()
    sha = digest('x\n' * (MAX_ENTRIES+1))
    a = b.endpoint(0)
    for i in range(1, MAX_ENTRIES+1):
        assert a.publish_range('src.py', i, i, sha)
    assert b.endpoint(1).snapshot(tmp_path)['hints']
    assert not a.publish_range('src.py', MAX_ENTRIES+1, MAX_ENTRIES+1, sha)
    snap = b.endpoint(1).snapshot(tmp_path)
    assert snap['saturated'] and not snap['hints']


def test_concurrent_publication_order_and_scope(tmp_path):
    (tmp_path/'src.py').write_text('x\n'*10)
    b = board(actors=8)
    sha = digest('x\n'*10)
    def publish(i):
        for line in (i+1, 1, i+1):
            b.endpoint(i).publish_range('src.py', line, line, sha)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(publish, range(8)))
    snap = b.endpoint(None).snapshot(tmp_path)
    assert [(h['start'], h['peer_sources']) for h in snap['hints']] == [(1,8),(2,1),(3,1),(4,1)]
    assert not board().endpoint(None).snapshot(tmp_path)['hints']


def test_oversize_scope_fails_closed():
    b = board(paths=[f'p{i}.py' for i in range(65)])
    assert not b.paths
    assert not b.endpoint(0).publish_range('p0.py',1,1,digest('x'))


def test_invalid_mode_and_range():
    with pytest.raises(ValueError):
        collective_mode('yes')
    with pytest.raises(ValueError):
        Range('src.py', True, 2, digest('x'))
    with pytest.raises(ValueError):
        Blackboard('active', [], 33)


def test_snapshot_during_publication_discards_hints(tmp_path, monkeypatch):
    from gigaforge.agents import context_compiler
    (tmp_path/'src.py').write_text('x\n')
    b = board()
    sha = digest('x\n')
    b.endpoint(0).publish_range('src.py',1,1,sha)
    original = context_compiler._load
    def load(*a, **k):
        b.finish(0, True)
        return original(*a, **k)
    monkeypatch.setattr(context_compiler, '_load', load)
    snap = b.endpoint(None).snapshot(tmp_path)
    assert snap['snapshot_changed'] and not snap['hints']
