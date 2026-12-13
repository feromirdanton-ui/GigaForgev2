"""Bounded evidence navigation on real files, no provider or optional runtime."""
import asyncio
import json
import re
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest
from test_context_compiler import cc, put
from gigaforge.evolution import Genome, fingerprint
from gigaforge.navigation import navigation_mode


def token(text):
    return re.search(r'next_cursor=([a-f0-9]{24})', text).group(1)


def search(tool, ctx, arg):
    return asyncio.run(tool.run(arg if isinstance(arg,str) else json.dumps(arg),ctx=ctx))


def paths(text):
    return set(re.findall(r'^"([^"\n]+)":\d+-\d+ sha256=',text,re.M))


@pytest.fixture
def active(monkeypatch,tmp_path):
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
    for i in range(16):
        put(tmp_path,f'item{i:02}.py',f'def frobnicator():\n    return {i}\n')
    return cc.SearchContextTool(),SimpleNamespace(worktree=tmp_path)


def test_cursor_advances_without_repeating_ranges(active):
    tool,ctx=active
    first=search(tool,ctx,{'query':'frobnicator','graph':False})
    second=search(tool,ctx,{'cursor':token(first)})
    third=search(tool,ctx,{'cursor':token(second)})
    assert len(paths(first))==len(paths(second))==6
    assert len(paths(third))==4
    assert not paths(first)&paths(second) and not paths(first)&paths(third) and not paths(second)&paths(third)
    empty=search(tool,ctx,{'cursor':token(third)})
    assert 'no new ranked excerpts' in empty and not paths(empty) and 'next_cursor=' not in empty
    assert all(len(s)<=4800 for s in (first,second,third,empty))


def test_repeat_is_stable_and_restart_is_explicit(active):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    assert search(tool,ctx,'frobnicator')==first
    payload={'cursor':token(first)}
    second=search(tool,ctx,payload)
    assert search(tool,ctx,payload)==second
    assert search(tool,ctx,'frobnicator')==first


def test_changed_file_is_eligible_again(active):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    path=sorted(paths(first))[0]
    put(ctx.worktree,path,'def frobnicator():\n    return 999999\n')
    second=search(tool,ctx,{'cursor':token(first)})
    assert path in paths(second) and '999999' in second


def test_context_and_root_isolation(active,tmp_path):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator');payload={'cursor':token(first)}
    other=SimpleNamespace(worktree=ctx.worktree)
    assert search(tool,other,payload).startswith('ERROR:')
    assert token(search(tool,other,'frobnicator'))!=token(first)
    ctx.context_navigation=None
    assert search(tool,ctx,payload).startswith('ERROR:')
    ctx.worktree=tmp_path/'other';ctx.worktree.mkdir()
    assert search(tool,ctx,payload).startswith('ERROR:')


@pytest.mark.parametrize('bad',[{'cursor':'0'*24},{'cursor':False},{'cursor':'x'}, {'cursor':'0'*24,'query':'frobnicator'}, {'cursor':'0'*24,'seen':[]}])
def test_bad_cursor_refused(active,bad):
    tool,ctx=active
    assert search(tool,ctx,bad).startswith('ERROR:')


def test_off_preserves_search_and_refuses_cursor(active,monkeypatch):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','off')
    assert search(tool,ctx,'frobnicator')==cc.compile_context(ctx.worktree,'frobnicator').text
    assert search(tool,ctx,{'cursor':token(first)}).startswith('ERROR:')


def test_manual_seen_still_supported_without_cursor(active):
    tool,ctx=active
    hit=cc.compile_context(ctx.worktree,'frobnicator').hits[0]
    result=search(tool,ctx,{'query':'frobnicator','seen':[dict(path=hit.path,start=hit.start,end=hit.end,sha256=hit.digest)]})
    assert hit.path not in paths(result) and 'next_cursor=' not in result


def test_seen_before_frontier_cutoff(tmp_path):
    p=put(tmp_path,'dense.py',('frobnicator frobnicator frobnicator\n'*24)*160)
    put(tmp_path,'target.py','frobnicator = 1\n')
    source=cc._load(tmp_path,'dense.py',192*1024)[0]
    result=cc.compile_context(tmp_path,'frobnicator',graph=False,seen=(cc.EvidenceRef('dense.py',1,3840,source.digest),))
    assert [h.path for h in result.hits]==['target.py']


def test_bound_cursor_count(active):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    for i in range(17):
        assert 'next_cursor=' in search(tool,ctx,f'frobnicator {i}')
    assert len(ctx.context_navigation._pages)==16
    assert search(tool,ctx,{'cursor':token(first)}).startswith('ERROR:')


def test_page_limit(tmp_path,monkeypatch):
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
    for i in range(60):put(tmp_path,f'item{i:02}.py','frobnicator = 1\n')
    tool,ctx=cc.SearchContextTool(),SimpleNamespace(worktree=tmp_path)
    text=search(tool,ctx,'frobnicator')
    all_paths=set(paths(text))
    for i in range(7):
        text=search(tool,ctx,{'cursor':token(text)})
        assert not all_paths&paths(text)
        all_paths |= paths(text)
    assert len(all_paths)==48 and 'page limit reached' in text and 'next_cursor=' not in text


def test_parallel_cursor_replay_is_immutable(active):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    async def both():
        arg=json.dumps({'cursor':token(first)})
        return await asyncio.gather(tool.run(arg,ctx=ctx),tool.run(arg,ctx=ctx))
    left,right=asyncio.run(both())
    assert left==right and not paths(left)&paths(first)


def test_evm_navigation_parity(active,monkeypatch):
    tool,ctx=active
    monkeypatch.setenv('GIGAFORGE_EVM_CONTEXT','on')
    evm=cc.SearchContextTool();other=SimpleNamespace(worktree=ctx.worktree)
    a=search(tool,ctx,'frobnicator');b=search(evm,other,'frobnicator')
    for _ in range(2):
        assert a.split('\n[Navigation:')[0]==b.split('\n[Navigation:')[0]
        a=search(tool,ctx,{'cursor':token(a)});b=search(evm,other,{'cursor':token(b)})
    assert paths(a)==paths(b) and evm._vm.stats()['hits']>0


def test_navigation_genome_preserves_prior_identity():
    old=Genome(intelligence='active');fields=asdict(old)
    # Reconstruct the Wave 19 schema, which had neither later locus.
    del fields['navigation'];del fields['compass'];del fields['hypothesis']
    assert old.id==fingerprint(fields)=='b3649640d0d85e50cc1bd465e91c8f3f608691c9db2fd97e6fca1fc2d7279f7c'
    new=replace(old,navigation='active')
    assert new in old.neighbors() and old.id!=new.id
    assert old.env()['GIGAFORGE_NAVIGATION']=='off' and new.env()['GIGAFORGE_NAVIGATION']=='active'
    with pytest.raises(ValueError):navigation_mode('shadow')


def test_exact_host_observation_and_live_cursor_required(active):
    tool,ctx=active
    first=search(tool,ctx,'frobnicator')
    assert cc.navigation_available(ctx,first)
    assert not cc.navigation_available(ctx,first+' ')
    assert not cc.navigation_available(ctx,f'next_cursor={token(first)}')
    assert not cc.navigation_available(SimpleNamespace(worktree=ctx.worktree),first)
    for i in range(17):search(tool,ctx,f'frobnicator {i}')
    assert not cc.navigation_available(ctx,first)
    assert len(ctx.context_navigation._wire_digests)==16


def test_cancelled_search_cannot_issue_cursor(active,monkeypatch):
    import threading
    tool,ctx=active
    original=cc.compile_context
    entered=threading.Event(); release=threading.Event()
    def delayed(*a,**k):
        entered.set()
        assert release.wait(5)
        return original(*a,**k)
    monkeypatch.setattr(cc,'compile_context',delayed)
    async def cancel():
        t=asyncio.create_task(tool.run('frobnicator',ctx=ctx))
        try:
            assert await asyncio.to_thread(entered.wait,5)
            t.cancel()
            with pytest.raises(asyncio.CancelledError):await t
        finally:release.set()
    asyncio.run(cancel())
    assert not ctx.context_navigation._pages


def test_long_address_does_not_destroy_valid_observation(active):
    # The OS may not support such paths; exercise the metadata boundary directly.
    tool,ctx=active
    session=cc._navigation_session(ctx)
    result=cc.Result((cc.Hit('a'*1025,1,1,'a'*64,'x',1.0,'lexical'),),1,1,1,False,0,'valid observation')
    footer=session.advance(cc._NavigationPage('x',False),result)
    assert 'address limit reached' in footer and not session._pages
