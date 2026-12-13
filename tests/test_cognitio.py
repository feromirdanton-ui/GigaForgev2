import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from gigaforge.desktop.cognitio import WorkspaceLibrary, MAX_ITEMS, MAX_TEXT

@pytest.fixture
def library(tmp_path):
    root=tmp_path/'project';root.mkdir();(root/'main.qml').write_text('sample');(root/'second.js').write_text('sample 2')
    return WorkspaceLibrary(root,tmp_path/'storage')


def save(lib,kind='draft',title='Черновик',text='Задача',chat='chat-1',attachments=None,page='forge',focus=False,file=''):
    return lib.save(kind,title,text,chat,attachments or [],page,focus,file)


def test_reload_and_isolation(library,tmp_path):
    r=save(library,attachments=[str(library.root/'main.qml')]);new=WorkspaceLibrary(library.root,library.path.parent)
    assert new.items()==[r];assert new.prepare(r['id'],'chat-1')['resolved']==[str(library.root/'main.qml')]
    other=tmp_path/'other';other.mkdir();assert WorkspaceLibrary(other,library.path.parent).items()==[]
    assert 'sample' not in library.path.read_text()


def test_draft_scope_and_busy(library):
    r=save(library)
    for kw,chat in [({},'chat-2'),({'busy':True},'chat-1'),({'occupied':True},'chat-1')]:
        with pytest.raises(ValueError):library.prepare(r['id'],chat,**kw)
    assert library.prepare(r['id'],'chat-1')['text']=='Задача'


def test_fresh_chat(library):
    r=save(library,chat='');assert library.prepare(r['id'],'')['chat']==''
    with pytest.raises(ValueError):library.prepare(r['id'],'chat-1')


def test_template_cross_chat_no_attachments(library):
    r=save(library,kind='template',attachments=[str(library.root/'main.qml')]);p=library.prepare(r['id'],'other')
    assert p['text']=='Задача' and p['chat']=='' and p['resolved']==[]


def test_bookmark_is_navigation_only(library):
    r=save(library,kind='bookmark',page='files',file='main.qml',focus=True,attachments=[str(library.root/'main.qml')]);p=library.prepare(r['id'],'other',occupied=True)
    assert p['focus'] and p['file']=='main.qml' and p['text']=='' and not p['attachments']


def test_missing_attachment_all_or_nothing(library):
    r=save(library,attachments=[str(library.root/'main.qml'),str(library.root/'second.js')]);(library.root/'second.js').unlink()
    with pytest.raises(OSError):library.prepare(r['id'],'chat-1')
    assert library.items()==[r]


def test_symlink_swap(library,tmp_path):
    r=save(library,attachments=[str(library.root/'main.qml')]);p=library.root/'main.qml';p.unlink();target=tmp_path/'outside';target.write_text('secret');p.symlink_to(target)
    with pytest.raises(ValueError):library.prepare(r['id'],'chat-1')


@pytest.mark.parametrize('bad',['.env','secret.key','../outside','missing','a/../main.qml'])
def test_bookmark_path_rejection(library,bad):
    (library.root/'.env').write_text('secret');(library.root/'secret.key').write_text('secret')
    with pytest.raises((ValueError,OSError)):save(library,kind='bookmark',file=bad)


def test_external_attachment_rejected(library,tmp_path):
    p=tmp_path/'external';p.write_text('external')
    with pytest.raises(ValueError):save(library,attachments=[str(p)])
    assert library.items()==[]


def test_dedup_and_limit(library):
    path=str(library.root/'main.qml');r=save(library,attachments=[path,path]);assert r['attachments']==['main.qml']
    with pytest.raises(ValueError):library.prepare(r['id'],'chat-1',limit=0)
    with pytest.raises(ValueError):save(library,attachments=[path]*9)


@pytest.mark.parametrize('kw',[{'title':' '},{'title':'x'*101},{'text':'x'*(MAX_TEXT+1)},{'chat':'../x'},{'page':'evil'},{'kind':'run'},{'text':' '},{'text':'\ud800'}])
def test_validation(library,kw):
    with pytest.raises((ValueError,UnicodeError)):save(library,**kw)
    assert library.items()==[]


def test_delete_and_reusable(library):
    a=save(library);b=save(library,kind='template');library.prepare(b['id'],'chat-1');library.prepare(b['id'],'chat-2');library.delete(a['id']);assert library.items()==[b]
    with pytest.raises(ValueError):library.delete(a['id'])


def test_concurrent_saves_same_process(library):
    with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(lambda i:save(library,title=str(i)),range(MAX_ITEMS)))
    assert len({r['id'] for r in library.items()})==MAX_ITEMS
    with pytest.raises(ValueError):save(library)


def test_atomic_replace_failure_preserves_previous(library,monkeypatch):
    r=save(library);prior=library.path.read_bytes()
    def fail(*a):raise OSError('simulated disk failure')
    monkeypatch.setattr('gigaforge.desktop.cognitio.os.replace',fail)
    with pytest.raises(OSError):save(library,title='new')
    assert library.path.read_bytes()==prior and library.items()==[r]
    assert list(library.path.parent.glob('*.tmp'))==[]


@pytest.mark.parametrize('bad',['not json','{"version":2}', '{"version":1,"project":"other","items":[]}'])
def test_corruption_fail_closed(library,bad):
    library.path.parent.mkdir();library.path.write_text(bad)
    with pytest.raises(ValueError):save(library)
    assert library.path.read_text()==bad


def test_malformed_rows_fail_closed(library):
    save(library);data=json.loads(library.path.read_text());data['items'][0]['kind']=[];library.path.write_text(json.dumps(data))
    with pytest.raises(ValueError):library.items()


def test_no_partial_release_on_save_failure(library,monkeypatch):
    # Persistence is deliberately separate from composer release; UI releases
    # only after the bridge's successful return. Verify the source snapshot stays intact.
    raw=[str(library.root/'main.qml')]
    def fail(*a):raise OSError('disk error')
    monkeypatch.setattr(library,'_write',fail)
    with pytest.raises(OSError):save(library,attachments=raw)
    assert raw==[str(library.root/'main.qml')] and library.items()==[]
