# GigaForge — SOTA Engineering / Wave 1

Дата: 2026-12-10. Исходная версия: 6.0.0 из предоставленного GigaForge-clean.zip. Это экспериментальная инженерная ветка, **не подтверждённый SOTA-релиз**. Версия пакета намеренно оставлена неизменной. В проекте 221 Python-модуль и 160 исходных файлов тестов; аудит был направлен на путь выполнения ReAct, его инструменты, кэш и статистику оценки, а не исчерпывающий обзор всех модулей.

## Архитектурный диагноз

В исходнике уже присутствуют LangGraph Goal/ReAct/subagents, L0 tree-sitter/SQLite, Context Firewall, budget reservations, retry/breaker, ToT, self-consistency, self-debug, constitutional review, Goal workspace, approval, browser/WCAG checks, SWE-bench и Propose–Probe–Compose (`harness/evolve.py`). Не надо дублировать их новым фреймворком. Приоритет — реальная достижимость, качество сигналов, воспроизводимость и экспериментальное сравнение.

| Исходный дефект | Реализация Wave 1 | Риск / ограничение |
|---|---|---|
| `agents/engine.py` выбирает LangGraph, а `langgraph_react.py` обходит кэш, часть нормализации, parallel | Кэш и нормализация подключены к `act`; `parallel` выполняется через существующий ограниченный read-only batch | Не прогнано на установленном LangGraph |
| Кэш считал только первые 2000 файлов, после чего stamp мог не отражать изменение | Content-addressed LRU; fail-closed на неполной проверке, symlink в обходе дерева, ошибке, превышении файлового/байтового бюджета; file-scoped stamp; async I/O; before/after ticket | Внешние изменения между чтением stamp и использованием не исключены атомарно; полный grep fingerprint может быть дороже grep; сравнить на реальных репозиториях |
| `reason` останавливался на контекстном пороге | Staged trimming → deterministic compaction → check → stop only if still oversized. Исходная траектория остаётся в checkpoint; компактация только в представлении для модели | Reactive provider overflow, output reservation и качество сжатия — следующие эксперименты; не доказана полнота сохранения смысла |
| Last-step finish терялся; parse failure мог повторно вызвать предыдущий action; reducer мог удвоить историю на budget-stop | Маршрутизация допускает finish в последнем разрешённом шаге; сбрасывает action на parse failure; добавляет только delta; ограничивает recursion limit по max_steps | Интеграционные тесты добавлены, но не выполнены в sandbox |
| Ошибки grep превращались в отсутствие совпадений; `read_structure` мог выйти за workspace | Ошибки не сжимаются в пустой набор; ripgrep получает `--`, проверяется exit code; timeout убивает процесс; Python grep ограничивает количество совпадений; read_structure проверяет resolved path | Это hardening, не замена OS sandbox; Python regex fallback и race/TOCTOU требуют отдельного аудита |
| Непарное сравнение результатов с нормальной аппроксимацией может давать ложные выводы | `scripts/compare_paired.py`: строгие одинаковые task IDs, wins/losses, exact McNemar, агрегаты cost/latency/tokens, fail-closed quality gate | Совпадение ID не подтверждает одинаковые условия; тест предполагает независимые пары, повторные rollout одной задачи не являются независимыми задачами |

## Проверка

В sandbox Python 3.13.5. `python -m pytest -q --disable-warnings --maxfail=3` остановился в conftest: обязательный LangGraph отсутствует. `python -m pip install -e .` не смог загрузить build dependencies (DNS); отсутствует также `tree_sitter_python`. Нет live-замера GigaChat, нет результата SWE-bench, нет сравнения качества по реальным задачам. Никаких фиктивных результатов.

Выполнено: 13/13 офлайн-тестов реальных независимых модулей (`python -m pytest --confcutdir=tests/offline tests/offline -q`), компиляция Python-исходников `python -m compileall -q gigaforge scripts/compare_paired.py tests/offline tests/test_merge_agent_layer.py`. Добавлены интеграционные тесты graph last-step finish, parse-failure no replay, batch safety; они ждут штатных зависимостей. Старый тест числа фактических grep-вызовов обновлён под кэш (4 reasoning calls, 1 grep). Не подменялась константа HAS_LANGGRAPH и не создавался fake runtime.

После установки зависимостей:

```bash
python -m pip install -e ".[dev]"
python -m playwright install chromium
python -m pytest -q
python -m gigaforge.cli bench --out candidate.json
python scripts/compare_paired.py baseline.json candidate.json
```

Сделать `baseline.json` тем же CLI на исходном архиве в отдельной среде. Не переносить кэш между вариантами, фиксировать model ID, версию зависимостей, commit/archive SHA256, task IDs, seeds (если доступны), output/total budget, timeout, sandbox/container, температурный режим. Сохранить сырые traces, provider errors, skipped results. Quality gate можно использовать с `--require-quality-gain` только для статистически корректного набора; маленький детерминированный bench — smoke test, не тест SOTA.

## Дорожная карта (следующие экспериментальные волны)

| Приоритет | Механизм | Гипотеза / критерий приёмки |
|---|---|---|
| P0 | Replay-safe graph: durable tool journal, idempotency keys, prepare/commit, reconcile после сбоя, immutable evidence hashes | Crash injection между tool side effect и checkpoint; отсутствие двойных операций и потери бюджета |
| P0 | Differential evaluation: frozen baseline, manifest, paired multi-seed A/B, отдельные dev/held-out splits, раздельные provider/infrastructure failures | Сравнимые resolved rate, cost/resolved, p50/p95 latency, token efficiency; без утечки тестовых ответов |
| P1 | Evidence-guided adaptive controller поверх существующей decision ladder: escalation по неопределённости, coverage и тестовым сигналам, budget-aware anytime stop | При равной стоимости выше resolved rate, либо равная точность с меньшими затратами; ablation маршрутизации |
| P1 | Context compiler: path/symbol-scoped observations, bounded line-range reads, BM25 + L0 graph expansion, deduplication, context provenance; deterministic elision до model summaries | Recall@k релевантных файлов, токены, точность редактирования; invalidation и adversarial context tests |
| P1 | Independent verifier: отделить автора от критика; test-failure reproduction, public tests и regression checks, независимый structured verdict с evidence IDs | Меньше ложных accept при фиксированном бюджете; измерять mutation testing, hidden tests и false reject |
| P2 | Budget-aware portfolio: isolated worktrees, diverse trajectories, early pruning, patch dedup + evidence ranking; увеличивать K лишь по необходимости | Pass@1 выбранного решения против oracle pass@k, стоимость, diversity, stop regret |
| P2 | Safe harness evolution: расширить существующий `harness/evolve.py`, frozen surfaces, held-out acceptance, shadow/canary, rollback; не self-modifying runtime | Победа на held-out при отсутствии критических регрессий, воспроизводимый manifest |
| P2 | Strong execution boundary: hermetic sandbox, bounded stdout/stderr, subprocess tree cancellation, restricted network/credentials, capability-aware MCP; prompt-injection isolation | Red-team suite на path traversal, tool injection, credential leakage и false evidence; fail closed |

Рекомендуемый порядок benchmark: локальные regression/smoke → SWE-bench Verified на фиксированном dev-subset (дешёвый A/B) → полный held-out SWE-bench Verified и Terminal-Bench в одинаковых окружениях → отдельные artifact/UI и long-horizon recovery оценки. Не заявлять SOTA без сравнительных данных и корректного описания модели/среды. SWE-bench Verified — 500 задач; результаты нескольких выбранных задач не представляют весь benchmark.

## Исследовательские источники

- SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering (NeurIPS 2024): https://papers.nips.cc/paper_files/paper/2024/hash/5a7c947568c1b1328ccc5230172e1e7c-Abstract-Conference.html — интерфейс инструментов важен для качества агента.
- Anthropic, Effective harnesses for long-running agents (2025): https://www.anthropic.com/research/effective-harnesses-for-long-running-agents — структурированный handoff и длительное выполнение.
- Anthropic, Harness design for long-running apps (2026): https://www.anthropic.com/research/harness-design-long-running-apps — раздельная оценка и целевая декомпозиция; сложность должна быть обоснована.
- An Empirical Study of Harness Design for Coding Agents (2026, preprint): https://arxiv.org/abs/2609.20804 — ablation планирования, action space и context management.
- Rethinking Verification in Agent Harnesses (2026, preprint): https://arxiv.org/abs/2610.34577 — независимая критика как ось test-time scaling.
- Scaling Test-Time Compute for Agentic Coding (2026, preprint): https://arxiv.org/abs/2604.16529 — compact rollout representations и test-time scaling.
- SWE-bench Verified: https://www.swebench.com/verified — официальный benchmark и leaderboard.

Это исследовательские ориентиры, не доказательства улучшения именно GigaForge. Изменения Wave 1 — собственная реализация поверх имеющегося кода, не копирование внешних пакетов.
