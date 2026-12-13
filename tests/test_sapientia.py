"""Local discovery and dated projections: no provider or Qt needed."""
from pathlib import Path
import pytest
from gigaforge.desktop import sapientia as s
from gigaforge.desktop.intellectus import project_view
from gigaforge.desktop.cognitio import WorkspaceLibrary
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.orchestra import Orchestra, ExecutionTrace


def put(root, path, text):
    p=root/path;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(text if isinstance(text,bytes) else text.encode())
    return {'path':path}


def test_content_rank_and_normalization(tmp_path):
    files=[put(tmp_path,'z.md','свет и Ёлка\nёлка свет\nсвет\nёлка'),put(tmp_path,'a.md','подсветка ёлками'),put(tmp_path,'light.md','nothing')]
    result=s.discover(tmp_path,files,'СВЕТ ЕЛКА')
    assert result['scanned']==3 and result['totalMatches']==3
    assert [(r['path'],r['line']) for r in result['rows']]==[('z.md',1),('z.md',2),('a.md',1)]
    assert result['rows'][0]['exact']==2 and result['rows'][1]['exact']==2
    assert s.discover(tmp_path,files,'ёлка свет')['rows'][0]['line']==2


def test_phrase_and_original_unicode(tmp_path):
    files=[put(tmp_path,'a.py','Ｆｌｏｗ energy\nenergy flow\nflowing energy')]
    r=s.discover(tmp_path,files,'flow energy')
    assert [x['line'] for x in r['rows']]==[1,2,3]
    assert r['rows'][0]['text']=='Ｆｌｏｗ energy'
    assert r['rows'][0]['phrase'] is True


def test_index_and_path_scope(tmp_path):
    files=[put(tmp_path,'src/x.qml','phase exposure'),put(tmp_path,'docs/x.md','phase exposure')]
    put(tmp_path,'unindexed.txt','phase exposure')
    r=s.discover(tmp_path,files+files,'phase exposure','SRC/')
    assert r['candidates']==r['scanned']==1 and r['rows'][0]['path']=='src/x.qml'
    assert s.discover(tmp_path,files,'unmatched')['rows']==[]


def test_sensitive_and_alias_exclusion(tmp_path):
    root=tmp_path/'root';root.mkdir(); outside=tmp_path/'outside';outside.mkdir();(outside/'x.txt').write_text('phase secret')
    files=[put(root,'.env','phase secret'),put(root,'credentials/x.txt','phase secret'),put(root,'.git/config.txt','phase secret'),put(root,'.gigaforge/x.txt','phase secret'),put(root,'build/x.txt','phase secret'),put(root,'safe.txt','phase visible')]
    (root/'link.txt').symlink_to(outside/'x.txt');(root/'alias').symlink_to(outside,target_is_directory=True)
    files += [{'path':p} for p in ['link.txt','alias/x.txt','../outside/x.txt','/etc/passwd','C:/x.txt','safe.txt/..','bad\\x.txt']]
    r=s.discover(root,files,'phase')
    assert [x['path'] for x in r['rows']]==['safe.txt']
    assert 'secret' not in str(r) and r['skipped']==2


def test_binary_large_invalid_utf8_and_missing(tmp_path):
    files=[put(tmp_path,'large.txt',b'x'*(s.MAX_FILE+1)),put(tmp_path,'binary.txt',b'hello\x00world'),put(tmp_path,'encoding.txt',b'hello\xff'),put(tmp_path,'empty.txt',''),{'path':'missing.txt'}]
    r=s.discover(tmp_path,files,'hello')
    assert r['scanned']==1 and r['skipped']==4 and not r['rows']


def test_scan_and_byte_budgets(tmp_path,monkeypatch):
    files=[put(tmp_path,f'{i:03}.txt','needle\n') for i in range(10)]
    monkeypatch.setattr(s,'MAX_FILES',3)
    r=s.discover(tmp_path,files,'needle');assert r['limited'] and r['attempted']==3 and r['scanned']==3
    monkeypatch.setattr(s,'MAX_FILES',400);monkeypatch.setattr(s,'MAX_BYTES',15)
    r=s.discover(tmp_path,files,'needle');assert r['limited'] and r['bytes']<=15 and r['scanned']==2


def test_result_and_per_file_limits(tmp_path):
    files=[put(tmp_path,f'{i:03}.txt','needle\n'*10) for i in range(25)]
    r=s.discover(tmp_path,files,'needle')
    assert r['totalMatches']==250 and len(r['rows'])==60 and r['resultLimited']
    assert max(sum(h['path']==f['path'] for h in r['rows']) for f in files)==3


def test_long_line_and_score(tmp_path):
    files=[put(tmp_path,'x.txt','a'*500+' needle '+'b'*500),put(tmp_path,'needle.md','needle')]
    r=s.discover(tmp_path,files,'needle',current='needle.md')
    assert r['rows'][0]['path']=='needle.md' and r['rows'][1]['line']==1 and 'needle' in r['rows'][1]['text']
    assert len(r['rows'][1]['text'])<=322


def test_cancellation(tmp_path):
    f=[put(tmp_path,'x.txt','needle\n'*600)]
    checks=iter([False,True])
    assert s.discover(tmp_path,f,'needle',cancelled=lambda:next(checks))=={'cancelled':True}


@pytest.mark.parametrize('bad',['','?','a','a b','x'*161,'abc\nxyz',' '.join('a'+str(i) for i in range(13)),None])
def test_invalid_query(bad):
    with pytest.raises(ValueError):s.terms_for(bad)


def test_path_filter_validation(tmp_path):
    with pytest.raises(ValueError):s.discover(tmp_path,[],'phase','x'*161)


def test_timeline_actual_stores(tmp_path,monkeypatch):
    for module in ('intellectus','opus','orchestra','cognitio'):
        monkeypatch.setattr('gigaforge.desktop.'+module+'._preferences_path',lambda:tmp_path/'config'/'desktop.json')
    root=tmp_path/'project';root.mkdir();put(root,'x.txt','abc')
    b=MissionBoard(root);mid=b.apply(0,'saveTask',{'id':'','title':'Mission','brief':'PRIVATE','state':'todo','deps':[]})['id']
    b.apply(1,'addDecision',{'task':mid,'title':'Decision','reason':'PRIVATE'})
    b.apply(2,'addArtifact',{'task':mid,'path':'x.txt'})
    WorkspaceLibrary(root).save('template','Template','PRIVATE','',[],'forge',False)
    o=Orchestra(root);rid,_=o.begin(mid,b.snapshot()['revision'],'Developer',True)
    initial=project_view(root,{'ok':True,**o.view()})['timeline']
    assert any(r['kind']=='run_record' for r in initial['rows']) and not any(r['kind']=='run_end' for r in initial['rows'])
    o.finish(rid,'ended',ExecutionTrace().snapshot());o.review(rid,'accepted')
    result=project_view(root,{'ok':True,**o.view()})['timeline']
    assert {r['kind'] for r in result['rows']}=={'mission','decision','artifact','session','run_record','run_end','review'}
    assert result['total']==7 and not result['partial'] and 'PRIVATE' not in str(result)
    assert next(r for r in result['rows'] if r['kind']=='decision')['id']==mid


def test_timeline_invalid_dates_order_and_limit():
    sessions=[{'id':str(i),'title':'Draft','kind':'draft','created':f'2025-01-01T00:{i//60:02}:{i%60:02}+00:00'} for i in range(120)]
    sessions += [{'id':'bad','title':'Broken','kind':'draft','created':'unknown'}]
    result=s.timeline(None,sessions,{'ok':False})
    assert result['partial'] and result['invalid']==1 and result['total']==120 and len(result['rows'])==100
    assert result['rows'][0]['id']=='119' and result['rows'][-1]['id']=='20'


def test_qml_wiring():
    p=Path(__file__).parents[1]/'gigaforge/desktop'
    bridge=(p/'qml_bridge.py').read_text();main=(p/'qml/Main.qml').read_text();page=(p/'qml/IntellectusPage.qml').read_text();feature=(p/'qml/SapientiaPage.qml').read_text()
    assert 'SapientiaPage {' in page and 'sapientiaPage.reset()' in page
    assert 'self._sapientia_root == self.projectPath' in bridge and 'self._sapientia_cancel.is_set()' in bridge
    assert 'selected = self.ctx.switch_workspace(root)\n                self.cancelSapientia()' in bridge
    assert 'openProjectFile(path)' in main[main.index('function openSapientiaLine'):main.index('function openProjectFile')]
    assert 'host.stageOpusDraft(draft)' in feature and 'bridge.attachProjectContext(root.selected.path)' in feature
    assert 'textFormat:TextEdit.PlainText' in feature and 'textFormat:Text.PlainText' in feature


def test_line_numbers_match_editor_newline_policy(tmp_path):
    f=[put(tmp_path,'x.txt','a\r\nb\rc\u2028needle\nneedle')]
    r=s.discover(tmp_path,f,'needle')
    assert [h['line'] for h in r['rows']]==[3,4]
