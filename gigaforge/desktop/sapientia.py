"""SAPIENTIA: explicit, bounded local discovery and evidence timeline.

Lexical discovery, not embeddings or a model. No persistent content index, no
network access, no execution. Results are snapshots, not authoritative live text.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import heapq
import unicodedata

from .synapse_context import project_attachment
from gigaforge.workspace_paths import sample_regular_text, is_sensitive_workspace_path

SUFFIXES = {'.'+x for x in 'txt md markdown rst py pyw js mjs cjs ts jsx tsx qml json jsonl yaml yml toml ini cfg css scss html htm xml csv tsv glsl frag vert c cpp h hpp rs go java sh bat ps1 sql diff patch'.split()}
MAX_BYTES = 12 * 1024 * 1024
MAX_FILE = 256 * 1024
MAX_FILES = 400
MAX_RESULTS = 60
EXCLUDED = {'.git','.gigaforge','.venv','venv','node_modules','__pycache__','build','dist','.pytest_cache','.mypy_cache','.ruff_cache','.tox'}


def normalize(value):
    return unicodedata.normalize('NFKC', value).casefold().replace('ё','е')


def terms_for(query):
    if not isinstance(query,str) or len(query)>160 or any(ord(c)<32 for c in query):
        raise ValueError('Search query must be plain text, at most 160 characters')
    terms = list(dict.fromkeys(re.findall(r'[^\W_]+', normalize(query), re.UNICODE)))
    if not terms or len(terms)>12 or not any(len(t)>=2 for t in terms):
        raise ValueError('Enter 1–12 words, at least one with two characters')
    return terms


def discover(root, files, query, path_filter='', *, current='', cancelled=lambda:False):
    root = Path(root).resolve(strict=True)
    terms = terms_for(query)
    if not isinstance(path_filter,str) or len(path_filter)>160 or any(ord(c)<32 for c in path_filter):
        raise ValueError('Invalid path filter')
    path_filter = normalize(path_filter.strip())
    candidates = set()
    for row in files[:1200]:
        p = row.get('path') if isinstance(row,dict) and not row.get('is_directory') else None
        if (not isinstance(p,str) or len(p)>512 or ':' in p or '\\' in p or
                any(x.casefold() in EXCLUDED or x in {'','.','..'} or x.startswith(('.pytest-run-','.tmp-pytest-')) for x in p.split('/')) or
                is_sensitive_workspace_path(p) or Path(p).suffix.lower() not in SUFFIXES or
                path_filter not in normalize(p)):
            continue
        candidates.add(p)
    paths = sorted(candidates,key=lambda p:(-sum(t in normalize(p) for t in terms),p!=current,normalize(p),p))
    rows = []; scanned=skipped=attempted=bytes_read=0; limited=False; total=0
    phrase=' '.join(terms)
    exact_patterns=[re.compile(r'(?<!\w)'+re.escape(t)+r'(?!\w)') for t in terms]
    for path in paths:
        if cancelled(): return {'cancelled':True}
        if attempted>=MAX_FILES or bytes_read>=MAX_BYTES:
            limited=True; break
        attempted+=1
        try:
            f=project_attachment(root,path)
            size=f.stat().st_size
            if size>MAX_FILE: skipped+=1; continue
            remaining=MAX_BYTES-bytes_read
            if size>remaining: limited=True; skipped+=1; continue
            # Charge the maximum possible read even if decoding fails; failed/racing
            # reads cannot bypass the overall work budget.
            limit=min(MAX_FILE,remaining,size)
            bytes_read+=limit
            raw,_=sample_regular_text(root,path,limit,suffixes=SUFFIXES)
            if b'\x00' in raw: skipped+=1; continue
            text=raw.decode('utf-8-sig').replace('\r\n','\n').replace('\r','\n')
        except (OSError,ValueError,UnicodeError):
            skipped+=1; continue
        scanned+=1
        hits=[]; path_matches=sum(t in normalize(path) for t in terms)
        for number,line in enumerate(text.split('\n'),1):
            if number%256==0 and cancelled(): return {'cancelled':True}
            norm=normalize(line)
            if not all(t in norm for t in terms): continue
            exact=sum(bool(pattern.search(norm)) for pattern in exact_patterns)
            score=20*len(terms)+8*exact+12*(phrase in norm)+3*path_matches+2*(path==current)
            total+=1
            # Only retain the best three lines per file, rather than allocate a
            # dictionary and snippet for every hit in dense generated sources.
            priority=(score,-number)
            if len(hits)==3 and priority<=hits[0][:2]: continue
            # Preserve the source line, not a model-generated summary. For long
            # lines use a bounded original-text window around the first match.
            start=0
            if len(line)>320:
                # Normalization can change offsets; prefix mapping is exact for
                # common text and the full source line remains reachable by number.
                start=max(0,min(len(line)-320,norm.find(terms[0])-80))
            snippet=('…' if start else '')+line[start:start+320]+('…' if start+320<len(line) else '')
            hit={'path':path,'line':number,'text':snippet,'score':score,'exact':exact,'phrase':phrase in norm,'pathMatches':path_matches}
            entry=(*priority,hit)
            if len(hits)<3: heapq.heappush(hits,entry)
            else: heapq.heapreplace(hits,entry)
        rows.extend(entry[2] for entry in hits)
    rows.sort(key=lambda r:(-r['score'],normalize(r['path']),r['path'],r['line']))
    return {'query':query,'terms':terms,'rows':rows[:MAX_RESULTS],'totalMatches':total,'candidates':len(paths),'attempted':attempted,'scanned':scanned,'skipped':skipped,'bytes':bytes_read,'limited':limited,'resultLimited':total>min(MAX_RESULTS,len(rows)),'scope':'visible-file-index'}


def timeline(board, sessions, execution):
    """Projection of surviving dated records. Not an immutable audit log."""
    events=[]; invalid=0
    def add(kind, row, date, target, ident, title, detail=''):
        nonlocal invalid
        if not date: return
        try:
            stamp=datetime.fromisoformat(date.replace('Z','+00:00'))
            if stamp.tzinfo is None: raise ValueError('timezone missing')
            stamp=stamp.astimezone(timezone.utc).isoformat(timespec='seconds')
        except (AttributeError,TypeError,ValueError,OverflowError): invalid+=1; return
        if not isinstance(ident,str) or not ident or not isinstance(title,str): invalid+=1; return
        events.append({'kind':kind,'time':stamp,'target':target,'id':ident,'title':title[:160],'detail':str(detail)[:160]})
    if board is not None:
        for r in board['tasks']: add('mission',r,r.get('created'),'mission',r['id'],r['title'])
        for r in board['decisions']: add('decision',r,r.get('created'),'mission',r['task'],r['title'])
        for r in board['artifacts']: add('artifact',r,r.get('created'),'file',r['path'],r['path'])
    if sessions is not None:
        for r in sessions: add('session',r,r.get('created'),'session',r['id'],r['title'],r['kind'])
    if execution.get('ok'):
        for r in execution.get('runs',[]):
            for kind,date,detail in [('run_record',r.get('created'),''),('run_end',r.get('finished'),r.get('state','')),('review',r.get('reviewed'),r.get('review',''))]:
                add(kind,r,date,'run',r.get('id'),r.get('title'),detail)
        for r in execution.get('baselines',[]): add('baseline',r,r.get('created'),'file',r.get('path'),r.get('path'))
    events.sort(key=lambda r:(r['time'],r['kind'],r['id']),reverse=True)
    return {'rows':events[:100],'total':len(events),'invalid':invalid,'partial':board is None or sessions is None or not execution.get('ok') or bool(execution.get('warning'))}
