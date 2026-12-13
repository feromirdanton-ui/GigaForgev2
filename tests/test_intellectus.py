"""INTELLECTUS model, local storage and preview regressions; no provider required."""
import base64
import json
from pathlib import Path
import pytest
from gigaforge.desktop.intellectus import WorkspacePins, artifact_preview, project_view, TEXT_LIMIT, PNG_LIMIT
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.orchestra import Orchestra, ExecutionTrace
from gigaforge.desktop.cognitio import WorkspaceLibrary

@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME',str(tmp_path/'config'))
    # Windows tests also isolate the preference root.
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'config'))
    for module in ('intellectus','opus','orchestra','cognitio'):
        monkeypatch.setattr('gigaforge.desktop.'+module+'._preferences_path', lambda: tmp_path/'config'/'desktop.json')
    root=tmp_path/'project';root.mkdir();(root/'main.qml').write_text('Item {}\n',encoding='utf-8')
    return root

def row(kind,id,title='Title'):
    return {'kind':kind,'id':id,'title':title,'key':'forged-key-ignored'}

def add(board,title,state='todo',deps=()):
    return board.apply(board.snapshot()['revision'],'saveTask',{'id':'','title':title,'brief':'Private brief','state':state,'deps':list(deps)})['id']

def test_pins_restart_and_project_isolation(project,tmp_path):
    pins=WorkspacePins(project); assert pins.snapshot()=={'revision':0,'rows':[]}
    result=pins.save(0,[row('page','intellectus'),row('file','main.qml'),row('chat','abc-1'),row('mission','a'*32)])
    assert result['revision']==1 and result['rows'][1]['key']=='file:main.qml'
    assert WorkspacePins(project).snapshot()==result
    other=tmp_path/'other';other.mkdir();assert not WorkspacePins(other).snapshot()['rows']
    assert 'Item {}' not in pins.path.read_text()

def test_revision_and_atomic_failure(project,monkeypatch):
    pins=WorkspacePins(project);pins.save(0,[row('file','main.qml')]);before=pins.path.read_bytes()
    with pytest.raises(ValueError):pins.save(0,[])
    def fail(*args):raise OSError('simulated disk failure')
    monkeypatch.setattr('gigaforge.desktop.intellectus.os.replace',fail)
    with pytest.raises(OSError):pins.save(1,[])
    assert pins.path.read_bytes()==before and not list(pins.path.parent.glob('.intellectus-*'))

def test_stale_reference_can_be_removed(project):
    p=WorkspacePins(project);p.save(0,[row('file','main.qml')]);(project/'main.qml').unlink()
    assert p.snapshot()['rows'][0]['id']=='main.qml'
    assert p.save(1,[row('file','main.qml'),row('page','forge')])['revision']==2
    assert p.save(2,[])['rows']==[]
    with pytest.raises(OSError):p.save(3,[row('file','main.qml')])

@pytest.mark.parametrize('bad',[row('page','bad'),row('file','../x'),row('file','/root'),row('file','.env'),row('file','a\\b'),row('file','.git/config'),row('file','.gigaforge/chat/x'),row('chat','../../x'),row('session','abc'),row('unknown','abc'),row('page','forge',''),row('page','forge','x\x00'),row('page','forge','a'*161),{'kind':[]},None])
def test_invalid_pins(project,bad):
    p=WorkspacePins(project)
    with pytest.raises((ValueError,OSError)):p.save(0,[bad])
    assert p.snapshot()=={'revision':0,'rows':[]}

def test_pin_limits_duplicate_and_corrupt(project):
    p=WorkspacePins(project)
    for items in ([row('page','forge')]*2,[row('chat',str(i)) for i in range(9)]):
        with pytest.raises(ValueError):p.save(0,items)
    p.save(0,[row('page','forge')]);p.path.write_text('{')
    with pytest.raises(ValueError):p.snapshot()
    with pytest.raises(ValueError):p.save(1,[])
    assert p.path.read_text()=='{'

def test_project_view_real_stores(project):
    b=MissionBoard(project);a=add(b,'Architecture','done');c=add(b,'Implementation',deps=[a]);d=add(b,'Review',deps=[c])
    b.apply(b.snapshot()['revision'],'addArtifact',{'task':c,'path':'main.qml'})
    lib=WorkspaceLibrary(project);s=lib.save('draft','Saved task','Private text','chat-1',[],'forge',False)
    o=Orchestra(project);r,_=o.begin(c,b.snapshot()['revision'],'Developer',True);o.finish(r,'ended',ExecutionTrace().snapshot())
    result=project_view(project,{'ok':True,**o.view()})
    assert not result['errors'] and len(result['tasks'])==3 and result['recommendations']==[c]
    assert result['artifacts'][0]['task']==c and result['sessions'][0]['id']==s['id']
    assert result['runs'][0]['review']=='unreviewed' and result['runs'][0]['displayState']=='ended'
    assert 'Private text' not in str(result) and 'Private brief' not in str(result)

def test_independent_failure(project):
    b=MissionBoard(project);a=add(b,'Task')
    lib=WorkspaceLibrary(project);lib.save('template','Template','x','',[],'forge',False)
    b.path.write_text('{')
    result=project_view(project,{'ok':False,'error':'unavailable'})
    assert 'board' in result['errors'] and 'execution' in result['errors'] and len(result['sessions'])==1
    assert not result['tasks']

def test_text_preview_and_truncation(project):
    p=project/'main.qml';raw=b'<html>\n<script>never execute</script>\n';p.write_bytes(raw)
    r=artifact_preview(project,'main.qml');assert r['kind']=='text' and r['text']==raw.decode() and not r['truncated']
    p.write_bytes(b'a'*(TEXT_LIMIT-1)+'Ж'.encode()+b'z');r=artifact_preview(project,'main.qml')
    assert r['truncated'] and r['text']=='a'*(TEXT_LIMIT-1) and p.stat().st_size==TEXT_LIMIT+2

@pytest.mark.parametrize('raw',[b'\xff',b'abc\x00def'])
def test_binary_disguised_text(project,raw):
    (project/'main.qml').write_bytes(raw);assert artifact_preview(project,'main.qml')['kind']=='metadata'

@pytest.mark.parametrize('path',['../x','/etc/passwd','.env','.git/config','.gigaforge/chat/x','main.qml/..','missing','a\\b','C:/x'])
def test_preview_path_validation(project,path):
    (project/'.env').write_text('secret')
    with pytest.raises((OSError,ValueError)):artifact_preview(project,path)

def test_preview_symlink(project,tmp_path):
    other=tmp_path/'secret';other.write_text('secret');(project/'linked.txt').symlink_to(other)
    with pytest.raises(ValueError):artifact_preview(project,'linked.txt')
    (project/'dir').symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError):artifact_preview(project,'dir/secret')

def test_preview_png_and_metadata(project):
    # Actual 1×1 PNG; the preview transports bytes but never executes markup.
    raw=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a6ZkAAAAASUVORK5CYII=')
    p=project/'pixel.png';p.write_bytes(raw);r=artifact_preview(project,'pixel.png')
    assert r['kind']=='image' and r['width']==r['height']==1 and base64.b64decode(r['source'].split(',')[1])==raw
    p.write_bytes(raw[:16]+b'\xff'*8+raw[24:]);assert artifact_preview(project,'pixel.png')['kind']=='metadata'
    p.write_bytes(b'0'*(PNG_LIMIT+1));assert artifact_preview(project,'pixel.png')['kind']=='metadata'
    (project/'archive.zip').write_bytes(b'PK');assert artifact_preview(project,'archive.zip')=={'kind':'metadata','path':'archive.zip','size':2}

def test_wiring_static():
    import re
    from collections import Counter
    q=Path(__file__).parents[1]/'gigaforge/desktop/qml';main=(q/'Main.qml').read_text();p=(q/'IntellectusPage.qml').read_text();bridge=(q.parent/'qml_bridge.py').read_text()
    for slot in ('intellectusPins','intellectusSavePins','intellectusView','requestIntellectusPreview','cancelIntellectusPreview'):
        assert 'def '+slot+'(' in bridge and 'bridge.'+slot+'(' in p+main
    assert 'IntellectusPage {' in main and 'IntellectusShelf {' in main and 'id: "intellectus"' in main
    assert 'intellectusPins = []' in main and 'loadIntellectusPins()' in main and 'intellectusPage.reset()' in main
    assert 'host.openProjectFile(root.selectedMaterial)' in p and 'bridge.attachProjectContext(root.selectedMaterial)' in p and 'host.restoreCognitioItem' in p
    assert 'textFormat:TextEdit.PlainText' in p and 'submitPrompt(' not in p
    counts=Counter(re.findall(r'sequence:\s*"([^"]+)"',main));assert all(v==1 for v in counts.values()) and counts['Ctrl+Shift+I']==1

def test_native_smoke():
    pytest.importorskip('PySide6')
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
    from PySide6.QtCore import QUrl,QObject,Slot,Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine,QQmlComponent,QQmlPropertyMap
    app=QGuiApplication.instance() or QGuiApplication([])
    class Bridge(QQmlPropertyMap):
        intellectusPreviewChanged=Signal()
        @Slot()
        def cancelIntellectusPreview(self): pass
        @Slot(str,result=bool)
        def requestIntellectusPreview(self,path): return False
        @Slot(result='QVariantMap')
        def intellectusView(self):return {'tasks':[],'artifacts':[],'sessions':[],'runs':[],'recommendations':[],'errors':{}}
    engine=QQmlEngine();bridge=Bridge()
    for k,v in {'appearanceTheme':'jubilee','isLightTheme':False,'density':'compact','running':False,'openPath':'','files':[],'researchLibrary':[],'attachments':[],'activeSessionId':'','intellectusPreviewBusy':False,'intellectusPreviewResult':{}}.items():bridge.insert(k,v)
    engine.rootContext().setContextProperty('bridge',bridge)
    q=Path(__file__).parents[1]/'gigaforge/desktop/qml'
    source=f'''import QtQuick\nimport QtQuick.Controls\nimport "{q.as_uri()}" as Components\nApplicationWindow {{ id:win; width:640; height:560; visible:true; property string lang:"ru"; Components.IntellectusPage {{ anchors.fill:parent; host:win }} }}'''
    c=QQmlComponent(engine);c.setData(source.encode(),QUrl.fromLocalFile(str(q/'intellectus_smoke.qml')))
    w=c.create();assert w is not None,'\n'.join(e.toString() for e in c.errors());app.processEvents();assert w.findChild(QObject,'intellectusPage') is not None
    w.deleteLater();app.processEvents()
