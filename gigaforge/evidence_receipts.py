"""Typed derivation of the portfolio acceptance predicate from fresh checks.

No instruction executes tests. This is a consistency receipt, not attestation.
Time, logs and other operational metadata are deliberately excluded.
"""
from gigaforge.evidence_vm import EvidenceVM, Instruction, Operator, digest
from gigaforge.neuroscheduler import _check_outcome

_FIELDS = ('returncode', 'witness', 'expected', 'intact', 'timeout', 'error', 'passed')


def _checks(records, contract, baseline):
    return _check_outcome(records, contract, baseline=baseline)


def _gate(scope, baseline, candidate):
    # Scope is an explicit dependency even when Boolean results are identical.
    return bool(scope) and baseline and candidate


def acceptance_receipt(*, base, task, allowed, checks, timeout, tree, patch_sha256,
                       baseline, candidate):
    contract = [dict(argv=c['argv'], witness=c['witness']) for c in checks]
    scope = digest(dict(base=base, task=task, allowed=allowed, checks=contract,
                        timeout=timeout, tree=tree, patch_sha256=patch_sha256))
    def projection(records):
        return [{key:r[key] for key in _FIELDS} for r in records]
    vm = EvidenceVM((Operator('checks', '1', ('list','list','bool'), 'bool', _checks),
                     Operator('accept', '1', ('text','bool','bool'), 'bool', _gate)), max_entries=0)
    evaluation = vm.evaluate(dict(scope=scope, contract=contract, baseline=projection(baseline),
                                  candidate=projection(candidate), yes=True, no=False), (
        Instruction('baseline_ok','checks',('baseline','contract','yes')),
        Instruction('candidate_ok','checks',('candidate','contract','no')),
        Instruction('accepted','accept',('scope','baseline_ok','candidate_ok')),
    ))
    if not evaluation.value('accepted'):
        raise ValueError('EVM acceptance predicate rejected evidence')
    return dict(schema='gf-evm-acceptance-v1', scope_sha256=scope,
                root_sha256=evaluation.receipts['accepted'],
                baseline_sha256=evaluation.receipts['baseline_ok'],
                candidate_sha256=evaluation.receipts['candidate_ok'])


def portfolio_receipt(manifest, row, *, timeout=None, baseline=None, candidate=None):
    return acceptance_receipt(base=manifest['base'], task=manifest['task'], allowed=manifest['allowed'],
        checks=manifest['checks'], timeout=manifest['timeout_per_process'] if timeout is None else timeout,
        tree=row['tree'], patch_sha256=row['patch_sha256'],
        baseline=manifest['baseline'] if baseline is None else baseline,
        candidate=row['checks'] if candidate is None else candidate)


def inspect_portfolio(path):
    """Recompute an EVM receipt and check patch bytes without executing argv.

    This is only local consistency; an attacker can rewrite a report and hash
    together. Use trusted reverify for fresh external evidence.
    """
    from pathlib import Path
    from hashlib import sha256
    import json
    path=Path(path)
    if path.stat().st_size>32*1024*1024:
        raise ValueError('oversized report')
    report=json.loads(path.read_bytes())
    winner=report['winner']
    if (report['schema']!='gf-portfolio-v1' or report['status']!='verified'
            or type(winner) is not int or winner<0):
        raise ValueError('not a verified portfolio')
    rows=[r for r in report['candidates'] if r['index']==winner]
    if len(rows)!=1 or rows[0]['status']!='verified':
        raise ValueError('missing verified winner')
    receipt=portfolio_receipt(report,rows[0])
    if receipt!=report.get('evidence_vm'):
        raise ValueError('missing or inconsistent EVM receipt')
    patch_path=path.parent/'winner.patch'
    if not 0<patch_path.stat().st_size<=2*1024*1024:
        raise ValueError('empty or oversized patch')
    if sha256(patch_path.read_bytes()).hexdigest()!=rows[0]['patch_sha256']:
        raise ValueError('patch digest mismatch')
    return dict(status='consistent', receipt=receipt, external_checks_executed=0)


def main(argv=None):
    import argparse
    import json
    import sys
    parser=argparse.ArgumentParser(description='Inspect a Wave 9 portfolio receipt without executing checks.')
    parser.add_argument('report')
    args=parser.parse_args(argv)
    try:
        result=inspect_portfolio(args.report)
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        print(f'evidence receipt: {exc}',file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
