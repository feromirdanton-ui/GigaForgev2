from pathlib import Path
import pytest
from gigaforge.desktop.synapse_context import project_attachment, relative_attachment

@pytest.mark.parametrize('bad', ['', '../outside.txt', '/tmp/outside.txt', 'C:/outside.txt', 'a\\b.txt', 'a//b.txt', 'a/./b.txt', 'a/../b.txt', '.git/config', '.GIT/config', '.gigaforge/chat/history.jsonl', '.env', 'a/.env.local', 'secret.key', 'a\n.txt'])
def test_bad_path(tmp_path,bad):
    with pytest.raises((OSError,ValueError)):
        project_attachment(tmp_path,bad)

def test_existing_file(tmp_path):
    p=tmp_path/'dir'/'Файл.txt';p.parent.mkdir();p.write_text('test')
    assert project_attachment(tmp_path,'dir/Файл.txt')==p
    assert relative_attachment(tmp_path,str(p))=='dir/Файл.txt'
    assert relative_attachment(tmp_path,str(tmp_path.parent/'other.txt'))==''

def test_missing_or_directory(tmp_path):
    (tmp_path/'directory').mkdir()
    for path in ('directory','missing.txt'):
        with pytest.raises((OSError,ValueError)): project_attachment(tmp_path,path)

def test_symbolic_aliases_and_replacement(tmp_path):
    p=tmp_path/'original.txt';p.write_text('safe')
    try:
        (tmp_path/'alias.txt').symlink_to(p)
        (tmp_path/'linkdir').symlink_to(tmp_path.parent,target_is_directory=True)
    except (OSError,NotImplementedError):
        pytest.skip('symlink not available')
    for path in ('alias.txt','linkdir/anything'):
        with pytest.raises((OSError,ValueError)): project_attachment(tmp_path,path)
    assert project_attachment(tmp_path,'original.txt')==p
    p.unlink();p.symlink_to(tmp_path.parent/'outside.txt')
    with pytest.raises((OSError,ValueError)): project_attachment(tmp_path,'original.txt')

def test_env_example_not_secret(tmp_path):
    p=tmp_path/'.env.example';p.write_text('placeholder')
    assert project_attachment(tmp_path,'.env.example')==p


def test_live_observation_survives_rolling_log():
    from gigaforge.desktop.synapse_context import RunObservation
    o=RunObservation()
    assert o.snapshot()['known'] is False
    o.begin('Task')
    o.accept({'kind':'step','data':{'event':'pipeline.plan','plan':['Read','Verify']}})
    for i in range(1200): o.accept({'kind':'tool','text':str(i)})
    o.accept({'kind':'error','text':'failure'})
    result=o.snapshot(True)
    assert result['counts']=={'step':1,'tool':1200,'error':1}
    assert result['known'] and result['running'] and len(result['rows'])==40
    assert result['rows'][0]['kind']=='error' and result['plan']==['Read','Verify']
    o.accept({'kind':'say','data':{'completion_report':True,'task_mode':'agent','accepted':True,'checks':[{'status':'failed','required':True}],'files':[{'path':'x','diff':'do not retain'}]}})
    assert o.snapshot()['report']['files']==[{}]
    assert o.snapshot()['report']['checks']==[{'status':'failed','required':True}]
    o.begin('next'); assert o.snapshot()['report'] is None
    assert o.snapshot()['counts']=={'step':0,'tool':0,'error':0}
    o.reset(); assert not o.snapshot()['known']


@pytest.mark.parametrize('suffix',['.qml','.frag','.vert','.glsl','.bat','.ps1'])
def test_new_supported_text_context(tmp_path,suffix):
    from gigaforge.desktop.qml_support import _compose_attachment_prompt
    p=tmp_path/('sample'+suffix); p.write_text('test content')
    prompt, paths=_compose_attachment_prompt('Review',[str(p)],tmp_path)
    assert 'test content' in prompt and paths==(p.name,)
