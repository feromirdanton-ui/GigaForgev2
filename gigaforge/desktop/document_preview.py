"""Bounded, opt-in text extraction for documents, not a document renderer.

The parent passes bytes to a short-lived isolated Python worker. Neither a
workspace path nor a URL is passed to the parser. No macros, PDF actions,
embedded files, external relationships, or OCR are executed.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

DOCUMENT_LIMIT = 4 * 1024 * 1024
XML_LIMIT = 2 * 1024 * 1024
OUTPUT_LIMIT = 64 * 1024
PDF_PAGES = 3
TIMEOUT = 6
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def _clip(text):
    raw = text.encode('utf-8', errors='replace')
    return raw[:OUTPUT_LIMIT].decode('utf-8', errors='ignore'), len(raw) > OUTPUT_LIMIT


def _docx(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = [i for i in archive.infolist() if i.filename == 'word/document.xml']
        if len(members) != 1 or members[0].file_size > XML_LIMIT:
            raise ValueError('Missing, duplicate or oversized DOCX document.xml')
        with archive.open(members[0]) as member:
            xml = member.read(XML_LIMIT + 1)
    if len(xml) > XML_LIMIT:
        raise ValueError('DOCX XML exceeds limit')
    # Decode first: do not let an alternate XML encoding bypass the DTD check.
    source = xml.decode('utf-8-sig')
    if '<!doctype' in source.casefold() or '<!entity' in source.casefold():
        raise ValueError('DTD and entity declarations are not supported')
    body = ET.fromstring(source).find(W+'body')
    if body is None:
        raise ValueError('Missing Word document body')
    paragraphs = []
    for paragraph in body.iter(W+'p'):
        pieces = []
        for node in paragraph.iter():
            if node.tag == W+'t': pieces.append(node.text or '')
            elif node.tag == W+'tab': pieces.append('\t')
            elif node.tag in (W+'br',W+'cr'): pieces.append('\n')
        paragraphs.append(''.join(pieces))
    text, truncated = _clip('\n'.join(paragraphs))
    return {'kind':'text','text':text,'truncated':truncated,'documentFormat':'DOCX',
            'previewNote':'Body text only; tables are linearized. Layout, images, headers and annotations are not rendered.'}


def _pdf(raw):
    try:
        from pypdf import PdfReader
    except ImportError:
        return {'kind':'metadata','reason':'PDF text extraction requires pypdf. Install gigaforge[documents].'}
    if not raw.startswith(b'%PDF-'):
        raise ValueError('Invalid PDF header')
    reader = PdfReader(io.BytesIO(raw), strict=False)
    if reader.is_encrypted:
        return {'kind':'metadata','reason':'Encrypted PDF: text preview unavailable'}
    total = len(reader.pages)
    count = min(PDF_PAGES, total)
    chunks = []
    for i in range(count):
        text = reader.pages[i].extract_text() or ''
        chunks.append(f'— Page {i+1} —\n'+(text.strip() or '[No extractable text on this page]'))
    text, truncated = _clip('\n\n'.join(chunks))
    return {'kind':'text','text':text,'truncated':truncated or total>count,'documentFormat':'PDF',
            'pagesTotal':total,'pagesShown':count,'previewNote':f'Text layer: {count} of {total} pages. No OCR or page rendering.'}


def extract_document(raw, suffix):
    if suffix not in ('docx','pdf') or len(raw)>DOCUMENT_LIMIT:
        raise ValueError('Unsupported or oversized document')
    # Use a fixed script path and isolated Python mode, never the project cwd
    # or untrusted module search path. Worker only receives bounded bytes.
    try:
        proc = subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),suffix],
                              input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=TIMEOUT,check=False,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.TimeoutExpired:
        return {'kind':'metadata','reason':'Document extraction timed out'}
    except OSError as exc:
        return {'kind':'metadata','reason':'Document worker unavailable: '+type(exc).__name__}
    if proc.returncode != 0 or len(proc.stdout)>6*OUTPUT_LIMIT+4096:
        return {'kind':'metadata','reason':'Document extraction failed or resource limit reached'}
    try:
        result=json.loads(proc.stdout)
        if not isinstance(result,dict) or result.get('kind') not in ('text','metadata'):
            raise ValueError('Invalid worker output')
        return result
    except (ValueError,UnicodeError):
        return {'kind':'metadata','reason':'Invalid document worker output'}


def _worker(suffix):
    if os.name != 'nt':
        try:
            import resource
            # Bound resource usage where supported. This is not a security sandbox.
            limit=512*1024*1024
            resource.setrlimit(resource.RLIMIT_AS,(limit,limit))
            resource.setrlimit(resource.RLIMIT_CPU,(4,4))
        except (ImportError,OSError,ValueError):
            pass
    try:
        raw=sys.stdin.buffer.read(DOCUMENT_LIMIT+1)
        if len(raw)>DOCUMENT_LIMIT: raise ValueError('Document exceeds byte limit')
        if suffix=='docx': result=_docx(raw)
        elif suffix=='pdf': result=_pdf(raw)
        else: raise ValueError('Unsupported document format')
    except (Exception,MemoryError) as exc:
        result={'kind':'metadata','reason':'Document preview unavailable: '+type(exc).__name__}
    sys.stdout.buffer.write(json.dumps(result,ensure_ascii=False).encode('utf-8'))


if __name__=='__main__':
    _worker(sys.argv[1] if len(sys.argv)>1 else '')
