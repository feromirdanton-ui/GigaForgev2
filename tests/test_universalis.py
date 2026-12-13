import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from gigaforge.desktop.universalis import LivingCanvas, canvas_rows
from gigaforge.desktop.intellectus import WorkspacePins, artifact_preview

@pytest.fixture
def project(tmp_path):
    root=tmp_path/'project';root.mkdir()
    for i in range(5): (root/f'f{i}.txt').write_text(f'content {i}',encoding='utf-8')
    return root, tmp_path/'canvas'

def row(i): return {'kind':'file','id':f'f{i}.txt','title':f'File {i}'}

def test_reopen_order_and_independent_pins(project):
    root,storage=project;c=LivingCanvas(root,storage)
    s=c.snapshot();assert s['rows']==[]
    out=c.save(s['project'],0,[row(2),row(0)])
    assert [r['id'] for r in LivingCanvas(root,storage).snapshot()['rows']]==['f2.txt','f0.txt']
    assert out['revision']==1
    assert WorkspacePins(root,storage.parent/'pins').snapshot()['rows']==[]
    assert 'content 2' not in c.path.read_text()
    assert artifact_preview(root,'f2.txt')['text']=='content 2'

def test_project_token(project):
    root,storage=project;other=root.parent/'other';other.mkdir()
    a=LivingCanvas(root,storage);b=LivingCanvas(other,storage)
    with pytest.raises(ValueError,match='another project'):b.save(a.key,0,[])
    assert not b.path.exists()

def test_concurrent_revision(project):
    root,storage=project;c=LivingCanvas(root,storage)
    def run(i):
        try: return c.save(c.key,0,[row(i)])['revision']
        except ValueError:return None
    with ThreadPoolExecutor(max_workers=4) as ex: results=list(ex.map(run,range(4)))
    assert results.count(1)==1 and results.count(None)==3

@pytest.mark.parametrize('bad',[[row(i) for i in range(5)],[row(1),row(1)],[{'kind':'chat','id':'abc','title':'Chat'}],[{'kind':'file','id':'../secret','title':'Secret'}],[{'kind':'file','id':'.env','title':'Secret'}],[{'kind':'file','id':'/etc/passwd','title':'Secret'}],[{'kind':'mission','id':'bad','title':'Bad'}]])
def test_invalid_rows(bad):
    with pytest.raises(ValueError):canvas_rows(bad)

def test_new_missing_file_rejected_but_stale_removable(project):
    root,storage=project;c=LivingCanvas(root,storage)
    with pytest.raises((ValueError,OSError)):c.save(c.key,0,[{'kind':'file','id':'missing.txt','title':'Missing'}])
    c.save(c.key,0,[row(0),row(1)]);(root/'f0.txt').unlink()
    assert len(c.snapshot()['rows'])==2
    c.save(c.key,1,[row(1)]);assert len(c.snapshot()['rows'])==1

def test_corrupt_store_not_overwritten(project):
    root,storage=project;c=LivingCanvas(root,storage);c.save(c.key,0,[row(0)])
    c.path.write_text('{bad',encoding='utf-8');before=c.path.read_bytes()
    with pytest.raises(ValueError):c.save(c.key,1,[])
    assert c.path.read_bytes()==before

def test_failed_write_preserves_previous(project,monkeypatch):
    root,storage=project;c=LivingCanvas(root,storage);c.save(c.key,0,[row(0)]);before=c.path.read_bytes()
    def fail(*a,**kw):raise OSError('disk error')
    monkeypatch.setattr('gigaforge.desktop.universalis.atomic_store_write',fail)
    with pytest.raises(OSError):c.save(c.key,1,[row(1)])
    assert c.path.read_bytes()==before

def test_reference_only(project):
    root,storage=project;c=LivingCanvas(root,storage)
    rows=[{'kind':k,'id':str(i)*32,'title':k,'text':'should not persist'} for i,k in enumerate(['mission','session','run'])]
    r=c.save(c.key,0,rows)
    assert all(set(x)=={'key','kind','id','title'} for x in r['rows'])
    assert 'should not persist' not in c.path.read_text()

def test_read_saved_instruction_without_mutating(project):
    from gigaforge.desktop.universalis import record_preview
    from gigaforge.desktop.opus import MissionBoard
    from gigaforge.desktop.cognitio import WorkspaceLibrary
    root,storage=project;board=MissionBoard(root,storage/'board');lib=WorkspaceLibrary(root,storage/'lib')
    ident=board.apply(0,'saveTask',{'id':'','title':'Design','brief':'Verify optics','state':'todo','deps':[]})['id']
    sess=lib.save('draft','Draft','Unsent instruction','chat-a',[],'forge',False)
    before=(board.path.read_bytes(),lib.path.read_bytes())
    assert record_preview(root,'mission',ident,board=board)['text']=='Verify optics'
    assert record_preview(root,'session',sess['id'],library=lib)['text']=='Unsent instruction'
    assert before==(board.path.read_bytes(),lib.path.read_bytes())
    with pytest.raises(ValueError):record_preview(root,'session','f'*32,library=lib)
    with pytest.raises(ValueError):record_preview(root,'run','f'*32)


def test_qml_integration_static():
    from pathlib import Path
    import re
    q=Path(__file__).parents[1]/'gigaforge/desktop/qml'
    p=(q/'UniversalisPage.qml').read_text();i=(q/'IntellectusPage.qml').read_text();m=(q/'Main.qml').read_text();b=(q.parent/'qml_bridge.py').read_text()
    for slot in ('universalisCanvas','universalisSaveCanvas','requestUniversalisRecord'):
        assert 'def '+slot+'(' in b and 'bridge.'+slot+'(' in p
    assert 'UniversalisPage {' in i and 'canvasPage.reset()' in i and 'onCanvasActiveChanged' in p
    assert 'clearPreviews()' in p and 'bridge.cancelIntellectusPreview()' in p
    assert re.findall(r'sequence:\s*"Ctrl\+Shift\+U"',m)==['sequence: "Ctrl+Shift+U"']
