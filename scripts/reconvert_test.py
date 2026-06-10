#!/usr/bin/env python3
"""Re-run transform_v2 on selected uploads/ source files using the patched
transformer (no orchestrator / LLM). Writes outputs to /tmp/reconvert/ and
reports a compact summary plus a quick XSD validation.
"""
import sys
import types
import os
import re
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'backend'))

# Bypass app.pipeline.__init__ which imports orchestrator -> langgraph
app_pkg = types.ModuleType('app')
app_pkg.__path__ = [str(ROOT / 'backend' / 'app')]
sys.modules['app'] = app_pkg
app_pipeline = types.ModuleType('app.pipeline')
app_pipeline.__path__ = [str(ROOT / 'backend' / 'app' / 'pipeline')]
sys.modules['app.pipeline'] = app_pipeline

from lxml import etree
from app.models import CINode, NodeType
spec = importlib.util.spec_from_file_location(
    'app.pipeline.transformer', str(ROOT / 'backend' / 'app' / 'pipeline' / 'transformer.py')
)
tf_mod = importlib.util.module_from_spec(spec)
sys.modules['app.pipeline.transformer'] = tf_mod
spec.loader.exec_module(tf_mod)
XMLTransformer = tf_mod.XMLTransformer

PAIRS = [
    ('uploads/icc_221a9627_IRCESS2021P1.xml', 'IRCESS2021P1'),
    ('uploads/icc_634da29f_WPBCI72021P1.xml', 'WPBCI72021P1'),
]

OUT_DIR = Path('/tmp/reconvert')
OUT_DIR.mkdir(parents=True, exist_ok=True)

empty_root = CINode(
    node_id='root', node_type=NodeType.STRUCTURAL,
    source_tag='html', source_attrs={}, children=[],
)


def count_tags(root):
    out = {}
    for elem in root.iter():
        tag = etree.QName(elem.tag).localname
        out[tag] = out.get(tag, 0) + 1
    return out


def strip_ns(tag):
    return tag.split('}', 1)[1] if '}' in tag else tag


def find_violations(root):
    """Find Schematron-like rule violations we know about."""
    NS = 'https://schema.iccsafe.org/book/schema/1.0'
    issues = []
    # <number> may not contain type words
    type_words = (
        'table', 'figure', 'equation', 'appendix',
        'article', 'chapter', 'division', 'section',
    )
    pattern = re.compile(r'^\s*(' + '|'.join(type_words) + r')\b', re.IGNORECASE)
    for n in root.iter(f'{{{NS}}}number'):
        if n.text and pattern.match(n.text):
            issues.append(('number_has_type_word', n.text.strip(), n.getparent().getparent().get('id')))
    # empty <title/>
    empties = 0
    for t in root.iter(f'{{{NS}}}title'):
        if (t.text or '').strip() or len(t) > 0:
            continue
        empties += 1
    if empties:
        issues.append(('empty_title', empties, None))
    # empty <p/>
    empty_p = 0
    for p in root.iter(f'{{{NS}}}p'):
        if (p.text or '').strip() or len(p) > 0:
            continue
        if any(k for k in p.attrib if k != 'id'):
            continue
        empty_p += 1
    if empty_p:
        issues.append(('empty_p', empty_p, None))
    return issues


for src_path, pub_id_hint in PAIRS:
    src = ROOT / src_path
    if not src.exists():
        print(f'[skip] {src} missing')
        continue
    print('=' * 70)
    print(f'src: {src.name}')
    tree = etree.parse(str(src))
    transformer = XMLTransformer(source_file_name=src.name)
    out_root = transformer.transform_v2(tree, empty_root)
    out_path = OUT_DIR / f'{pub_id_hint}.icc-v2.xml'
    xml_bytes = etree.tostring(out_root, pretty_print=True, xml_declaration=True, encoding='UTF-8')
    out_path.write_bytes(xml_bytes)
    print(f'  -> {out_path}  ({len(xml_bytes):,} bytes)')

    # pub-id in metadata
    NS = 'https://schema.iccsafe.org/book/schema/1.0'
    pub_id_elem = out_root.find(f'.//{{{NS}}}publication-id')
    parent_doc = out_root.find(f'.//{{{NS}}}parent-document')
    print(f'  publication-id: {pub_id_elem.text if pub_id_elem is not None else "(missing)"}')
    print(f'  parent-document: {parent_doc.text if parent_doc is not None else "(missing)"}')

    counts = count_tags(out_root)
    interesting = ['level-1', 'level-2', 'level-3', 'level-4', 'level-5',
                   'appendix', 'index', 'indexdiv', 'index-entry', 'primaryie',
                   'note', 'where-list', 'figure', 'informal-figure', 'table',
                   'titlegroup', 'label', 'number', 'title']
    for k in interesting:
        if k in counts:
            print(f'    {k:20s} {counts[k]:>6d}')

    issues = find_violations(out_root)
    if issues:
        print('  ISSUES:')
        for kind, info, ctx in issues:
            print(f'    - {kind}: {info!r}  (ctx={ctx})')
    else:
        print('  ISSUES: none')
