"""Directed, freshness-bound search over the production compiler."""
import asyncio
import hashlib
import json
import re
import subprocess
from types import SimpleNamespace

import pytest
from test_context_compiler import cc


def put(root, path, body):
    p = root / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding='utf-8')
    return p


def focus(root, path='pkg/main.py', direction='imports'):
    return cc.ImportFocus(path, hashlib.sha256((root/path).read_bytes()).hexdigest(), direction)


def seed(root):
    put(root, 'pkg/main.py', 'from . import helper\nimport outside\n')
    put(root, 'pkg/helper.py', 'def calculate():\n    return 17\n')
    put(root, 'pkg/reverse.py', 'from .main import thing\n')
    put(root, 'noise.py', 'calculate = 9\n')


def test_forward_is_directed_and_scans_only_targets(tmp_path):
    seed(tmp_path)
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path))
    assert [h.path for h in r.hits]==['pkg/helper.py']
    assert r.hits[0].reason=='static-import-target; anchor-import-line=1'
    assert r.scanned_files==2
    assert r.scanned_bytes==sum((tmp_path/p).stat().st_size for p in ('pkg/main.py','pkg/helper.py'))
    assert r.hits[0].digest==focus(tmp_path,'pkg/helper.py').sha256


def test_reverse_returns_actual_import_even_with_query_distractors(tmp_path):
    seed(tmp_path)
    p=put(tmp_path,'pkg/reverse.py','from .main import thing\n'+('calculate = 9 # '+ 'x'*110+'\n')*60)
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path,direction='importers'))
    assert len(r.hits)==1
    h=r.hits[0]
    assert h.path=='pkg/reverse.py' and h.start==1
    assert h.text.startswith('from .main import thing\n')
    assert h.reason=='static-importer; import-line=1'
    assert h.text=='\n'.join(p.read_text().splitlines()[h.start-1:h.end])
    assert r.passages==1


def test_forward_nonlexical_target_found_with_tight_file_budget(tmp_path):
    seed(tmp_path)
    for i in range(50): put(tmp_path,f'calculate{i:02}.py','calculate = 1\n')
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path),limits=cc.Limits(max_files=2))
    assert [h.path for h in r.hits]==['pkg/helper.py'] and not r.incomplete
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path),limits=cc.Limits(max_files=1))
    assert not r.hits and r.incomplete


def test_ambiguity_even_when_alias_cannot_be_read(tmp_path):
    put(tmp_path,'main.py','import pkg.api\n')
    put(tmp_path,'pkg/api.py','answer = 1\n')
    put(tmp_path,'src/pkg/api.py','x'*5000)
    r=cc.compile_context(tmp_path,'answer',focus=focus(tmp_path,'main.py'),limits=cc.Limits(max_file_bytes=128,max_files=2))
    assert not r.hits and r.scanned_files==1


def test_src_layout_and_multiline_import(tmp_path):
    put(tmp_path,'src/pkg/api.py','def answer():\n    return 1\n')
    put(tmp_path,'tests/test_api.py','from pkg.api import (\n    answer,\n)\n')
    r=cc.compile_context(tmp_path,'missing',focus=focus(tmp_path,'src/pkg/api.py','importers'))
    assert [h.path for h in r.hits]==['tests/test_api.py']
    assert 'from pkg.api import (' in r.hits[0].text


def test_reverse_passage_budget_reaches_late_import(tmp_path):
    seed(tmp_path)
    put(tmp_path,'pkg/reverse.py','# filler\n'*500+'from .main import thing\n')
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path,direction='importers'),limits=cc.Limits(max_passages=1))
    assert len(r.hits)==1 and r.hits[0].start<=501<=r.hits[0].end
    assert 'import-line=501' in r.hits[0].reason


@pytest.mark.parametrize('direction',['imports','importers'])
def test_evm_parity_and_recompute_after_mutation(tmp_path,direction):
    seed(tmp_path)
    f=focus(tmp_path,direction=direction);vm=cc.context_vm()
    plain=cc.compile_context(tmp_path,'calculate',focus=f)
    assert cc.compile_context(tmp_path,'calculate',focus=f,vm=vm)==plain
    assert cc.compile_context(tmp_path,'calculate',focus=f,vm=vm)==plain
    assert vm.stats()['hits']>0
    path=plain.hits[0].path
    put(tmp_path,path,'# new\n'+(tmp_path/path).read_text())
    fresh=cc.compile_context(tmp_path,'calculate',focus=f,vm=vm)
    assert fresh==cc.compile_context(tmp_path,'calculate',focus=f)
    assert fresh.hits[0].digest!=plain.hits[0].digest


def test_evm_resolution_recomputed_when_new_alias_appears(tmp_path):
    put(tmp_path,'main.py','import pkg.api\n')
    put(tmp_path,'pkg/api.py','answer = 1\n')
    vm=cc.context_vm();f=focus(tmp_path,'main.py')
    assert cc.compile_context(tmp_path,'answer',focus=f,vm=vm).hits
    put(tmp_path,'src/pkg/api.py','answer = 2\n')
    assert not cc.compile_context(tmp_path,'answer',focus=f,vm=vm).hits


def test_bad_syntax_marked_partial_not_negative_fact(tmp_path):
    put(tmp_path,'main.py','import broken (\n')
    r=cc.compile_context(tmp_path,'answer',focus=focus(tmp_path,'main.py'))
    assert r.incomplete and 'coverage=partial' in r.text and not r.hits


def test_reverse_parse_failure_marked_partial(tmp_path):
    seed(tmp_path);put(tmp_path,'broken.py','import broken (\n')
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path,direction='importers'))
    assert r.incomplete and r.hits


@pytest.mark.parametrize('path',['../x.py','/tmp/x.py','a//b.py','a\\b.py','a.txt','a\nb.py','x:foo.py'])
def test_invalid_anchor_path(path):
    with pytest.raises(ValueError): cc.ImportFocus(path,'a'*64,'imports')


@pytest.mark.parametrize('digest,direction',[('a'*63,'imports'),('A'*64,'imports'),('a'*64,'both')])
def test_invalid_focus_fields(digest,direction):
    with pytest.raises(ValueError): cc.ImportFocus('x.py',digest,direction)


def test_stale_anchor_refused(tmp_path):
    seed(tmp_path);f=focus(tmp_path)
    put(tmp_path,f.path,'import noise\n')
    with pytest.raises(ValueError,match='fresh observation'): cc.compile_context(tmp_path,'calculate',focus=f)


def test_ignore_and_symlink_not_reintroduced(tmp_path):
    seed(tmp_path)
    subprocess.run(['git','init','-q',str(tmp_path)],check=True)
    put(tmp_path,'.gitignore','pkg/helper.py\n')
    assert not cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path)).hits
    (tmp_path/'pkg/helper.py').unlink()
    try:
        (tmp_path/'pkg/helper.py').symlink_to(tmp_path/'noise.py')
    except (OSError, NotImplementedError):
        pytest.skip('no symlink support')
    assert not cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path)).hits


def test_tiny_wire_budget(tmp_path):
    seed(tmp_path)
    r=cc.compile_context(tmp_path,'calculate',focus=focus(tmp_path),limits=cc.Limits(max_chars=20))
    assert len(r.text)<=20 and not r.hits


def run(tool, ctx, arg):
    return asyncio.run(tool.run(json.dumps(arg),ctx=ctx))


def get_cursor(text):
    return re.search(r'next_cursor=([a-f0-9]{24})',text).group(1)


def test_focus_cursor_pins_direction_and_anchor(tmp_path,monkeypatch):
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
    p=put(tmp_path,'main.py','\n'.join(f'import mod{i:02}' for i in range(9))+'\n')
    for i in range(9): put(tmp_path,f'mod{i:02}.py','answer = 1\n')
    put(tmp_path,'reverse.py','import main\nanswer = 2\n')
    f=focus(tmp_path,'main.py');tool=cc.SearchContextTool();ctx=SimpleNamespace(worktree=tmp_path)
    first=run(tool,ctx,{'query':'answer','focus':vars(f)})
    cursor=get_cursor(first)
    second=run(tool,ctx,{'cursor':cursor})
    assert 'mod06.py' in second and 'mod00.py' not in second and 'reverse.py' not in second
    assert second==run(tool,ctx,{'cursor':cursor})
    unrelated=run(tool,ctx,{'query':'answer'})
    assert cc.navigation_available(ctx,first) and cc.navigation_available(ctx,unrelated)
    p.write_text('import reverse\n')
    assert 'fresh observation' in run(tool,ctx,{'cursor':cursor})
    assert not cc.navigation_available(ctx,first) and cc.navigation_available(ctx,unrelated)
    assert 'expired' in run(tool,ctx,{'cursor':cursor})


def test_focus_off_and_conflicting_fields_refused(tmp_path,monkeypatch):
    seed(tmp_path);tool=cc.SearchContextTool();ctx=SimpleNamespace(worktree=tmp_path)
    arg={'query':'answer','focus':vars(focus(tmp_path))}
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','off')
    assert run(tool,ctx,arg).startswith('ERROR:')
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
    assert run(tool,ctx,{**arg,'graph':False}).startswith('ERROR:')
    assert run(tool,ctx,{**arg,'focus':{'path':'x.py'}}).startswith('ERROR:')
    assert run(tool,ctx,arg).startswith('Context search:')


def test_changed_importer_drops_edge_even_on_warm_vm(tmp_path):
    seed(tmp_path);f=focus(tmp_path,direction='importers');vm=cc.context_vm()
    assert cc.compile_context(tmp_path,'answer',focus=f,vm=vm).hits
    put(tmp_path,'pkg/reverse.py','import noise\n')
    assert not cc.compile_context(tmp_path,'answer',focus=f,vm=vm).hits


def test_manual_seen_applies_to_focus(tmp_path):
    seed(tmp_path);f=focus(tmp_path)
    hit=cc.compile_context(tmp_path,'calculate',focus=f).hits[0]
    assert not cc.compile_context(tmp_path,'calculate',focus=f,seen=(cc.EvidenceRef(hit.path,hit.start,hit.end,hit.digest),)).hits
