import concurrent.futures
import sqlite3
import threading

import pytest
from gigaforge.resource_envelope import AdmissionDenied, ResourceEnvelope


def test_atomic_batch_and_immutable_cap(tmp_path):
    path=tmp_path/'budget.sqlite'
    with ResourceEnvelope(path,100) as e:
        e.reserve_batch({'a':30,'b':40})
        with pytest.raises(AdmissionDenied): e.reserve_batch({'c':20,'d':20})
        assert e.snapshot()['remaining']==30
        with pytest.raises(sqlite3.IntegrityError): e.reserve_batch({'new':1,'a':1})
        assert [x['key'] for x in e.snapshot()['claims']]==['a','b']
    with pytest.raises(ValueError,match='immutable'): ResourceEnvelope(path,101)


def test_no_recycling_unverified_usage(tmp_path):
    path=tmp_path/'budget.sqlite'
    with ResourceEnvelope(path,100) as e:
        e.reserve_batch({'a':50,'b':50})
        e.settle('a',1)
        e.settle('b',None)
        assert e.snapshot()['charged']==100
    with ResourceEnvelope(path,100) as e:
        with pytest.raises(AdmissionDenied): e.reserve_batch({'c':1})
        assert [x['status'] for x in e.snapshot()['claims']]==['reported','unknown']


def test_overage_never_disappears(tmp_path):
    with ResourceEnvelope(tmp_path/'budget.sqlite',100) as e:
        e.reserve_batch({'a':50,'b':50})
        e.settle('a',70)
        e.settle('a',70) # idempotent
        with pytest.raises(AdmissionDenied): e.settle('a',1)
        assert e.snapshot()['overdrawn']==20
        assert e.snapshot()['remaining']==0


def test_authoritative_settlement_can_release_capacity(tmp_path):
    with ResourceEnvelope(tmp_path/'budget.sqlite',100) as e:
        e.reserve_batch({'a':100})
        e.settle('a',20,authoritative=True)
        e.reserve_batch({'b':80})
        assert e.snapshot()['remaining']==0


def test_concurrent_admission_is_atomic(tmp_path):
    path=tmp_path/'budget.sqlite'
    with ResourceEnvelope(path,100): pass
    gate=threading.Barrier(8)
    def worker(i):
        with ResourceEnvelope(path,100) as e:
            gate.wait(timeout=10)
            try: e.reserve_batch({str(i):20})
            except AdmissionDenied: return False
            return True
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(worker, range(8)))==5
    with ResourceEnvelope(path,100) as e:
        assert e.snapshot()['charged']==100


@pytest.mark.parametrize('value',[-1,0,True,1.2,2**63])
def test_invalid_reservations_fail_closed(tmp_path,value):
    with ResourceEnvelope(tmp_path/'budget.sqlite',100) as e:
        with pytest.raises(ValueError): e.reserve_batch({'a':value})
        assert e.snapshot()['claims']==[]
