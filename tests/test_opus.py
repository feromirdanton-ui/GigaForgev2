import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from gigaforge.desktop.opus import MissionBoard, fingerprint, MAX_TASKS, MAX_FILE_BYTES

@pytest.fixture
def board(tmp_path):
    root=tmp_path/'project';root.mkdir();(root/'main.qml').write_text('test content')
    return MissionBoard(root,tmp_path/'storage')

def apply(b,action,**payload): return b.apply(b.snapshot()['revision'],action,payload)
def task(b,title='Task',state='todo',deps=None,brief='Make a result',id=''):
    return apply(b,'saveTask',id=id,title=title,state=state,deps=deps or [],brief=brief)['id']
def row(b,i): return next(t for t in b.snapshot()['tasks'] if t['id']==i)

def test_reload_project_isolation(board,tmp_path):
    a=task(board,'Миссия'); assert MissionBoard(board.root,board.path.parent).snapshot()==board.snapshot()
    root=tmp_path/'other';root.mkdir();assert MissionBoard(root,board.path.parent).snapshot()['tasks']==[]
    assert row(board,a)['layer']==1

def test_dependencies_and_layers(board):
    a=task(board,'A');b=task(board,'B',deps=[a]);c=task(board,'C',deps=[b]);d=task(board,'D',deps=[a,b,c])
    assert row(board,a)['dependents']==[b,d];assert row(board,d)['layer']==4
    assert row(board,d)['blocked']==[a,b,c]
    with pytest.raises(ValueError):task(board,'D',state='done',deps=[a,b,c],id=d)
    with pytest.raises(ValueError):board.prepare(d)
    task(board,'A',state='done',id=a); assert not row(board,b)['blocked'];assert 'Make a result' in board.prepare(b)
    task(board,'B',state='done',deps=[a],id=b);task(board,'C',state='doing',deps=[b],id=c)
    with pytest.raises(ValueError):task(board,'A',id=a)
    assert row(board,a)['state']=='done'
    with pytest.raises(ValueError):board.prepare(a)

def test_cycle_rejected_atomically(board):
    a=task(board,'A');b=task(board,'B',deps=[a]);c=task(board,'C',deps=[b]);raw=board.path.read_bytes()
    for deps in ([a],[b],[c]):
        with pytest.raises(ValueError,match='cycle'):task(board,'A',deps=deps,id=a)
        assert board.path.read_bytes()==raw

@pytest.mark.parametrize('bad',[['x'],[None],['a'*32],['a'*32]*25,{'x':1}])
def test_bad_dependencies(board,bad):
    with pytest.raises(ValueError):task(board,deps=bad)
    assert board.snapshot()['tasks']==[]

def test_duplicate_dependencies(board):
    a=task(board)
    with pytest.raises(ValueError):task(board,deps=[a,a])

@pytest.mark.parametrize('kwargs',[{'title':' '},{'title':'x'*161},{'brief':'x'*12001},{'state':'verified'},{'title':'\ud800'},{'brief':'\0'}])
def test_invalid_task(board,kwargs):
    with pytest.raises((ValueError,UnicodeError)):task(board,**kwargs)


def test_decision_and_deletion_guards(board):
    a=task(board);b=task(board,deps=[a]);d=apply(board,'addDecision',task=a,title='Use reference',reason='Preserve optics')['id']
    with pytest.raises(ValueError):apply(board,'deleteTask',id=a)
    apply(board,'deleteTask',id=b)
    with pytest.raises(ValueError):apply(board,'deleteTask',id=a)
    apply(board,'deleteDecision',id=d);apply(board,'deleteTask',id=a);assert not board.snapshot()['tasks']


def test_artifact_baseline_and_change(board):
    a=task(board);i=apply(board,'addArtifact',task=a,path='main.qml')['id'];raw=board.path.read_text()
    assert 'test content' not in raw;assert board.compare(i)['state']=='same'
    p=board.root/'main.qml';p.write_text('new content');assert board.compare(i)['state']=='changed'
    p.unlink();assert board.compare(i)['state']=='unavailable'
    with pytest.raises(ValueError):apply(board,'deleteTask',id=a)
    p.write_text('keep me');apply(board,'deleteArtifact',id=i);assert p.read_text()=='keep me'

@pytest.mark.parametrize('path',['../outside','/etc/passwd','.env','.git/config','missing.qml','a/../main.qml','C:/secret','main.qml\\x'])
def test_artifact_path_guard(board,path):
    (board.root/'.env').write_text('secret');a=task(board)
    with pytest.raises((ValueError,OSError)):apply(board,'addArtifact',task=a,path=path)
    assert not board.snapshot()['artifacts']

def test_symlink_swap(board,tmp_path):
    a=task(board);i=apply(board,'addArtifact',task=a,path='main.qml')['id'];p=board.root/'main.qml';p.unlink();outside=tmp_path/'outside';outside.write_text('secret');p.symlink_to(outside)
    assert board.compare(i)['state']=='unavailable'

def test_large_file(board):
    p=board.root/'big';p.touch()
    with p.open('r+b') as f:f.truncate(MAX_FILE_BYTES+1)
    with pytest.raises(ValueError):fingerprint(board.root,'big')


def test_revision_and_thread_conflict(board):
    rev=board.snapshot()['revision'];args={'id':'','title':'Parallel','brief':'','state':'todo','deps':[]}
    def go(_):
        try:board.apply(rev,'saveTask',args);return True
        except ValueError:return False
    with ThreadPoolExecutor(max_workers=8) as pool: assert sum(pool.map(go,range(12)))==1
    assert len(board.snapshot()['tasks'])==1


def test_failed_write_preserves_previous(board,monkeypatch):
    task(board);before=board.path.read_bytes()
    def fail(*args):raise OSError('disk error')
    monkeypatch.setattr('gigaforge.desktop.opus.os.replace',fail)
    with pytest.raises(OSError):task(board,'Other')
    assert before==board.path.read_bytes() and list(board.path.parent.glob('*.tmp'))==[]


def test_capacity_and_layers(board):
    dep=[]
    for i in range(MAX_TASKS): dep=[task(board,str(i),deps=dep)]
    assert row(board,dep[0])['layer']==MAX_TASKS
    with pytest.raises(ValueError):task(board,'Overflow')

@pytest.mark.parametrize('mutator',[lambda d:d.update(version=2),lambda d:d.update(project='other'),lambda d:d.update(tasks={}),lambda d:d.update(revision=True),lambda d:d['tasks'][0].update(deps=[{}]),lambda d:d['tasks'][0].update(state='verified'),lambda d:d['tasks'][0].update(title=None)])
def test_invalid_storage_fails_closed(board,mutator):
    task(board);data=json.loads(board.path.read_text());mutator(data);board.path.write_text(json.dumps(data));before=board.path.read_bytes()
    with pytest.raises(ValueError):board.snapshot()
    with pytest.raises(ValueError):board.apply(1,'saveTask',{})
    assert board.path.read_bytes()==before


def test_duplicate_artifacts(board):
    a=task(board);apply(board,'addArtifact',task=a,path='main.qml')
    with pytest.raises(ValueError):apply(board,'addArtifact',task=a,path='main.qml')
    assert len(board.snapshot()['artifacts'])==1


def test_workflow_template(board):
    from gigaforge.desktop.cognitio import WorkspaceLibrary
    a=task(board,'Prerequisite');b=task(board,'Reusable mission',deps=[a],brief='Create and check')
    with pytest.raises(ValueError):board.prepare(b)
    workflow=board.workflow(b);assert set(workflow)=={'title','text'}
    library=WorkspaceLibrary(board.root,board.path.parent/'library')
    saved=library.save('template',workflow['title'],workflow['text'],'',[],'forge',False)
    assert library.prepare(saved['id'],'another-chat')['text']=='Task: Reusable mission\n\nCreate and check'
    assert not library.items()[0]['attachments']
