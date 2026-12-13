import json
from pathlib import Path
import pytest
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.orchestra import Orchestra, ExecutionTrace, MAX_TEXT

@pytest.fixture
def setup(tmp_path):
    root=tmp_path/'project';root.mkdir()
    b=MissionBoard(root,tmp_path/'board')
    def add(title,deps=(),state='todo'):
        return b.apply(b.snapshot()['revision'],'saveTask',{'id':'','title':title,'brief':'Test criteria','state':state,'deps':list(deps)})['id']
    a=add('Architecture'); c=add('Implementation',[a]); d=add('Documentation')
    return root,b,Orchestra(root,tmp_path/'orchestra',b),a,c,d

def start(s):
    _,b,o,a,_,_=s
    return o.begin(a,b.snapshot()['revision'],'Review team',True)

def test_prepare_and_restart(setup):
    root,b,o,a,c,d=setup
    i,p=start(setup)
    assert p=='Task: Architecture\n\nTest criteria'
    assert o.view(i)['runs'][0]['displayState']=='running'
    other=Orchestra(root,o.path.parent,b)
    r=other.view()['runs'][0]
    assert r['displayState']=='unconfirmed' and r['task']==a and r['profile']=='Review team' and r['subagents'] is True
    assert p not in o.path.read_text()
    assert b.snapshot()['tasks'][0]['state']=='todo'
    assert c not in o.view()['recommendations'] and d in o.view()['recommendations']

@pytest.mark.parametrize('which',['blocked','done','stale','unknown'])
def test_reject_launch(setup,which):
    _,b,o,a,c,d=setup
    revision=b.snapshot()['revision']; task=a
    if which=='blocked': task=c
    if which=='done':
        b.apply(revision,'saveTask',{'id':a,'title':'Architecture','brief':'Test criteria','state':'done','deps':[]});revision+=1
    if which=='stale': revision-=1
    if which=='unknown':task='0'*32
    with pytest.raises(ValueError):o.begin(task,revision,'',False)
    assert not o.view()['runs']

@pytest.mark.parametrize('terminal',['ended','runtime_error','not_started'])
def test_finish_and_review(setup,terminal):
    _,b,o,a,c,d=setup;i,_=start(setup)
    trace=ExecutionTrace();trace.accept({'kind':'say','data':{'completion_report':True,'task_mode':'agent','accepted':False,'verification_status':'failed','checks':[{'status':'failed'}]}})
    with pytest.raises(ValueError):o.review(i,'accepted')
    o.finish(i,terminal,trace.snapshot());r=o.view()['runs'][0]
    assert r['state']==terminal and r['trace']['report']['accepted'] is False
    if terminal=='not_started':
        with pytest.raises(ValueError):o.review(i,'accepted')
    else:
        o.review(i,'changes_requested');assert o.view()['runs'][0]['review']=='changes_requested'
    with pytest.raises(ValueError):o.finish(i,'ended',{})
    assert b.snapshot()['tasks'][0]['state']=='todo'

def test_event_trace_long_and_unknown():
    t=ExecutionTrace()
    for _ in range(1200):t.accept({'kind':'tool','text':'private output','data':{'name':'read_file'}})
    t.accept({'kind':'step','data':{'event':'subagent.start','name':'researcher'}})
    t.accept({'kind':'step','data':{'event':'subagent.finish','name':'researcher'}})
    t.accept({'kind':'step','data':{'event':'subagent.finish','name':'reviewer','ok':False}})
    t.accept({'kind':'say','data':{'completion_report':True,'task_mode':'goal','accepted':True}})
    s=t.snapshot();assert s['counts']=={'step':3,'tool':1200,'error':0} and len(s['events'])==40
    assert s['agents'][0]['unknown']==1 and s['agents'][1]['failed']==1 and s['report'] is None
    assert 'private output' not in str(s)
    t.accept({'kind':'say','data':{'completion_report':True,'task_mode':'agent','accepted':True,'verification_status':'unavailable','checks':[{}]}})
    assert t.snapshot()['report']=={'verification':'unavailable','accepted':True,'checks':{'unknown':1},'checkCount':1}

def test_baselines_and_diff(setup):
    root,b,o,*_=setup;p=root/'source.qml';p.write_bytes(b'old\nlast')
    i=o.capture('source.qml');assert o.diff(i)['same'];p.write_bytes(b'new\nlast!')
    d=o.diff(i);assert not d['same'] and '-old' in d['diff'] and '+new' in d['diff'] and 'No newline' in d['diff']
    assert 'text' not in o.view()['baselines'][0];assert p.read_bytes()==b'new\nlast!'
    o.remove('baselines',i);assert p.exists()

@pytest.mark.parametrize('path',['../outside','/etc/passwd','.env','.git/config','a\\b','missing'])
def test_bad_path(setup,path):
    with pytest.raises((ValueError,OSError)):setup[2].capture(path)

@pytest.mark.parametrize('raw',[b'\x00',b'\xff',b'x'*(MAX_TEXT+1)])
def test_bad_text(setup,raw):
    root,_,o,*_=setup;(root/'bad.txt').write_bytes(raw)
    with pytest.raises((ValueError,UnicodeError)):o.capture('bad.txt')

def test_no_symlink(setup,tmp_path):
    root,_,o,*_=setup;p=tmp_path/'outside';p.write_text('secret');(root/'link').symlink_to(p)
    with pytest.raises(ValueError):o.capture('link')

def test_live_receipt_not_removed(setup):
    o=setup[2];i,_=start(setup)
    with pytest.raises(ValueError):o.remove('runs',i,i)
    assert o.view(i)['runs'][0]['id']==i

def test_isolation_and_corruption(setup,tmp_path):
    root,b,o,*_=setup;start(setup);other=tmp_path/'other';other.mkdir();assert not Orchestra(other,o.path.parent,MissionBoard(other,tmp_path/'board')).view()['runs']
    o.path.write_text('{')
    with pytest.raises(ValueError):o.view()

def test_bridge_wiring():
    import re
    from collections import Counter
    desktop=Path(__file__).parents[1]/'gigaforge/desktop'
    main=(desktop/'qml/Main.qml').read_text();dock=(desktop/'qml/OrchestraDock.qml').read_text();bridge=(desktop/'qml_bridge.py').read_text()
    for slot in ('orchestraView','orchestraLaunch','orchestraReview','orchestraCapture','orchestraDiff','orchestraRemove'):
        assert 'def '+slot+'(' in bridge and 'bridge.'+slot+'(' in main+dock
    assert 'self.submitPrompt(prompt)' in bridge and 'self._orchestra_live[2].accept(row)' in bridge
    assert 'self._finish_orchestra("runtime_error" if error else "ended")' in bridge
    assert '|| orchestraDock.visible' in main and 'orchestraDock.close()' in main
    counts=Counter(re.findall(r'sequence:\s*"([^"]+)"',main));assert all(v==1 for v in counts.values()) and counts['Ctrl+Shift+R']==1


def test_qml_native_smoke():
    pytest.importorskip('PySide6')
    import os
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
    from PySide6.QtCore import QUrl, QObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine, QQmlComponent, QQmlPropertyMap
    app=QGuiApplication.instance() or QGuiApplication([])
    engine=QQmlEngine();bridge=QQmlPropertyMap()
    for key,value in {'appearanceTheme':'jubilee','isLightTheme':False,'density':'compact','running':False,'connected':False,'openPath':'','mode':'agent','modelName':'Test','approvalMode':'ask','agentProfiles':[],'activeAgentProfileId':'','useSubagents':False}.items():bridge.insert(key,value)
    engine.rootContext().setContextProperty('bridge',bridge)
    directory=Path(__file__).parents[1]/'gigaforge/desktop/qml'
    source=f'''import QtQuick
import QtQuick.Controls
import "{directory.as_uri()}" as Components
ApplicationWindow {{ id:win; width:1024; height:740; visible:true; property string lang:"ru"; Components.OrchestraDock {{ objectName:"orchestra"; host:win }} }}'''
    c=QQmlComponent(engine);c.setData(source.encode(),QUrl.fromLocalFile(str(directory/'orchestra_smoke.qml')))
    w=c.create();assert w is not None,'\n'.join(e.toString() for e in c.errors());dock=w.findChild(QObject,'orchestra');assert dock is not None
    dock.setProperty('visible',True);app.processEvents();assert dock.property('visible');dock.setProperty('visible',False);w.deleteLater();app.processEvents()
