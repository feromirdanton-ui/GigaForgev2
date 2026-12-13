"""Offline integration tests for shared local architecture."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
import pytest
from gigaforge.desktop.cognitio import WorkspaceLibrary
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.orchestra import Orchestra
from gigaforge.desktop.intellectus import artifact_preview
from gigaforge.desktop.workflow_templates import catalog, validate_template
from gigaforge.desktop.document_preview import extract_document, DOCUMENT_LIMIT
from gigaforge.workspace_paths import read_workspace_bytes, open_workspace_file

@pytest.fixture
def project(tmp_path):
    root=tmp_path/'project';root.mkdir();return root

@pytest.mark.parametrize('en',[False,True])
def test_catalog_roundtrip(project,tmp_path,en):
    board=MissionBoard(project,tmp_path/'board')
    source=catalog(en)[0]['source'];preview=validate_template(source,'Sprint')
    assert preview['count']==6 and preview['edges']==6 and preview['levels']==5
    first=board.apply(0,'instantiateWorkflow',{'source':source,'prefix':'Sprint'})['board']
    assert first['revision']==1 and len(first['tasks'])==6
    assert all(t['state']=='todo' and t['title'].startswith('Sprint · ') for t in first['tasks'])
    exported=board.export_workflow(); assert all(t['id'] not in exported for t in first['tasks'])
    second=board.apply(1,'instantiateWorkflow',{'source':exported})['board']
    assert len(second['tasks'])==12 and len({t['id'] for t in second['tasks']})==12
    fresh={t['id'] for t in second['tasks'][6:]}
    assert all(set(t['deps'])<=fresh for t in second['tasks'][6:])

@pytest.mark.parametrize('bad',['cycle','missing','duplicate','extra','version','prefix','size','duplicate_json'])
def test_invalid_workflow_atomic(project,tmp_path,bad):
    board=MissionBoard(project,tmp_path/'board');source=catalog()[0]['source']
    board.apply(0,'instantiateWorkflow',{'source':source});old=board.path.read_bytes()
    doc=json.loads(source);prefix=''
    if bad=='cycle':doc['steps'][0]['deps']=['accept']
    elif bad=='missing':doc['steps'][0]['deps']=['unknown']
    elif bad=='duplicate':doc['steps'][1]['key']=doc['steps'][0]['key']
    elif bad=='extra':doc['steps'][0]['state']='done'
    elif bad=='version':doc['version']=True
    elif bad=='prefix':prefix='x'*61
    elif bad=='size':doc['steps'][0]['brief']='x'*600000
    raw=json.dumps(doc) if bad!='duplicate_json' else '{"version":1,"version":1,"title":"x","steps":[]}'
    with pytest.raises(ValueError):board.apply(1,'instantiateWorkflow',{'source':raw,'prefix':prefix})
    assert board.path.read_bytes()==old

def test_stale_workflow_revision(project,tmp_path):
    board=MissionBoard(project,tmp_path/'board');source=catalog()[0]['source']
    board.apply(0,'instantiateWorkflow',{'source':source})
    with pytest.raises(ValueError):board.apply(0,'instantiateWorkflow',{'source':source})
    assert len(board.snapshot()['tasks'])==6

def test_independent_execution_records(project,tmp_path):
    board=MissionBoard(project,tmp_path/'board');board.apply(0,'instantiateWorkflow',{'source':catalog()[0]['source']})
    orch=Orchestra(project,tmp_path/'exec',board=board)
    ident,_=orch.begin(board.snapshot()['tasks'][0]['id'],1,'',False)
    board.path.write_text('{broken')
    with pytest.raises(ValueError):orch.view()
    assert orch.execution_view()['runs'][0]['id']==ident

@pytest.mark.parametrize('path',['../x','a/../x','C:/x','.GIT/x','.gigaforge/x','x\\y','.env','/x'])
def test_path_policy(project,path):
    with pytest.raises((ValueError,OSError)):read_workspace_bytes(project,path,10)

def test_file_identity_and_prefix(project):
    p=project/'sample.txt';p.write_bytes(b'abcdef')
    raw,identity=read_workspace_bytes(project,'sample.txt',3,prefix=True)
    assert raw==b'abc' and identity[3]==6
    with pytest.raises(ValueError):read_workspace_bytes(project,'sample.txt',3)
    with pytest.raises(ValueError):
        with open_workspace_file(project,'sample.txt') as (f,_):
            assert f.read()==b'abcdef';p.write_bytes(b'changed content')

@pytest.mark.skipif(os.name=='nt',reason='POSIX alias/FIFO fixture')
def test_directory_alias_and_fifo(project):
    d=project/'real';d.mkdir();(d/'file.txt').write_text('ok')
    (project/'alias').symlink_to(d,target_is_directory=True)
    with pytest.raises(ValueError):read_workspace_bytes(project,'alias/file.txt',10)
    os.mkfifo(project/'fifo')
    with pytest.raises(ValueError):read_workspace_bytes(project,'fifo',10)


def docx_bytes(text='Architecture and evidence',malicious=False):
    xml=('<?xml version="1.0" encoding="UTF-8"?>'+('<!DOCTYPE x [<!ENTITY x "unsafe">]>' if malicious else '')+'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'+text+'</w:t></w:r></w:p></w:body></w:document>').encode()
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('word/document.xml',xml)
    return buf.getvalue()

def test_docx_worker(project):
    p=project/'report.docx';p.write_bytes(docx_bytes('Архитектура и проверка'))
    r=artifact_preview(project,'report.docx');assert r['kind']=='text' and r['documentFormat']=='DOCX' and r['text']=='Архитектура и проверка'
    p.write_bytes(docx_bytes(malicious=True));assert artifact_preview(project,'report.docx')['kind']=='metadata'
    p.write_bytes(b'bad zip');assert artifact_preview(project,'report.docx')['kind']=='metadata'


def test_pdf_worker(project):
    pypdf=pytest.importorskip('pypdf');writer=pypdf.PdfWriter()
    for i in range(4):writer.add_blank_page(width=200,height=200)
    p=project/'report.pdf';writer.write(p)
    r=artifact_preview(project,'report.pdf')
    assert r['kind']=='text' and r['pagesTotal']==4 and r['pagesShown']==3 and r['truncated']
    assert '[No extractable text' in r['text']


def test_document_size_and_timeout(project,monkeypatch):
    p=project/'big.docx';p.touch()
    with p.open('r+b') as f:f.truncate(DOCUMENT_LIMIT+1)
    assert artifact_preview(project,'big.docx')['kind']=='metadata'
    def timeout(*a,**kw):raise subprocess.TimeoutExpired('worker',6)
    monkeypatch.setattr('gigaforge.desktop.document_preview.subprocess.run',timeout)
    assert 'timed out' in extract_document(b'x','docx')['reason']


def run_children(code,args,count):
    children=[subprocess.Popen([sys.executable,'-c',code,*map(str,args),str(i)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for i in range(count)]
    output=[]
    try:
        for p in children:
            out,err=p.communicate(timeout=20);assert p.returncode==0,err;output.append(out.strip())
    finally:
        for p in children:
            if p.poll() is None:p.kill();p.wait()
    return output


def test_library_multiprocess(project,tmp_path):
    storage=tmp_path/'memory';lib=WorkspaceLibrary(project,storage)
    code='''from pathlib import Path
import sys
from gigaforge.desktop.cognitio import WorkspaceLibrary
lib=WorkspaceLibrary(Path(sys.argv[1]),Path(sys.argv[2]))
for j in range(4): lib.save('template',sys.argv[3]+'-'+str(j),'Work','','','forge',False)
'''.replace("'','','forge'","'',[],'forge'")
    run_children(code,[project,storage],4)
    assert len(lib.items())==16 and len({r['title'] for r in lib.items()})==16


def test_board_multiprocess_revision(project,tmp_path):
    storage=tmp_path/'board';board=MissionBoard(project,storage)
    code='''from pathlib import Path
import sys
from gigaforge.desktop.opus import MissionBoard
from gigaforge.desktop.workflow_templates import catalog
board=MissionBoard(Path(sys.argv[1]),Path(sys.argv[2]))
try:
    board.apply(0,'instantiateWorkflow',{'source':catalog()[0]['source']});print('committed')
except ValueError: print('rejected')
'''
    assert sorted(run_children(code,[project,storage],4))==['committed','rejected','rejected','rejected']
    assert board.snapshot()['revision']==1 and len(board.snapshot()['tasks'])==6
