"""Portable planning templates. They contain instructions, never execution state.

A template's step keys are local to the template. Import always remaps them to
fresh OPUS IDs in a single board transaction. JSON is data, never executed.
"""
from __future__ import annotations

import json
import re

MAX_TEMPLATE_BYTES = 512 * 1024
MAX_STEPS = 100


def _plain(value, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise ValueError('Invalid template text or length')
    value.encode('utf-8')
    value = value.strip()
    if required and not value:
        raise ValueError('Template text is required')
    return value


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('Duplicate JSON key in workflow')
        obj[key] = value
    return obj


def validate_template(source, prefix=''):
    """Return canonical steps in topological order, with preview-only layers."""
    if not isinstance(source, str) or len(source.encode('utf-8')) > MAX_TEMPLATE_BYTES:
        raise ValueError('Workflow JSON exceeds 512 KiB')
    try:
        obj = json.loads(source, object_pairs_hook=_object)
    except (RecursionError, json.JSONDecodeError) as exc:
        raise ValueError('Invalid workflow JSON') from exc
    if not isinstance(obj, dict) or set(obj) != {'version','title','steps'} or type(obj['version']) is not int or obj['version'] != 1:
        raise ValueError('Expected workflow schema version 1 (title, steps)')
    title = _plain(obj['title'], 100)
    prefix = _plain(prefix, 60, False)
    steps = obj['steps']
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError('Workflow must contain 1–100 steps')
    by_key = {}
    for row in steps:
        if not isinstance(row, dict) or set(row) != {'key','title','brief','deps'}:
            raise ValueError('Each step must contain key, title, brief and deps only')
        key = row['key']
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', key) or key in by_key:
            raise ValueError('Invalid or duplicate step key')
        name = _plain(row['title'], 160)
        if prefix:
            name = _plain(prefix+' · '+name, 160)
        deps = row['deps']
        if not isinstance(deps, list) or len(deps) > 24 or not all(isinstance(d,str) for d in deps) or len(deps) != len(set(deps)):
            raise ValueError('Invalid step dependencies')
        by_key[key] = {'key':key,'title':name,'brief':_plain(row['brief'],12000,False),'deps':deps}
    for row in by_key.values():
        if any(d not in by_key for d in row['deps']):
            raise ValueError('Unknown template prerequisite')
    done, visiting, order, layers = set(), set(), [], {}
    def visit(key):
        if key in visiting:
            raise ValueError('Workflow dependency cycle')
        if key in done:
            return
        visiting.add(key)
        row = by_key[key]
        for d in row['deps']:
            visit(d)
        visiting.remove(key)
        done.add(key)
        layers[key] = 1 + max((layers[d] for d in row['deps']), default=0)
        order.append({**row,'layer':layers[key]})
    for key in by_key:
        visit(key)
    return {'title':title,'steps':order,'count':len(order),'edges':sum(len(s['deps']) for s in order),'levels':max(layers.values())}


def serialize_template(title, steps):
    raw = json.dumps({'version':1,'title':title,'steps':steps},ensure_ascii=False,indent=2)
    validate_template(raw)
    return raw


def catalog(en=False):
    def template(key, title, rows):
        steps = [{'key':ident,'title':name,'brief':brief,'deps':deps} for ident,name,brief,deps in rows]
        return {'key':key,'title':title,'source':serialize_template(title,steps)}
    if en:
        return [
            template('development','Development & review',[
                ('audit','Inspect existing code','Map requirements, current behavior and constraints. Record evidence.',[]),
                ('design','Design the change','Choose a minimal compatible architecture and acceptance criteria.',['audit']),
                ('build','Implement','Integrate into the actual project and preserve existing behavior.',['design']),
                ('test','Test & review','Run available regression checks; report failures and skipped tests.',['build']),
                ('docs','Document','Describe usage, changes and limitations.',['build']),
                ('accept','Human acceptance','Review evidence and deliverables; accept only after explicit review.',['test','docs'])]),
            template('research','Research & synthesis',[
                ('question','Define research question','Clarify scope, criteria and assumptions.',[]),
                ('sources','Collect evidence','Find relevant sources and record provenance.',['question']),
                ('analysis','Compare evidence','Separate confirmed facts, conflicts and unknowns.',['sources']),
                ('synthesis','Write synthesis','Prepare an evidence-based answer with limitations.',['analysis']),
                ('review','Review sources and claims','Check whether each important conclusion is supported.',['synthesis'])]),
            template('creative','Creative artifact',[
                ('brief','Creative brief','Specify audience, medium, constraints and acceptance criteria.',[]),
                ('concept','Concept and composition','Develop a coherent visual direction.',['brief']),
                ('prototype','Prototype','Create the actual artifact and compare against criteria.',['concept']),
                ('review','Review and refine','Inspect visual and functional quality and resolve defects.',['prototype']),
                ('delivery','Delivery','Provide final artifact and clear usage instructions.',['review'])])]
    return [
        template('development','Разработка и приёмка',[
            ('audit','Аудит исходников','Сопоставить требования, текущее поведение и ограничения. Зафиксировать доказательства.',[]),
            ('design','Проектирование','Выбрать совместимую архитектуру и критерии приёмки.',['audit']),
            ('build','Реализация','Интегрировать изменения в настоящий проект, сохранив существующее поведение.',['design']),
            ('test','Проверка и ревью','Запустить доступные регрессии; сообщить об ошибках и пропусках.',['build']),
            ('docs','Документация','Описать использование, изменения и ограничения.',['build']),
            ('accept','Человеческая приёмка','Изучить доказательства и результат; принять только после явной проверки.',['test','docs'])]),
        template('research','Исследование и синтез',[
            ('question','Вопрос исследования','Определить область, критерии и предположения.',[]),
            ('sources','Сбор доказательств','Найти подходящие источники и зафиксировать происхождение сведений.',['question']),
            ('analysis','Сопоставление','Разделить подтверждённые факты, противоречия и неизвестное.',['sources']),
            ('synthesis','Синтез','Подготовить аргументированные выводы с ограничениями.',['analysis']),
            ('review','Проверка источников','Проверить поддержку каждого существенного вывода.',['synthesis'])]),
        template('creative','Творческий артефакт',[
            ('brief','Творческое задание','Определить аудиторию, формат, ограничения и критерии приёмки.',[]),
            ('concept','Концепция и композиция','Разработать целостное художественное направление.',['brief']),
            ('prototype','Прототип','Создать артефакт и сопоставить с критериями.',['concept']),
            ('review','Проверка и совершенствование','Оценить визуальное и функциональное качество; устранить недостатки.',['prototype']),
            ('delivery','Передача результата','Подготовить готовый артефакт и инструкции по использованию.',['review'])])]
