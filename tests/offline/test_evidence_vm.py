from concurrent.futures import ThreadPoolExecutor
import pytest
from gigaforge.evidence_vm import EvidenceVM, Instruction, Operator, canonical


def machine(**kw):
    return EvidenceVM((Operator('parity','1',('int',),'int',lambda x:x%2),
                       Operator('twice','1',('int',),'int',lambda x:2*x),
                       Operator('add','1',('int','int'),'int',lambda x,y:x+y)), **kw)


PROGRAM=(Instruction('a','parity',('x',)),Instruction('b','twice',('a',)),
         Instruction('c','add',('b','y')))


def test_early_cutoff_and_provenance():
    vm=machine()
    first=vm.evaluate({'x':1,'y':5},PROGRAM)
    same=vm.evaluate({'x':1,'y':5},PROGRAM)
    changed=vm.evaluate({'x':3,'y':5},PROGRAM)
    assert (first.executed,same.reused,changed.executed,changed.reused)==(3,3,1,2)
    assert first.value('c')==changed.value('c')==7
    assert first.receipts==same.receipts and first.receipts['c']!=changed.receipts['c']
    assert changed.values['c'].digest==first.values['c'].digest


def test_independent_branch():
    vm=machine()
    vm.evaluate({'x':1,'y':5},PROGRAM)
    x=vm.evaluate({'x':1,'y':6},PROGRAM)
    assert (x.executed,x.reused,x.value('c'))==(1,2,8)
    y=vm.evaluate({'x':2,'y':6},PROGRAM)
    assert (y.executed,y.value('c'))==(3,6)


@pytest.mark.parametrize('bad',[Instruction('x','parity',('x',)),Instruction('a','missing',('x',)),
    Instruction('a','twice',('future',)),Instruction('a','add',('x',)),Instruction('a','twice',('s',)),
    Instruction('a','twice',('a',))])
def test_preflight_invalid_ir(bad):
    vm=machine()
    with pytest.raises(ValueError):
        vm.evaluate({'x':1,'s':'hello'},(Instruction('first','twice',('x',)),bad))
    assert vm.stats()['misses']==0


@pytest.mark.parametrize('bad',[float('nan'),1.0,{'x':(1,2)},{1:'x'},object()])
def test_invalid_canonical(bad):
    with pytest.raises(ValueError): canonical(bad)


def test_boolean_not_integer():
    with pytest.raises(ValueError): machine().compute('twice',True)


def test_cache_bounds_and_disable():
    vm=machine(max_entries=1,max_bytes=2)
    vm.compute('twice',1);vm.compute('twice',2)
    assert vm.stats()['entries']==1
    vm.compute('twice',10000)
    assert vm.stats()['entries']==1 and vm.stats()['bytes']<=2
    off=machine(max_entries=0)
    assert off.evaluate({'x':1,'y':5},PROGRAM).executed==3
    assert off.evaluate({'x':1,'y':5},PROGRAM).executed==3


def test_mutation_isolation_and_concurrency():
    vm=EvidenceVM((Operator('copy','1',('list',),'list',lambda x:x),))
    source=[1,{'v':2}]
    a=vm.compute('copy',source); a[1]['v']=99
    assert vm.compute('copy',source)==source
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert all(x==source for x in pool.map(lambda _:vm.compute('copy',source),range(50)))
    assert vm.stats()['entries']==1


def test_operation_errors_not_cached():
    def fail(x): raise RuntimeError('transient')
    vm=EvidenceVM((Operator('fail','1',('int',),'int',fail),))
    for _ in range(2):
        with pytest.raises(RuntimeError):vm.compute('fail',1)
    assert vm.stats()['entries']==0 and vm.stats()['misses']==2


def test_output_type_and_bounds():
    vm=EvidenceVM((Operator('bad','1',('int',),'int',lambda x:True),))
    with pytest.raises(ValueError):vm.compute('bad',1)
    with pytest.raises(ValueError):canonical('x'*(4*1024*1024))
    with pytest.raises(ValueError):machine().evaluate({f'x{i}':i for i in range(257)},())


def test_operator_version_changes_receipt():
    def run(version):
        vm=EvidenceVM((Operator('id',version,('int',),'int',lambda x:x),))
        return vm.evaluate({'x':1},(Instruction('y','id',('x',)),)).receipts['y']
    assert run('1')!=run('2')


def test_receipt_inspection_never_executes_commands(tmp_path):
    import hashlib
    import json
    from gigaforge.evidence_receipts import portfolio_receipt, inspect_portfolio
    patch=b'diagnostic patch bytes'
    (tmp_path/'winner.patch').write_bytes(patch)
    record=dict(returncode=0,witness=False,expected=0,intact=True,timeout=False,error='',passed=True)
    row=dict(index=0,status='verified',tree='a'*40,patch_sha256=hashlib.sha256(patch).hexdigest(),checks=[record])
    manifest=dict(schema='gf-portfolio-v1',status='verified',winner=0,candidates=[row],base='b'*40,
                  task='test',allowed=['src'],checks=[dict(argv=['never-execute-this'],witness=False)],
                  timeout_per_process=1,baseline=[record])
    manifest['evidence_vm']=portfolio_receipt(manifest,row)
    report=tmp_path/'portfolio.json';report.write_text(json.dumps(manifest))
    assert inspect_portfolio(report)['external_checks_executed']==0
    (tmp_path/'winner.patch').write_bytes(b'tampered')
    with pytest.raises(ValueError,match='patch digest'): inspect_portfolio(report)
