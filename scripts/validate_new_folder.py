#!/usr/bin/env python3
"""
Validate new_folder/*.xml against ICC XSD + Schematron and do content-preservation
checks vs originals. Run from workspace root.
"""
import sys, os, re, glob, tempfile, shutil
from pathlib import Path
from collections import Counter
from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_CLIENT = ROOT / "schema-client"
XSD_PATH      = SCHEMA_CLIENT / "icc-schema.xsd"
LOCAL_XML_XSD = SCHEMA_CLIENT / "validation" / "xml.xsd"
SCH_PATH      = SCHEMA_CLIENT / "validation" / "schematron.sch"
ISO_DIR       = SCHEMA_CLIENT / "validation" / "schematron-xslt"

def load_xsd():
    """Patch the icc-schema.xsd so xml.xsd is loaded locally instead of via http."""
    tmpdir = Path(tempfile.mkdtemp(prefix="xsd_"))
    # Copy mathml dir + local xml.xsd
    shutil.copytree(SCHEMA_CLIENT / "mathml3.0", tmpdir / "mathml3.0")
    shutil.copy(LOCAL_XML_XSD, tmpdir / "xml.xsd")
    src = XSD_PATH.read_text(encoding="utf-8")
    src = src.replace(
        'schemaLocation="http://www.w3.org/2001/xml.xsd"',
        'schemaLocation="xml.xsd"',
    )
    (tmpdir / "icc-schema.xsd").write_text(src, encoding="utf-8")
    return etree.XMLSchema(etree.parse(str(tmpdir / "icc-schema.xsd")))

def compile_schematron():
    from saxonche import PySaxonProcessor
    SVRL_NS = "http://purl.oclc.org/dsdl/svrl"
    with PySaxonProcessor(license=False) as proc:
        xslt = proc.new_xslt30_processor()
        e1 = xslt.transform_to_string(source_file=str(SCH_PATH),
                stylesheet_file=str(ISO_DIR / "iso_dsdl_include.xsl"))
        t1 = tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False); t1.write(e1); t1.close()
        e2 = xslt.transform_to_string(source_file=t1.name,
                stylesheet_file=str(ISO_DIR / "iso_abstract_expand.xsl"))
        t2 = tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False); t2.write(e2); t2.close()
        compiled = xslt.transform_to_string(source_file=t2.name,
                stylesheet_file=str(ISO_DIR / "iso_svrl_for_xslt2.xsl"))
        os.unlink(t1.name); os.unlink(t2.name)
    def _fix(v): return re.sub(r'(?<!\{)\{(\d+(?:,\d*)?)\}(?!\})', r'{{\1}}', v)
    tree = etree.fromstring(compiled.encode())
    for tag in (f"{{{SVRL_NS}}}failed-assert", f"{{{SVRL_NS}}}successful-report"):
        for elem in tree.iter(tag):
            tv = elem.get("test")
            if tv: elem.set("test", _fix(tv))
    return etree.tostring(tree, encoding="unicode", xml_declaration=False)

def run_schematron(compiled_xslt, xml_path):
    from saxonche import PySaxonProcessor
    SVRL_NS = "http://purl.oclc.org/dsdl/svrl"
    t = tempfile.NamedTemporaryFile("w", suffix=".xsl", delete=False); t.write(compiled_xslt); t.close()
    try:
        with PySaxonProcessor(license=False) as proc:
            xslt = proc.new_xslt30_processor()
            svrl_str = xslt.transform_to_string(source_file=str(xml_path), stylesheet_file=t.name)
        if not svrl_str: return [], []
        svrl = etree.fromstring(svrl_str.encode())
        fails = [(f.findtext(f"{{{SVRL_NS}}}text", "").strip(), f.get("location","")) for f in svrl.findall(f"{{{SVRL_NS}}}failed-assert")]
        warns = [(f.findtext(f"{{{SVRL_NS}}}text", "").strip(), f.get("location","")) for f in svrl.findall(f"{{{SVRL_NS}}}successful-report")]
        return fails, warns
    finally:
        os.unlink(t.name)

# ---------- Content preservation ----------
WS = re.compile(r"\s+")
def norm(s): return WS.sub(" ", s or "").strip()

def extract_text_signature(xml_path):
    """Extract bag of words + counts of images/refs/isbn for comparison."""
    parser = etree.XMLParser(load_dtd=False, resolve_entities=True, recover=True, no_network=True)
    try:
        tree = etree.parse(str(xml_path), parser)
    except Exception as e:
        return None, str(e)
    root = tree.getroot()

    # Get all text
    text = norm(" ".join(root.itertext()))
    words = re.findall(r"[A-Za-z0-9]+", text)
    word_count = len(words)
    word_bag = Counter(w.lower() for w in words)

    counts = {
        "elements": sum(1 for _ in root.iter()),
        "word_count": word_count,
        "unique_words": len(word_bag),
        "images": 0,
        "img_srcs": [],
        "hrefs": 0,
        "isbns": [],
        "tables": 0,
        "lists": 0,
        "section_ids": set(),
    }
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        # images: v1 <img src=>, v2 <figure>/<image>/<graphic href> etc
        if tag in ("img","image","graphic","inline-graphic"):
            counts["images"] += 1
            src = el.get("src") or el.get("href") or el.get("{http://www.w3.org/1999/xlink}href")
            if src: counts["img_srcs"].append(os.path.basename(src))
        if tag in ("a","url","xref","link"):
            href = el.get("href") or el.get("{http://www.w3.org/1999/xlink}href")
            if href: counts["hrefs"] += 1
        if tag == "table": counts["tables"] += 1
        if tag in ("ol","ul","list"): counts["lists"] += 1
        if el.get("id"): counts["section_ids"].add(el.get("id"))
        # ISBN harvest
        t = (el.text or "")
        for m in re.findall(r"(?:ISBN[:\s-]*)?(\d{3}-\d-\d{6,7}-\d{2}-\d)", t):
            counts["isbns"].append(m)
    counts["isbns"] = sorted(set(counts["isbns"]))
    counts["img_srcs_set"] = sorted(set(counts["img_srcs"]))
    return counts, word_bag

def compare(orig_path, conv_path):
    print(f"\n--- COMPARE ---")
    print(f"  ORIG: {orig_path}")
    print(f"  CONV: {conv_path}")
    oc, ow = extract_text_signature(orig_path)
    cc, cw = extract_text_signature(conv_path)
    if oc is None: print(f"  ORIG parse error: {ow}"); return
    if cc is None: print(f"  CONV parse error: {cw}"); return
    print(f"  Elements:    orig={oc['elements']:>8}  conv={cc['elements']:>8}  diff={cc['elements']-oc['elements']:+}")
    print(f"  Word count:  orig={oc['word_count']:>8}  conv={cc['word_count']:>8}  diff={cc['word_count']-oc['word_count']:+d}  ({100*(cc['word_count']-oc['word_count'])/max(1,oc['word_count']):+.1f}%)")
    print(f"  Unique:      orig={oc['unique_words']:>8}  conv={cc['unique_words']:>8}")
    print(f"  Images:      orig={oc['images']:>8}  conv={cc['images']:>8}")
    print(f"  Image srcs (unique): orig={len(oc['img_srcs_set'])}  conv={len(cc['img_srcs_set'])}")
    miss = sorted(set(oc['img_srcs_set']) - set(cc['img_srcs_set']))
    extra = sorted(set(cc['img_srcs_set']) - set(oc['img_srcs_set']))
    if miss: print(f"    MISSING images ({len(miss)}): {miss[:10]}{' ...' if len(miss)>10 else ''}")
    if extra: print(f"    EXTRA   images ({len(extra)}): {extra[:10]}{' ...' if len(extra)>10 else ''}")
    print(f"  Hrefs:       orig={oc['hrefs']:>8}  conv={cc['hrefs']:>8}")
    print(f"  Tables:      orig={oc['tables']:>8}  conv={cc['tables']:>8}")
    print(f"  Lists:       orig={oc['lists']:>8}  conv={cc['lists']:>8}")
    print(f"  ISBNs orig:  {oc['isbns']}")
    print(f"  ISBNs conv:  {cc['isbns']}")

    # Word-bag diff: top words present in orig but missing in conv
    miss_words = []
    for w, n in ow.most_common():
        if len(w) < 4: continue  # skip short noise
        if cw.get(w, 0) < n * 0.5 and n >= 5:
            miss_words.append((w, n, cw.get(w, 0)))
        if len(miss_words) >= 15: break
    if miss_words:
        print(f"  Top words with >=50% loss (sample):")
        for w, on, cn in miss_words:
            print(f"     '{w}': orig={on} conv={cn}")
    else:
        print(f"  No major word loss detected.")

# ---------- Structural rule checks ----------
NS = {"i": "https://schema.iccsafe.org/book/schema/1.0"}

def structural_checks(path):
    print(f"\n--- STRUCT [{Path(path).name}] ---")
    tree = etree.parse(str(path))
    root = tree.getroot()
    issues = []
    # Rule 1.1
    if root.tag != "{https://schema.iccsafe.org/book/schema/1.0}publication":
        issues.append(f"Root is {root.tag}, expected publication")
    for req in ["id","schema-version","schematron-version"]:
        if not root.get(req): issues.append(f"Missing root attr {req}")
    # Rule 1.2 volume
    volumes = root.findall("i:volume", NS)
    if not volumes: issues.append("No <volume> child")
    for v in volumes:
        if not v.get("id"): issues.append("<volume> missing id")
        # Rule 1.3 metadata first
        children = [etree.QName(c).localname for c in v if isinstance(c.tag, str)]
        if not children or children[0] != "metadata":
            issues.append(f"First child of volume is {children[0] if children else None}, expected metadata")
        # Rule 1.3 metadata order
        md = v.find("i:metadata", NS)
        if md is not None:
            names = [m.get("name") for m in md.findall("i:meta", NS)]
            if not names or names[0] != "schematron-ruleset":
                issues.append(f"metadata first <meta> is {names[0] if names else None}, expected schematron-ruleset")
            required = ["schematron-ruleset","title","edition","parent-document","publication-id","publication-abbrev","year"]
            for r in required:
                if r not in names: issues.append(f"metadata missing meta name='{r}'")
        # Rule 1.4 titlegroup follows metadata
        if len(children) >= 2 and children[1] != "titlegroup":
            issues.append(f"Second child of volume is {children[1]}, expected titlegroup")
        # frontmatter presence (bodymatter/backmatter may or may not be present
        # depending on source; level-1 may sit directly under <volume> per current XSD).
        if v.find("i:frontmatter", NS) is None:
            issues.append("Missing <frontmatter>")
        for sec in ("bodymatter","backmatter"):
            if v.find(f"i:{sec}", NS) is None:
                issues.append(f"(info) No <{sec}> wrapper present")
    # No epub: namespace anywhere
    epub_attrs = root.xpath(".//@*[namespace-uri()='http://www.idpf.org/2007/ops']")
    if epub_attrs: issues.append(f"Found {len(epub_attrs)} epub:* attributes (should be removed)")
    # Section IDs follow PUB_ID_Vo1_... pattern (sample)
    pub_id = root.get("id","")
    bad_ids = []
    for el in root.iter():
        eid = el.get("id")
        if eid and pub_id and not (eid.startswith(pub_id) or eid.startswith(pub_id.split("V")[0])):
            # allow non-prefixed (table cells etc.)
            pass
    # Empty-tag check
    empty_p = 0
    for p in root.iter("{https://schema.iccsafe.org/book/schema/1.0}p"):
        if not (p.text and p.text.strip()) and not list(p) and not (p.tail and p.tail.strip()):
            empty_p += 1
    if empty_p: issues.append(f"{empty_p} empty <p> elements")

    if issues:
        for i in issues: print(f"   ! {i}")
    else:
        print("   No structural issues found.")
    return issues

def main():
    new_dir = ROOT / "new_folder"
    pairs = []
    # known matches
    pairs.append((ROOT/"uploads"/"icc_221a9627_IRCESS2021P1.xml", new_dir/"IRCESS2021P1.icc-v2.xml"))
    pairs.append((ROOT/"uploads"/"icc_634da29f_WPBCI72021P1.xml", new_dir/"WPBCI72021P1.icc-v2.xml"))

    print("\n========== STRUCTURAL & SCHEMA CHECKS ==========")
    for f in sorted(new_dir.glob("*.xml")):
        structural_checks(f)

    print("\n========== XSD VALIDATION ==========")
    try:
        xsd = load_xsd()
        for f in sorted(new_dir.glob("*.xml")):
            doc = etree.parse(str(f))
            ok = xsd.validate(doc)
            errs = list(xsd.error_log)
            print(f"  {'PASS' if ok else 'FAIL'}  {f.name}  ({len(errs)} errors)")
            for e in errs[:8]:
                print(f"     L{e.line}: {e.message[:180]}")
    except Exception as e:
        print(f"  XSD setup failed: {e}")

    print("\n========== SCHEMATRON VALIDATION ==========")
    try:
        compiled = compile_schematron()
        for f in sorted(new_dir.glob("*.xml")):
            fails, warns = run_schematron(compiled, f)
            print(f"  {f.name}: {len(fails)} failures, {len(warns)} warnings")
            # Aggregate top failure messages
            from collections import Counter as C
            top = C(t for t,_ in fails).most_common(8)
            for msg, n in top:
                print(f"     x{n}: {msg[:160]}")
    except Exception as e:
        print(f"  Schematron failed: {e}")

    print("\n========== CONTENT PRESERVATION (orig vs converted) ==========")
    for orig, conv in pairs:
        if not orig.exists():
            print(f"  Missing original: {orig}")
            continue
        compare(orig, conv)

if __name__ == "__main__":
    main()
