"""Bounded, typed, content-addressed evaluation of trusted pure operations.

IR has no shell, filesystem, network or model instructions. Operator code is
trusted Python, not sandboxed. Receipts commit to dependencies and values; they
are not signatures, truth certificates or a substitute for external checks.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import json
from threading import RLock
from types import MappingProxyType
from typing import Callable, Mapping

MAX_VALUE = 4 * 1024 * 1024
MAX_NODES = 256
MAX_PROGRAM_BYTES = 16 * 1024 * 1024
_TYPES = {str: 'text', int: 'int', bool: 'bool', list: 'list', dict: 'object', type(None): 'null'}


def canonical(value) -> bytes:
    # Reject non-JSON values, floats (including NaN), mixed/non-string keys,
    # cycles and excessive depth. Exact types avoid surprising subclass hooks.
    def validate(x, depth=0):
        if depth > 32 or type(x) not in _TYPES:
            raise ValueError('unsupported evidence value or depth')
        if type(x) is list:
            for item in x:
                validate(item, depth+1)
        elif type(x) is dict:
            for k, item in x.items():
                if type(k) is not str:
                    raise ValueError('evidence keys must be strings')
                validate(item, depth+1)
    validate(value)
    data = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False).encode('ascii')
    if len(data) > MAX_VALUE:
        raise ValueError('evidence value exceeds limit')
    return data


def digest(value) -> str:
    return sha256(canonical(value)).hexdigest()


def _name(value):
    if type(value) is not str or not value or len(value) > 128 or not all(c.isascii() and (c.isalnum() or c in '._-') for c in value):
        raise ValueError('invalid IR identifier')
    return value


@dataclass(frozen=True)
class Value:
    kind: str
    data: bytes
    digest: str

    @classmethod
    def of(cls, obj):
        data = canonical(obj)
        return cls(_TYPES[type(obj)], data, sha256(data).hexdigest())

    def unpack(self):
        return json.loads(self.data)


@dataclass(frozen=True)
class Operator:
    name: str
    version: str
    inputs: tuple[str, ...]
    output: str
    fn: Callable

    def __post_init__(self):
        _name(self.name)
        _name(self.version)
        if (type(self.inputs) is not tuple or len(self.inputs) > 32
                or any(k not in _TYPES.values() for k in (*self.inputs, self.output))
                or not callable(self.fn)):
            raise ValueError('invalid operator signature')


@dataclass(frozen=True)
class Instruction:
    id: str
    op: str
    deps: tuple[str, ...]


@dataclass(frozen=True)
class Evaluation:
    values: Mapping[str, Value]
    receipts: Mapping[str, str]
    executed: int
    reused: int

    def value(self, node: str):
        return self.values[node].unpack()


class EvidenceVM:
    """Immutable operator registry + bounded in-memory LRU of pure values.

    Cache keys depend on *values* rather than upstream receipt hashes: when a
    changed input yields the same intermediate result, downstream work can be
    skipped. Receipt hashes still change to reflect new provenance.
    """
    def __init__(self, operators: tuple[Operator, ...], *, max_entries=1024, max_bytes=16*1024*1024):
        if (type(max_entries) is not int or not 0 <= max_entries <= 8192
                or type(max_bytes) is not int or not 0 <= max_bytes <= 64*1024*1024):
            raise ValueError('invalid cache limits')
        registry = {o.name: o for o in operators}
        if len(registry) != len(operators) or len(registry) > 128:
            raise ValueError('duplicate or excessive operators')
        self._ops = MappingProxyType(registry)
        self._cache: OrderedDict[tuple, Value] = OrderedDict()
        self._max_entries, self._max_bytes = max_entries, max_bytes
        self._bytes = self._hits = self._misses = 0
        self._lock = RLock()

    def stats(self):
        with self._lock:
            return dict(entries=len(self._cache), bytes=self._bytes, hits=self._hits, misses=self._misses)

    def _invoke(self, op: Operator, args: tuple[Value, ...]) -> tuple[Value, bool]:
        if tuple(v.kind for v in args) != op.inputs:
            raise ValueError('operator argument type mismatch')
        key = (op.name, op.version, tuple((v.kind, v.digest) for v in args))
        with self._lock:
            found = self._cache.get(key)
            if found is not None:
                self._cache.move_to_end(key)
                self._hits += 1
                return found, True
            self._misses += 1
        # Run outside the lock. Concurrent identical requests may compute twice;
        # correctness does not require single-flight for pure operations.
        result = Value.of(op.fn(*(v.unpack() for v in args)))
        if result.kind != op.output:
            raise ValueError('operator result type mismatch')
        with self._lock:
            if self._max_entries and len(result.data) <= self._max_bytes:
                old = self._cache.pop(key, None)
                if old is not None:
                    self._bytes -= len(old.data)
                self._cache[key] = result
                self._bytes += len(result.data)
                while len(self._cache) > self._max_entries or self._bytes > self._max_bytes:
                    _, evicted = self._cache.popitem(last=False)
                    self._bytes -= len(evicted.data)
        return result, False

    def compute(self, name: str, *args):
        """Convenient one-instruction API, same typed value/cache semantics."""
        op = self._ops.get(name)
        if op is None:
            raise ValueError('unknown operator')
        if len(args) != len(op.inputs):
            raise ValueError('operator argument count mismatch')
        values = tuple(Value.of(x) for x in args)
        if sum(len(v.data) for v in values) > MAX_PROGRAM_BYTES:
            raise ValueError('argument budget exceeded')
        return self._invoke(op, values)[0].unpack()

    def evaluate(self, inputs: Mapping[str, object], program: tuple[Instruction, ...]) -> Evaluation:
        """Validate the entire topologically ordered IR before invoking an op.

        Only backward references are legal; cycles/forward refs are rejected.
        Inputs and outputs are snapshots, and no caller mutation affects cache.
        """
        if len(inputs)+len(program) > MAX_NODES:
            raise ValueError('IR node limit exceeded')
        values = {_name(k): Value.of(v) for k,v in inputs.items()}
        total = sum(len(v.data) for v in values.values())
        if total > MAX_PROGRAM_BYTES:
            raise ValueError('IR value budget exceeded')
        kinds = {k:v.kind for k,v in values.items()}
        for step in program:
            _name(step.id)
            op = self._ops.get(step.op)
            if (step.id in kinds or op is None or type(step.deps) is not tuple
                    or len(step.deps) != len(op.inputs)
                    or any(d not in kinds for d in step.deps)
                    or tuple(kinds[d] for d in step.deps) != op.inputs):
                raise ValueError('invalid IR dependency, duplicate, operator or type')
            kinds[step.id] = op.output
        receipts = {k:digest(['evm-input-v1',k,v.kind,v.digest]) for k,v in values.items()}
        reused = 0
        for step in program:
            op = self._ops[step.op]
            args = tuple(values[d] for d in step.deps)
            value, hit = self._invoke(op,args)
            reused += int(hit)
            total += len(value.data)
            if total > MAX_PROGRAM_BYTES:
                raise ValueError('IR value budget exceeded')
            values[step.id] = value
            receipts[step.id] = digest(['evm-step-v1',step.id,op.name,op.version,
                                        [[d,receipts[d],values[d].kind,values[d].digest] for d in step.deps],
                                        value.kind,value.digest])
        return Evaluation(MappingProxyType(values),MappingProxyType(receipts),len(program)-reused,reused)
