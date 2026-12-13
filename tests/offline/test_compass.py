import hashlib
from dataclasses import replace

import pytest
from gigaforge.compass import compass_mode, message, requirements_for, snapshot, MAX_BYTES
from gigaforge.harness.goal_contract import check_artifacts, Requirement
from gigaforge.evolution import Genome, fingerprint

GOAL = 'Create a page with cyan and magenta'


def test_fresh_progress_and_regression(tmp_path):
    p = tmp_path / 'page.html'
    reqs = requirements_for(GOAL)
    p.write_text('<style>body { color: cyan; }</style>')
    first = snapshot(tmp_path, ['page.html'], reqs)
    assert first['status'] == 'checked' and not first['ok']
    assert first['met'] == ["colour 'cyan'"] and first['missing'] == ["colour 'magenta'"]
    assert first['files']['page.html'] == hashlib.sha256(p.read_bytes()).hexdigest()
    p.write_text('<style>body { color: magenta; }</style>')
    second = snapshot(tmp_path, ['page.html'], reqs, first)
    assert second['regressed'] == ["colour 'cyan'"]
    assert second['snapshot'] != first['snapshot']
    p.write_text('<style>body { color: cyan; background: magenta; }</style>')
    third = snapshot(tmp_path, ['page.html'], reqs, second)
    assert third['ok'] and not third['missing'] and not third['regressed']
    assert message(third)['role'] == 'user'
    assert third['snapshot'] == snapshot(tmp_path,['page.html','page.html'],reqs)['snapshot']


@pytest.mark.parametrize('content', ['one two three four five','one two three','one\r\ntwo\r\nthree\r\nfour\r\nfive','placeholder one two three four'])
def test_same_checker_as_finish(tmp_path, content):
    p = tmp_path/'note.txt';p.write_bytes(content.encode())
    reqs = requirements_for('Write exactly 5 words')
    report = snapshot(tmp_path, ['note.txt'], reqs)
    verdict = check_artifacts(reqs,tmp_path,['note.txt'])
    assert report['ok'] == verdict.ok
    assert report['met'] == verdict.met
    assert len(report['missing']) + report['additional_failures'] == len(verdict.unmet)
    assert content not in message(report)['content']


def test_unwritten_artifact_does_not_count(tmp_path):
    (tmp_path/'preexisting.html').write_text('<style>body {color: cyan; background: magenta;}</style>')
    (tmp_path/'page.html').write_text('<style>body {color: cyan;}</style>')
    report = snapshot(tmp_path,['page.html'],requirements_for(GOAL))
    assert not report['ok'] and list(report['files']) == ['page.html']


@pytest.mark.parametrize('path',['../note.txt','/tmp/note.txt','.git/config.txt','.gigaforge/result.txt','credentials.txt','secrets/note.txt','a//note.txt','a/./note.txt','a\\note.txt','a\nnote.txt','bad.bin','missing.txt'])
def test_invalid_or_unavailable_path_fails_closed(tmp_path,path):
    report = snapshot(tmp_path,[path],requirements_for(GOAL))
    assert report == {'status':'unavailable'} and message(report) is None


def test_symlinks_not_followed(tmp_path):
    real=tmp_path/'real';real.mkdir();(real/'note.txt').write_text('one two three four five')
    try:
        (tmp_path/'link.txt').symlink_to(real/'note.txt')
        (tmp_path/'alias').symlink_to(real,target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('no symlink support')
    for path in ('link.txt','alias/note.txt'):
        assert snapshot(tmp_path,[path],requirements_for('exactly 5 words'))['status']=='unavailable'


@pytest.mark.parametrize('data',[b'x'*(MAX_BYTES+1), b'bad\x00data', b'\xff'])
def test_bounded_text_only(tmp_path,data):
    (tmp_path/'note.txt').write_bytes(data)
    assert snapshot(tmp_path,['note.txt'],requirements_for(GOAL))['status']=='unavailable'


def test_total_byte_and_file_limits(tmp_path):
    for i in range(9): (tmp_path/f'{i}.txt').write_bytes(b'x'*(MAX_BYTES//2+1))
    reqs=requirements_for(GOAL)
    assert snapshot(tmp_path,['0.txt','1.txt'],reqs)['status']=='unavailable'
    assert snapshot(tmp_path,[f'{i}.txt' for i in range(9)],reqs)['status']=='unavailable'


def test_no_unrecognized_goal_and_duplicate_labels():
    assert not requirements_for('Fix parser')
    assert not requirements_for('exactly 5 words and exactly 5 words')
    assert not requirements_for('exactly '+'9'*5000+' words')
    assert snapshot('.',[],requirements_for(GOAL)) == {'status':'not_applicable'}


def test_not_comparing_different_contract(tmp_path):
    (tmp_path/'a.html').write_text('<style>body{color:cyan}</style>')
    a=snapshot(tmp_path,['a.html'],requirements_for('cyan'))
    b=snapshot(tmp_path,['a.html'],requirements_for(GOAL),a)
    assert not b['regressed'] and a['contract']!=b['contract']


def test_hint_bounded_and_no_raw_file_derived_phrase(tmp_path):
    p=tmp_path/'a.txt';p.write_text('this is where we SECRET_CONTENT')
    reqs=[Requirement('substance','substantive text')]
    result=snapshot(tmp_path,['a.txt'],reqs)
    assert 'SECRET_CONTENT' not in str(result) and 'SECRET_CONTENT' not in message(result)['content']
    result['missing']=['x'*2000]
    assert message(result) is None


def test_mode_genome_and_recovery_identity(monkeypatch):
    from gigaforge.core.continuity import environment_id
    old=Genome();new=replace(old,compass='active')
    assert old.id==fingerprint(old.identity_fields()) and 'compass' not in old.identity_fields()
    assert new.id!=old.id and new in old.neighbors() and old.env()['GIGAFORGE_COMPASS']=='off'
    assert compass_mode(None)=='off'
    with pytest.raises(ValueError): compass_mode('unknown')
    monkeypatch.setenv('GIGAFORGE_CONTINUITY_ID','a'*64)
    for key in ('GIGAFORGE_INTELLIGENCE','GIGAFORGE_NAVIGATION','GIGAFORGE_COMPASS'):monkeypatch.setenv(key,'off')
    for key in ('GIGAFORGE_ENERGY_LEDGER','GIGAFORGE_ENERGY_ID','GIGAFORGE_GOAL_PROPOSAL'):monkeypatch.delenv(key,raising=False)
    assert environment_id()=='a'*64
    monkeypatch.setenv('GIGAFORGE_COMPASS','active');assert environment_id()!='a'*64


def test_exact_count_witness_identifies_closest_written_file(tmp_path):
    (tmp_path/'a').mkdir()
    (tmp_path/'a'/'note.txt').write_text('one two three four')
    (tmp_path/'note.txt').write_text('one')
    report=snapshot(tmp_path,['note.txt','a/note.txt'],requirements_for('exactly 5 words'))
    assert report['measurements']==[{'label':'exactly 5 words','file':'a/note.txt','unit':'words','actual':4,'minimum':5,'maximum':5}]
    assert '"actual":4' in message(report)['content']


def test_optional_budget_never_shrinks_output():
    from gigaforge.compass import fits_budget
    assert fits_budget(100,120,task=200,phase_in=200,phase_out=80,ceiling=80)
    assert not fits_budget(100,121,task=200,phase_in=200,phase_out=80,ceiling=80)
    assert not fits_budget(100,120,task=200,phase_in=119,phase_out=80,ceiling=80)
    assert not fits_budget(100,101,task=150,phase_in=200,phase_out=80,ceiling=80)
