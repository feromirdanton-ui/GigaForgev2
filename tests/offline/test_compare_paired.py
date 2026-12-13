"""Exact matched-task comparison tests."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location('paired', Path(__file__).resolve().parents[2] / 'scripts/compare_paired.py')
paired = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paired)


def rows(values):
    return [{'name': f't{i}', 'success': v, 'tokens_total': 10} for i, v in enumerate(values)]


def test_small_gain_not_significant():
    r = paired.compare(rows([False]), rows([True]))
    assert r['mcnemar_exact_p'] == 1 and r['quality_gate'] == 'not established'


def test_six_consistent_wins():
    r = paired.compare(rows([False] * 6), rows([True] * 6))
    assert r['mcnemar_exact_p'] == 0.03125 and r['quality_gate'] == 'pass'
    assert r['tokens_total']['change_percent'] == 0


def test_regressions_and_reordered_rows():
    r = paired.compare(rows([False, True]), list(reversed(rows([True, False]))))
    assert r['regressions'] == ['t1'] and r['delta_percentage_points'] == 0


def test_missing_or_duplicate_tasks_rejected():
    with pytest.raises(ValueError):
        paired.compare(rows([False]), rows([True, True]))
    with pytest.raises(ValueError):
        paired.compare(rows([False]), rows([True]) * 2)
