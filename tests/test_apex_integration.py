"""Apex grading with native ReAct, actual tools and real metered HTTP adapter.
The HTTP reply is controlled by a local MockTransport, not GigaChat.
"""
import asyncio
import json
from pathlib import Path
import sys

import httpx

from gigaforge import apex
from gigaforge.energetics import PATH_ENV, ID_ENV
from gigaforge.agents.langgraph_react import run_react_native_async
from gigaforge.agents.react_tools import ReadFileTool, WriteFileTool
from test_energetics_integration import raw_client
from test_merge_agent_layer import _react_runner, _task_state, _react_ctx
from offline.test_apex import fixture, git


def test_apex_grades_actual_native_react_edit_and_transport_usage(tmp_path,monkeypatch):
    path, raw, repo=fixture(tmp_path)
    raw['tasks'][0]['energy_cap']=10_000_000
    raw['tasks'][0]['budget']=1000
    path.write_text(json.dumps(raw))
    catalog=apex.load_catalog(path)
    seen=[]
    for key,value in {'GIGAFORGE_RUNTIME_PROFILE':'native','GIGAFORGE_ADAPTIVE_REACT':'off',
                      'GIGAFORGE_PREDICT':'active','GIGAFORGE_COGNITIVE_BODY':'active',
                      'GIGAFORGE_INTELLIGENCE':'off','GIGAFORGE_HOMEOSTASIS':'off',
                      'GIGAFORGE_NATIVE_CHECKPOINTS':'off'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)
    def author(task, root, directory, env):
        monkeypatch.setenv(PATH_ENV,env[PATH_ENV]);monkeypatch.setenv(ID_ENV,env[ID_ENV])
        answers=[json.dumps({'thought':'inspect','action':'read_file','action_input':'calc.py'}),
                 json.dumps({'thought':'fix','action':'write_file','action_input':json.dumps({'path':'calc.py','content':'def mul(a,b):\n    return a*b\n'})}),
                 json.dumps({'thought':'done','action':'finish','action_input':'[]'})]
        def handler(req):
            seen.append(json.loads(req.content))
            return httpx.Response(200,json={'choices':[{'message':{'content':answers[len(seen)-1]}}],
                                           'usage':{'prompt_tokens':10,'completion_tokens':10,'total_tokens':20}})
        runner=_react_runner(answers,[ReadFileTool(),WriteFileTool()])
        async def execute():
            runner._client=raw_client(handler)
            try:return await run_react_native_async(runner,task.goal,_task_state(),ctx=_react_ctx(root))
            finally:await runner.client._http.aclose()
        outcome=asyncio.run(execute())
        assert outcome.finished and outcome.llm_calls==3
        assert outcome.steps[1]['prediction']['status']=='matched'
        assert (root/'calc.py').read_text()=='def mul(a,b):\n    return a*b\n'
        # Report from the actual ReAct outcome; this adapter is not the full CLI pipeline.
        tokens=sum(s.get("llm_usage",{}).get("tokens_in",0)+s.get("llm_usage",{}).get("tokens_out",0)
                   for s in outcome.steps)
        (directory/'author.json').write_text(json.dumps(dict(status='succeeded',accepted=True,tokens=tokens,
            calls=outcome.llm_calls,cache_hit=False,degraded=[],dlq=[],diff=git(root,'diff').decode())))
        return {'returncode':0,'timeout':False,'error':''}
    result=apex.run(catalog,tmp_path/'result',author=author)
    row=result['rows'][0]
    assert row['success'] is True, row
    assert row['tokens_total']==60 and row['pipeline_tokens']==60
    assert row['usage']['attempts']==3 and len(seen)==3
    assert row['cost_micros'] is None
    assert not git(repo,'status','--porcelain')
