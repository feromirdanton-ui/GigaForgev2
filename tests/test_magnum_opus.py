"""Dependency editor: exact preview/commit, no implicit execution or status changes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.workflow_templates import catalog
from gigaforge.desktop.intellectus import project_view

@pytest.fixture
def board(tmp_path):
    root=tmp_path/'project';root.mkdir()
    b=MissionBoard(root,tmp_path/'store')
    b.apply(0,'instantiateWorkflow',{'source':catalog(True)[0]['source']})
    return b

def payload(b, row, deps):
    return {'project':b.key,'id':row['id'],'deps':deps}

def test_preview_and_atomic_commit(board):
    before=board.snapshot(); a,b,c,d,e,f=before['tasks']; raw=board.path.read_bytes()
    p=payload(board,d,[]); preview=board.preview_dependencies(1,p)
    assert preview['removed']==1 and preview['newlyReady']==1
    assert {x['id'] for x in preview['changes']}=={d['id']}
    assert board.path.read_bytes()==raw
    saved=board.apply(1,'setDependencies',p)['board']; assert saved['revision']==2
    for old,new in zip(before['tasks'],saved['tasks']):
        assert all(old[k]==new[k] for k in ('title','brief','state','created','id'))
    assert saved['tasks'][3]['deps']==[] and not saved['tasks'][3]['blocked']

def test_transitive_layer_impact(board):
    a,b,c,d,e,f=board.snapshot()['tasks']
    p=payload(board,b,[]);r=board.preview_dependencies(1,p)
    assert r['newlyReady']==1 and len(r['changes'])==5
    assert next(t for t in r['changes'] if t['id']==f['id'])['afterLayer']==4
    after=board.apply(1,'setDependencies',p)['board']
    assert {t['id']:t['layer'] for t in after['tasks']}[f['id']]==4

@pytest.mark.parametrize('which',['self','cycle','duplicate','missing','bad_type','null','too_many','wrong_project'])
def test_invalid_preview_and_commit(board,which):
    a,b,c,d,e,f=board.snapshot()['tasks'];raw=board.path.read_bytes()
    deps={'self':[a['id']],'cycle':[f['id']],'duplicate':[b['id'],b['id']], 'missing':['f'*32],'bad_type':{},'null':None,'too_many':[b['id']]*25,'wrong_project':[]}[which]
    p=payload(board,a,deps)
    if which=='wrong_project':p['project']='other'
    with pytest.raises(ValueError):board.preview_dependencies(1,p)
    with pytest.raises(ValueError):board.apply(1,'setDependencies',p)
    assert board.path.read_bytes()==raw

@pytest.mark.parametrize('state',['doing','done'])
def test_started_task_cannot_gain_unfinished_prerequisite(board,state):
    a,b,*_=board.snapshot()['tasks'];board.apply(1,'saveTask',{'id':a['id'],'title':a['title'],'brief':a['brief'],'state':state,'deps':[]})
    p=payload(board,a,[b['id']]);raw=board.path.read_bytes()
    with pytest.raises(ValueError):board.preview_dependencies(2,p)
    with pytest.raises(ValueError):board.apply(2,'setDependencies',p)
    assert board.path.read_bytes()==raw

def test_project_and_revision_guard(board,tmp_path):
    a,b,*_=board.snapshot()['tasks'];p=payload(board,b,[])
    board.preview_dependencies(1,p)
    board.apply(1,'addDecision',{'task':a['id'],'title':'Keep','reason':'Evidence'})
    with pytest.raises(ValueError,match='Board changed'):board.preview_dependencies(1,p)
    with pytest.raises(ValueError,match='Board changed'):board.apply(1,'setDependencies',p)
    other=tmp_path/'other';other.mkdir();second=MissionBoard(other,tmp_path/'store')
    with pytest.raises(ValueError,match='Project changed'):second.apply(0,'setDependencies',p)
    assert not second.path.exists()

def test_concurrent_commit(board):
    a,b,c,*_=board.snapshot()['tasks'];p=payload(board,c,[a['id']]);board.preview_dependencies(1,p)
    def run(_):
        try:board.apply(1,'setDependencies',p);return True
        except ValueError:return False
    with ThreadPoolExecutor(max_workers=8) as pool: assert sum(pool.map(run,range(8)))==1
    assert board.snapshot()['revision']==2

def test_disk_failure_keeps_board(board,monkeypatch):
    a,b,*_=board.snapshot()['tasks'];raw=board.path.read_bytes();p=payload(board,b,[])
    def fail(*args,**kwargs):raise OSError('disk failure')
    monkeypatch.setattr(board,'_write',fail)
    with pytest.raises(OSError):board.apply(1,'setDependencies',p)
    assert raw==board.path.read_bytes()

def test_project_view_exposes_revision(board,monkeypatch):
    import gigaforge.desktop.intellectus as view
    monkeypatch.setattr(view,'MissionBoard',lambda root:board)
    result=project_view(board.root,{'ok':True,'runs':[]})
    assert result['boardRevision']==1 and result['boardProject']==board.key
    assert 'board' not in result['errors']

def test_qml_wiring():
    p=Path(__file__).parents[1]/'gigaforge/desktop'
    q=(p/'qml/IntellectusPage.qml').read_text();bridge=(p/'qml_bridge.py').read_text()
    for name in ('opusDependencyPreview','opusDependencySave'):
        assert 'bridge.'+name+'(' in q and 'def '+name+'(' in bridge
    assert 'cancelLinks(); bridge.cancelIntellectusPreview()' in q
    assert 'focusBranch:root.workflowFocus' in q


def test_next_actions_review_and_readiness(board):
    from gigaforge.desktop.intellectus import next_actions
    a,b,c,d,e,f=board.snapshot()['tasks']
    assert next_actions([a,b,c,d,e,f],[],execution_available=False)==[]
    out=next_actions([a,b,c,d,e,f],[],execution_available=True)
    assert len(out)==1 and out[0]['task']==a['id'] and out[0]['unlocks']==1
    run={'id':'r','task':a['id'],'displayState':'ended','review':'unreviewed'}
    for state,review,kind in [('running','unreviewed','running'),('unconfirmed','unreviewed','unconfirmed'),('ended','unreviewed','review'),('runtime_error','unreviewed','review'),('ended','accepted','accepted'),('ended','changes_requested','revision'),('not_started','unreviewed','ready')]:
        out=next_actions([a,b,c,d,e,f],[{**run,'displayState':state,'review':review}],execution_available=True)
        assert len(out)==1 and out[0]['kind']==kind
        assert out[0]['run']==('' if kind in ('ready','accepted') else 'r')
    assert next_actions([a,b,c,d,e,f],[{**run,'review':'accepted'},run],execution_available=True)[0]['kind']=='accepted'


def test_next_actions_prioritize_review_and_actual_unlocks():
    from gigaforge.desktop.intellectus import next_actions
    def t(i,blocked=(),state='todo'):
        return {'id':i,'title':i,'layer':1,'state':state,'blocked':list(blocked)}
    rows=[t('a'),t('b'),t('c',['b']),t('d',['b']),t('e',['a','b']),t('f',state='done')]
    result=next_actions(rows,[{'task':'f','id':'run','displayState':'unconfirmed','review':'unreviewed'}],execution_available=True)
    assert [r['task'] for r in result]==['f','b','a']
    assert [r['unlocks'] for r in result]==[0,2,0]
