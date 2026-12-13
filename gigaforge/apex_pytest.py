"""Phase-aware pytest check adapter for trusted ForgeApex catalogs.

Exit 0 = all expected cases passed; 1 = definite test failure; 2 = unknown
(collection/setup/teardown errors, skips, xfail/xpass, missing or extra cases).
Use exact node IDs and a prespecified expected case count. No plugin autoload.
This adapter itself runs as an independent subprocess of the evaluator.
"""
from __future__ import annotations

import argparse
import os
import sys


class Evidence:
    def __init__(self):
        self.selected = None
        self.reports = {}
        self.invalid = False

    def pytest_collection_finish(self, session):
        nodes = [i.nodeid for i in session.items]
        if len(set(nodes)) != len(nodes):
            self.invalid = True
        self.selected = nodes

    def pytest_collectreport(self, report):
        if report.failed or report.skipped:
            self.invalid = True

    def pytest_runtest_logreport(self, report):
        phases = self.reports.setdefault(report.nodeid, {})
        if (report.when in phases or report.when not in ('setup','call','teardown')
                or hasattr(report, 'wasxfail') or report.skipped
                or (report.failed and str(report.longrepr).startswith('[XPASS(strict)]'))):
            self.invalid = True
        phases[report.when] = report.outcome

    def classify(self, code, count):
        if (self.invalid or self.selected is None or len(self.selected) != count
                or set(self.selected) != set(self.reports)):
            return 2
        failed = 0
        for phases in self.reports.values():
            if (set(phases) != {'setup','call','teardown'} or phases['setup'] != 'passed'
                    or phases['teardown'] != 'passed' or phases['call'] not in ('passed','failed')):
                return 2
            failed += int(phases['call'] == 'failed')
        if code == 0 and not failed:
            return 0
        if code == 1 and failed:
            return 1
        return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expect-cases', type=int, required=True)
    parser.add_argument('nodes', nargs='+')
    args = parser.parse_args(argv)
    if not 1 <= args.expect_cases <= 10000 or len(set(args.nodes)) != len(args.nodes):
        return 2
    if any('::' not in node or node.startswith('-') for node in args.nodes):
        print('Apex pytest requires explicit node IDs', file=sys.stderr)
        return 2
    # The check's parent starts a fresh process. Do not autoload unrelated
    # installed plugins or allow PYTEST_ADDOPTS to silently change selection.
    os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONDONTWRITEBYTECODE='1')
    os.environ.pop('PYTEST_ADDOPTS', None)
    os.environ.pop('PYTEST_PLUGINS', None)
    sys.dont_write_bytecode = True
    try:
        import pytest
    except ImportError:
        return 2
    evidence = Evidence()
    code = pytest.main(['-q','-p','no:cacheprovider','-o','addopts=','--',*args.nodes], plugins=[evidence])
    return evidence.classify(int(code), args.expect_cases)


if __name__ == '__main__':
    raise SystemExit(main())
