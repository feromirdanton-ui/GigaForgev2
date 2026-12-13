# GigaForge SOTA Engineering — Wave 2: evidence-adaptive ReAct

Дата: 2026-12-10. База: GigaForge-SOTA-Wave1.zip; версия пакета 6.0.0 сохранена. Экспериментальная ветка, не подтверждённый SOTA.

## Реализовано

- `agents/adaptive_policy.py`: чистая детерминированная политика `evidence-probe-v1`. Сигналы — два последовательных неуспеха (ошибка JSON, неизвестный инструмент, блокировка, явное `ERROR:`), повтор одной read-only команды с идентичным наблюдением, новое отклонение контрактом. Не используются самооценка модели, число шагов как суррогат сложности, содержимое произвольного вывода в качестве инструкции. Повтор записи не считается повтором чтения. Сигналы не являются доказательством истинной сложности; это проверяемые эвристики.
- `agents/langgraph_react.py`: интеграция в действующий граф до проверки окна и вызова провайдера; ровно один выбор маршрута на шаг. В active только при положительном решении запрашивается существующий `ModelRouter.decide_level`; Max остаётся под существующим `GIGAFORGE_ALLOW_MAX`. Если escalation недоступна, действует обычный маршрут. Не более двух рекомендованных одношаговых проб за эпизод, минимум один базовый шаг между ними. Нет дополнительных LLM-вызовов или увеличения step cap. Проба не является гарантией изменения модели.
- Контроллер видит остаток бюджета задачи и отдельные входные/выходные остатки фазы, включая активные резервации настоящего BudgetTracker. Для необязательной пробы нужен запас на оценённый вход и min(1024, установленный выходной предел) токенов. Это эвристический admission threshold, не изменение max_tokens. Фактическое резервирование осталось обязательным; токены входа всё ещё оценочные.
- `core/router.py`: устранён обход phase budget для маршрута с явной моделью или level; применяются per-run overrides. `decide_level` также читает override. Этот фикс относится к счётчикам маршрутизатора; прямой ReAct transport по-прежнему учитывается отдельным BudgetTracker, а не всеми счётчиками `ModelRouter.complete`.
- `core/budgets.py`: потокобезопасный `input_remaining`, симметричный `output_remaining`.
- В checkpoint step records и trace сохраняются решение, версия политики, причина, остатки бюджета, запрошенный level и routing fallback. В `llm_usage` — возвращённая провайдером модель (или запрошенная, если отсутствует), usage и latency. `harness/__init__.py` при полном наборе receipts использует их для токенов и цены каждого вызова; для старых результатов остаётся прежний fallback. Цены зависят от настроенной PriceTable, дефолтные цены условны. Неизвестная модель может иметь нулевую условную цену; ошибки/внутренние provider retries не обязательно отражены в receipts.

## Режимы и воспроизводимый эксперимент

В `.env` или окружении установите одну из настроек:

```dotenv
GIGAFORGE_ADAPTIVE_REACT=off
# shadow (default): собирает рекомендации, не меняет модель
# active: подключает ladder escalation только по сигналу
```

`off` сохраняет базовый выбор модели (но инженерные исправления и receipts Wave 2 остаются); `shadow` даёт counterfactual *рекомендации*, но не оценивает результат непроведённой пробы; `active` экспериментально применяет рекомендации. Max не включается автоматически. Если в каталоге нет более сильного разрешённого маршрута, активный режим может не дать смены модели. Необходимо зафиксировать разрешённый каталог, настройки цены и все параметры для A/B. Неверное значение режима вызывает явную ошибку конфигурации.

```bash
python -m pip install -e '.[dev]'
python -m pytest --confcutdir=tests/offline tests/offline -q
python -m pytest -q
# Linux/macOS, один и тот же task manifest / model catalog / budget
GIGAFORGE_ADAPTIVE_REACT=off python -m gigaforge.cli bench --out baseline.json
GIGAFORGE_ADAPTIVE_REACT=active python -m gigaforge.cli bench --out candidate.json
python scripts/compare_paired.py baseline.json candidate.json
```

Windows PowerShell: `$env:GIGAFORGE_ADAPTIVE_REACT = 'active'` перед запуском. Параметр `GIGAFORGE_ALLOW_MAX=1` выставлять только при разрешённой модели и согласованной стоимости. Для отделения эффекта Wave 2 целиком дополнительно сравнить Wave 1 с Wave 2 off; для эффекта политики сравнить Wave 2 off/active. Одинаковые task IDs, версии, модельный каталог, тесты, таймауты, бюджеты и начальное состояние, независимые run dirs. Сохранять JSONL traces и ledger. Сначала dev split, затем held-out. Критерий: положительный paired quality/cost trade-off и отсутствие критичных регрессий, а не число рекомендаций. Shadow не доказывает causal effect.

## Проверка

В текущем окружении выполнено 27/27 независимых офлайн-тестов (13 из Wave 1, 14 из Wave 2); compileall прошёл. Добавлены шесть параметризованных/отдельных интеграционных случаев (3 режима графа, input reservation, router budget, mixed-model receipt pricing). Их запуск заблокирован обязательной зависимостью LangGraph в conftest; в Wave 1 установка также блокировалась DNS. Никаких подмен LangGraph, результатов live GigaChat, SWE-bench или заявлений об улучшении процента решённых задач. Полный test suite нужен перед релизом. Текущие graph receipts не покрывают провайдерные ошибки, и call/token limits router не представляют глобальный атомарный счётчик прямых transport calls; это отдельный P0.

## Следующие эксперименты

1. Crash-safe tool journal: prepare/commit/reconcile с fault injection и учётом бюджета между checkpoint и side effect.
2. Evidence-based independent verifier и typed verdict, затем проверка портфеля из независимых worktrees; не запускать параллельные мутации в одном workspace.
3. Из offline traces выделить признаки с предсказуемым gain/cost; обучать contextual bandit только на независимых paired outcomes, не на уверенности модели. Shadow и held-out gating обязательны.
4. Улучшить учёт неуспешных запросов и совместное ограничение бюджетов, калибровать признаки 1024 / 2 / 2 на dev split до использования production.

## Исследовательские ориентиры

- RouteLLM, ICLR 2025: https://proceedings.iclr.cc/paper_files/paper/2025/hash/5503a7c69d48a2f86fc00b3dc09de686-Abstract-Conference.html — выбор модели как компромисс качества и стоимости. В Wave 2 собственная эвристическая политика, не перенос обученного RouteLLM.
- Anthropic, Building effective agents: https://www.anthropic.com/research/building-effective-agents — маршрутизация и проверяемые evaluator-optimizer loops. Это архитектурные ориентиры, не измерения GigaForge.
