"""Exercise the production context compiler without optional runtime imports."""
import asyncio
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('gf_offline_context', Path(__file__).resolve().parents[2] / 'gigaforge/agents/context_compiler.py')
cc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cc
spec.loader.exec_module(cc)


def put(root, path, text):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return p


def test_exact_middle_range_and_digest(tmp_path):
    p = put(tmp_path, 'long.py', ''.join(f'line_{i} = {i}\n' for i in range(1,901)))
    text = cc.read_range(tmp_path, 'long.py', 450,452)
    assert '450\tline_450 = 450\n451\tline_451 = 451\n452\tline_452 = 452' in text
    assert '449\t' not in text and '453\t' not in text
    assert hashlib.sha256(p.read_bytes()).hexdigest() in text


@pytest.mark.parametrize('start,end', [(0,1),(3,2),(1,201),(True,2),(1,2.0)])
def test_invalid_ranges(tmp_path,start,end):
    put(tmp_path,'x.py','x\n')
    with pytest.raises(ValueError):
        cc.read_range(tmp_path,'x.py',start,end)


def test_range_reports_eof_and_truncation(tmp_path):
    put(tmp_path,'x.py','abc\n'+'X'*3000+'\nlast\n')
    text = cc.read_range(tmp_path,'x.py',1,5,max_chars=512)
    assert 'returned=1-1' in text and '[truncated]' in text and len(text)<=512
    assert 'total_lines=3' in text
    with pytest.raises(ValueError):
        cc.read_range(tmp_path,'x.py',4,4)


def test_range_no_false_complete_on_long_line(tmp_path):
    put(tmp_path,'x.py','x'*8000+'\n')
    assert 'no complete line fits' in cc.read_range(tmp_path,'x.py',1,1)


def test_identifier_ranking_and_exact_provenance(tmp_path):
    p = put(tmp_path,'core/worker.py','\n'.join(['# noise']*300+['def validateEmailAddress(value):','    return value.endswith(".org")']+['# tail']*300))
    put(tmp_path,'readme.md','Email is an important feature.')
    result=cc.compile_context(tmp_path,'fix validate_email_address')
    hit=result.hits[0]
    assert hit.path=='core/worker.py' and hit.start<=301<=hit.end
    assert 'validateEmailAddress' in hit.text
    assert hit.text=='\n'.join(p.read_text().splitlines()[hit.start-1:hit.end])
    assert hit.digest==hashlib.sha256(p.read_bytes()).hexdigest()
    assert len(result.text)<=4800


def test_graph_expands_cross_file_nonlexical_dependencies(tmp_path):
    put(tmp_path,'pkg/main.py','from . import helper\n\ndef frobnicator():\n    return helper.answer()\n')
    put(tmp_path,'pkg/helper.py','def answer():\n    return 17\n')
    put(tmp_path,'unrelated.py','def answer():\n    return 99\n')
    lexical=cc.compile_context(tmp_path,'frobnicator',graph=False)
    hybrid=cc.compile_context(tmp_path,'frobnicator')
    assert [h.path for h in lexical.hits]==['pkg/main.py']
    assert [(h.path,h.reason) for h in hybrid.hits]==[('pkg/main.py','lexical'),('pkg/helper.py','import-neighbor')]


def test_src_layout_and_reverse_imports(tmp_path):
    put(tmp_path,'src/pkg/api.py','def frobnicator():\n    return 2\n')
    put(tmp_path,'tests/test_api.py','from pkg.api import frobnicator as f\nassert f()==2\n')
    sources=[cc._load(tmp_path,p,10000)[0] for p in ['src/pkg/api.py','tests/test_api.py']]
    assert cc._graph(sources)['src/pkg/api.py']=={'tests/test_api.py'}


def test_ambiguous_module_not_guessed(tmp_path):
    for path in ('pkg/api.py','src/pkg/api.py'):
        put(tmp_path,path,'x=1\n')
    put(tmp_path,'test.py','import pkg.api\n')
    src=[cc._load(tmp_path,p,10000)[0] for p in ['pkg/api.py','src/pkg/api.py','test.py']]
    assert not cc._graph(src).get('test.py')


def test_seen_digest_suppression_and_mutation(tmp_path):
    p=put(tmp_path,'a.py','def frobnicator():\n    return 1\n')
    h=cc.compile_context(tmp_path,'frobnicator').hits[0]
    seen=(cc.EvidenceRef(h.path,h.start,h.end,h.digest),)
    assert not cc.compile_context(tmp_path,'frobnicator',seen=seen).hits
    p.write_text('def frobnicator():\n    return 2\n')
    newer=cc.compile_context(tmp_path,'frobnicator',seen=seen).hits[0]
    assert 'return 2' in newer.text and newer.digest!=h.digest


def test_bounded_scan_prioritizes_explicit_path(tmp_path):
    for i in range(10):
        put(tmp_path,f'a{i}.py','x=1\n')
    put(tmp_path,'z_target.py','def solve():\n    return 9\n')
    result=cc.compile_context(tmp_path,'z_target.py solve',limits=cc.Limits(max_files=1))
    assert result.incomplete and 'coverage=partial' in result.text
    assert result.scanned_files==1 and result.hits[0].path=='z_target.py'


def test_limits_include_metadata_and_actual_bytes(tmp_path):
    put(tmp_path,'a.py','x=1\n'*200)
    put(tmp_path,'b.py','def important():\n    return 3\n')
    r=cc.compile_context(tmp_path,'important',limits=cc.Limits(max_bytes=100,max_file_bytes=100,max_chars=512))
    assert r.scanned_bytes<=100 and len(r.text)<=512 and r.incomplete
    r=cc.compile_context(tmp_path,'important',limits=cc.Limits(max_chars=7))
    assert len(r.text)<=7


def test_hidden_binary_and_secret_paths_not_auto_indexed(tmp_path):
    put(tmp_path,'.env','frobnicator=secret')
    put(tmp_path,'credentials.json','{"frobnicator":"secret"}')
    put(tmp_path,'node_modules/a.py','frobnicator=1')
    (tmp_path/'binary.py').write_bytes(b'frobnicator\x00')
    put(tmp_path,'normal.py','frobnicator=2\n')
    assert [h.path for h in cc.compile_context(tmp_path,'frobnicator').hits]==['normal.py']


def test_no_traversal_or_symlink(tmp_path):
    root=tmp_path/'repo'; root.mkdir()
    outside=put(tmp_path,'outside.py','frobnicator=secret\n')
    try:
        (root/'link.py').symlink_to(outside)
    except (OSError,NotImplementedError):
        pytest.skip('symlink not available')
    for path in ('../outside.py',str(outside),'link.py'):
        with pytest.raises(ValueError):
            cc.read_range(root,path,1,1)
    assert not cc.compile_context(root,'frobnicator').hits


def test_determinism_diversity_and_no_duplicate_ranges(tmp_path):
    for i in range(3):
        put(tmp_path,f'part{i}.py',('frobnicator = 1\n'*100))
    a=cc.compile_context(tmp_path,'frobnicator')
    assert a==cc.compile_context(tmp_path,'frobnicator')
    assert len({h.path for h in a.hits})>=2
    assert len({(h.path,h.start,h.end) for h in a.hits})==len(a.hits)
    assert max(sum(j.path==h.path for j in a.hits) for h in a.hits)<=2


def test_async_adapters_and_json_validation(tmp_path):
    put(tmp_path,'a.py','def frobnicator():\n    return 1\n')
    ctx=SimpleNamespace(worktree=tmp_path,read_files=set())
    async def run():
        search=cc.SearchContextTool(); read=cc.ReadRangeTool()
        assert 'frobnicator' in await search.run('frobnicator',ctx=ctx)
        assert '2\t    return 1' in await read.run(json.dumps({'path':'a.py','start':2,'end':2}),ctx=ctx)
        assert (await read.run('{"path":"a.py","start":true,"end":2}',ctx=ctx)).startswith('ERROR:')
        assert (await search.run('{"query":"a","seen":[42]}',ctx=ctx)).startswith('ERROR:')
        assert ctx.read_files==set()
    asyncio.run(run())


def test_passage_and_directory_caps(tmp_path):
    put(tmp_path,'a.py','frobnicator=1\n'*100)
    r=cc.compile_context(tmp_path,'frobnicator',limits=cc.Limits(max_passages=1))
    assert r.passages==1 and r.incomplete
    put(tmp_path,'b.py','frobnicator=2\n')
    r=cc.compile_context(tmp_path,'frobnicator',limits=cc.Limits(max_entries=1))
    assert r.incomplete and not r.hits


def test_gitignore_respects_tracked_and_untracked_files(tmp_path):
    import subprocess
    import shutil
    if not shutil.which('git'):
        pytest.skip('Git unavailable')
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    put(tmp_path,'.gitignore','ignored.py\ntracked.py\n')
    put(tmp_path,'ignored.py','frobnicator=1\n')
    put(tmp_path,'tracked.py','frobnicator=2\n')
    put(tmp_path,'normal.py','frobnicator=3\n')
    subprocess.run(['git','-C',str(tmp_path),'add','-f','tracked.py'],check=True)
    assert {h.path for h in cc.compile_context(tmp_path,'frobnicator').hits}=={'tracked.py','normal.py'}


def test_auto_avoids_graph_for_broad_lexical_support(tmp_path):
    for i in range(3):
        put(tmp_path,f'pkg/mod{i}.py','def frobnicator():\n    return 17\n')
    auto=cc.compile_context(tmp_path,'frobnicator')
    assert 'graph=off' in auto.text
    assert auto==cc.compile_context(tmp_path,'frobnicator',graph=False)
    assert 'graph=on' in cc.compile_context(tmp_path,'frobnicator',graph=True).text


def test_auto_uses_graph_for_sparse_support(tmp_path):
    put(tmp_path,'a.py','import b\ndef frobnicator():\n    return b.value\n')
    put(tmp_path,'b.py','value=17\n')
    result=cc.compile_context(tmp_path,'frobnicator')
    assert 'graph=on' in result.text
    assert any(h.path=='b.py' and h.reason=='import-neighbor' for h in result.hits)


def test_evm_context_exact_parity_across_changes(tmp_path):
    main=put(tmp_path,'pkg/main.py','from . import helper\n\ndef frobnicator():\n    return helper.answer()\n')
    helper=put(tmp_path,'pkg/helper.py','def answer():\n    return 17\n')
    vm=cc.context_vm()
    for graph in (True,False,None):
        for query in ('frobnicator','answer'):
            assert cc.compile_context(tmp_path,query,graph=graph,vm=vm)==cc.compile_context(tmp_path,query,graph=graph)
    assert vm.stats()['hits']>0
    before=vm.stats()['misses']
    helper.write_text('def answer():\n    return 99\n')
    assert cc.compile_context(tmp_path,'frobnicator',graph=True,vm=vm)==cc.compile_context(tmp_path,'frobnicator',graph=True)
    assert vm.stats()['misses']==before+2
    # Rename target without touching importing file: alias resolution is fresh.
    helper.rename(tmp_path/'pkg/other.py')
    assert cc.compile_context(tmp_path,'frobnicator',graph=True,vm=vm)==cc.compile_context(tmp_path,'frobnicator',graph=True)
    assert not any(h.reason=='import-neighbor' for h in cc.compile_context(tmp_path,'frobnicator',graph=True,vm=vm).hits)


def test_evm_passage_limit_and_seen_parity(tmp_path):
    put(tmp_path,'big.py','\n'.join(f'needle_{i} = {i}' for i in range(100)))
    vm=cc.context_vm(); limits=cc.Limits(max_passages=2,passage_lines=5)
    a=cc.compile_context(tmp_path,'needle',limits=limits,vm=vm)
    assert a==cc.compile_context(tmp_path,'needle',limits=limits)
    h=a.hits[0]; seen=(cc.EvidenceRef(h.path,h.start,h.end,h.digest),)
    assert cc.compile_context(tmp_path,'needle',limits=limits,seen=seen,vm=vm)==cc.compile_context(tmp_path,'needle',limits=limits,seen=seen)


def test_evm_search_tool_opt_in(tmp_path,monkeypatch):
    put(tmp_path,'pkg/main.py','def frobnicator():\n    return 17\n')
    monkeypatch.setenv('GIGAFORGE_EVM_CONTEXT','on')
    tool=cc.SearchContextTool()
    ctx=SimpleNamespace(worktree=tmp_path)
    a=asyncio.run(tool.run('frobnicator',ctx=ctx))
    b=asyncio.run(tool.run('frobnicator',ctx=ctx))
    assert a==b and 'frobnicator' in a and tool._vm.stats()['hits']>0
    monkeypatch.setenv('GIGAFORGE_EVM_CONTEXT','off')
    assert cc.SearchContextTool()._vm is None
