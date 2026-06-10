"""
Unit tests for XMLEnricher (Stage 5 — rule-based structural enrichment).

Each test builds a minimal ICC XML 2.0 tree, runs the enricher, and asserts
the expected structural change. Tests are grouped by enrichment rule.
"""

import pytest
from lxml import etree

from app.pipeline.enricher import (
    EnrichmentReport,
    EnricherError,
    XMLEnricher,
    enrich_xml,
    _local,
    _is_where_paragraph,
)

NS = "https://schema.iccsafe.org/book/schema/1.0"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _el(tag: str, attrib: dict = None, text: str = None) -> etree._Element:
    """Create an element in the ICC namespace."""
    elem = etree.Element(f"{{{NS}}}{tag}", attrib=attrib or {})
    if text:
        elem.text = text
    return elem


def _sub(parent: etree._Element, tag: str, attrib: dict = None, text: str = None) -> etree._Element:
    child = etree.SubElement(parent, f"{{{NS}}}{tag}", attrib=attrib or {})
    if text:
        child.text = text
    return child


def _make_publication() -> etree._Element:
    """Return a bare <publication> root element."""
    return _el("publication")


# ---------------------------------------------------------------------------
# Helper assertions
# ---------------------------------------------------------------------------

def _find(elem: etree._Element, local_tag: str):
    """Return all children of elem whose local name matches local_tag."""
    return [c for c in elem if _local(c.tag) == local_tag]


def _find_all(root: etree._Element, local_tag: str):
    """Return all descendants whose local name matches local_tag."""
    return [e for e in root.iter() if _local(e.tag) == local_tag]


# ---------------------------------------------------------------------------
# Rule 1: Missing <body>
# ---------------------------------------------------------------------------

class TestMissingBody:

    def test_wraps_stray_children_in_body(self):
        """level-2 with a titlegroup and a stray <p> gets a <body> wrapper."""
        root = _make_publication()
        level2 = _sub(root, "level-2", {"id": "sec1"})
        _sub(level2, "titlegroup")
        _sub(level2, "p", text="Content here")

        enricher = XMLEnricher()
        enricher.enrich(root)

        children_tags = [_local(c.tag) for c in level2]
        assert "body" in children_tags, "Expected <body> to be created"
        body = next(c for c in level2 if _local(c.tag) == "body")
        body_children = [_local(c.tag) for c in body]
        assert "p" in body_children, "Stray <p> should be inside <body>"
        assert "titlegroup" not in body_children, "<titlegroup> must stay outside <body>"

    def test_body_inserted_after_titlegroup(self):
        """<body> must come right after <titlegroup>, not before it."""
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "ch1", "role": "chapter"})
        _sub(level1, "titlegroup")
        _sub(level1, "p", text="Intro text")

        XMLEnricher().enrich(root)

        tags = [_local(c.tag) for c in level1]
        assert tags.index("body") == tags.index("titlegroup") + 1

    def test_no_body_added_when_already_present(self):
        """If a <body> already exists, do not add another one."""
        root = _make_publication()
        level2 = _sub(root, "level-2", {"id": "sec2"})
        _sub(level2, "titlegroup")
        body = _sub(level2, "body")
        _sub(body, "p", text="Already inside body")

        XMLEnricher().enrich(root)

        bodies = _find(level2, "body")
        assert len(bodies) == 1, "Must not create a duplicate <body>"

    def test_no_body_added_to_empty_level(self):
        """A level element with no children at all should not get a <body>."""
        root = _make_publication()
        level3 = _sub(root, "level-3", {"id": "empty"})

        XMLEnricher().enrich(root)

        assert _find(level3, "body") == [], "Empty level should not get a <body>"

    def test_multiple_stray_children_all_moved(self):
        """All stray children (not just the first) should end up inside <body>."""
        root = _make_publication()
        level2 = _sub(root, "level-2", {"id": "multi"})
        _sub(level2, "titlegroup")
        for i in range(3):
            _sub(level2, "p", text=f"Para {i}")

        XMLEnricher().enrich(root)

        body = next(c for c in level2 if _local(c.tag) == "body")
        assert len(list(body)) == 3, "All 3 stray <p> elements should be in <body>"

    def test_report_records_fix(self):
        """EnrichmentReport must record the missing-body fix."""
        root = _make_publication()
        level2 = _sub(root, "level-2", {"id": "rep"})
        _sub(level2, "titlegroup")
        _sub(level2, "p", text="Content")

        enricher = XMLEnricher()
        _, report = enricher.enrich(root)

        assert report.total_fixes >= 1
        assert "missing_body" in report.by_rule()

    def test_appendix_also_fixed(self):
        """<appendix> elements follow the same body rule as level-N."""
        root = _make_publication()
        appendix = _sub(root, "appendix", {"id": "appA"})
        _sub(appendix, "titlegroup")
        _sub(appendix, "p", text="Appendix content")

        XMLEnricher().enrich(root)

        assert _find(appendix, "body"), "<appendix> should get a <body>"


# ---------------------------------------------------------------------------
# Rule 2: Nested <titlegroup>
# ---------------------------------------------------------------------------

class TestNestedTitlegroup:

    def test_inner_titlegroup_flattened(self):
        """Children of an inner <titlegroup> are lifted into the outer one."""
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "ch1"})
        outer_tg = _sub(level1, "titlegroup")
        _sub(outer_tg, "label", text="CHAPTER")
        inner_tg = _sub(outer_tg, "titlegroup")
        _sub(inner_tg, "number", text="8")
        _sub(inner_tg, "title", text="INTERIOR FINISHES")

        XMLEnricher().enrich(root)

        # No nested titlegroup should remain
        nested = outer_tg.findall(f"{{{NS}}}titlegroup")
        assert nested == [], "Inner <titlegroup> should be removed"

        # All children should now be direct children of outer_tg
        tags = [_local(c.tag) for c in outer_tg]
        assert "label" in tags
        assert "number" in tags
        assert "title" in tags

    def test_deeply_nested_titlegroup_flattened(self):
        """Multi-level nesting (tg inside tg inside tg) is fully resolved."""
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "deep"})
        outer = _sub(level1, "titlegroup")
        mid = _sub(outer, "titlegroup")
        _sub(mid, "titlegroup")  # three levels deep

        XMLEnricher().enrich(root)

        # iter() includes `outer` itself — only check descendants
        remaining = [e for e in outer.iter(f"{{{NS}}}titlegroup") if e is not outer]
        assert remaining == [], "All nested titlegroups should be eliminated"

    def test_no_fix_when_not_nested(self):
        """A normal titlegroup structure must not be modified."""
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "ok"})
        tg = _sub(level1, "titlegroup")
        _sub(tg, "number", text="1")
        _sub(tg, "title", text="Test")

        enricher = XMLEnricher()
        _, report = enricher.enrich(root)

        assert "nested_titlegroup" not in report.by_rule()

    def test_report_records_fix(self):
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "ntg"})
        outer_tg = _sub(level1, "titlegroup")
        inner_tg = _sub(outer_tg, "titlegroup")
        _sub(inner_tg, "title", text="Lost title")

        _, report = XMLEnricher().enrich(root)

        assert "nested_titlegroup" in report.by_rule()


# ---------------------------------------------------------------------------
# Rule 3: Correlated numbers
# ---------------------------------------------------------------------------

class TestCorrelatedNumbers:

    def test_parenthesis_pattern_split(self):
        """'802.1 (E802.1)' → <number>802.1</number><correlated-number>E802.1</correlated-number>"""
        root = _make_publication()
        level2 = _sub(root, "level-2", {"id": "sec"})
        tg = _sub(level2, "titlegroup")
        num = _sub(tg, "number", text="802.1 (E802.1)")
        _sub(tg, "title", text="Some Section")

        XMLEnricher().enrich(root)

        assert num.text == "802.1", "Primary number should be updated"
        corr_elems = tg.findall(f"{{{NS}}}correlated-number")
        assert len(corr_elems) == 1, "Exactly one <correlated-number> should be inserted"
        assert corr_elems[0].text == "E802.1"

    def test_bracket_pattern_split(self):
        """'802.1 [E802.1]' also matches."""
        root = _make_publication()
        tg = _sub(root, "titlegroup")
        num = _sub(tg, "number", text="101.1 [E101.1]")
        _sub(tg, "title", text="Section")

        XMLEnricher().enrich(root)

        assert num.text == "101.1"
        corr = tg.findall(f"{{{NS}}}correlated-number")
        assert corr[0].text == "E101.1"

    def test_correlated_inserted_after_number(self):
        """<correlated-number> must immediately follow <number> in the titlegroup."""
        root = _make_publication()
        tg = _sub(root, "titlegroup")
        _sub(tg, "number", text="5.1 (E5.1)")
        _sub(tg, "title", text="T")

        XMLEnricher().enrich(root)

        tags = [_local(c.tag) for c in tg]
        assert tags.index("correlated-number") == tags.index("number") + 1

    def test_plain_number_not_split(self):
        """A plain section number like '802.1' must not be modified."""
        root = _make_publication()
        tg = _sub(root, "titlegroup")
        num = _sub(tg, "number", text="802.1")

        _, report = XMLEnricher().enrich(root)

        assert num.text == "802.1"
        assert "correlated_number" not in report.by_rule()

    def test_empty_number_skipped(self):
        """An empty <number> element must not cause errors."""
        root = _make_publication()
        tg = _sub(root, "titlegroup")
        _sub(tg, "number", text="")

        XMLEnricher().enrich(root)  # should not raise

    def test_report_records_fix(self):
        root = _make_publication()
        tg = _sub(root, "titlegroup")
        _sub(tg, "number", text="3.4 (E3.4)")

        _, report = XMLEnricher().enrich(root)

        assert "correlated_number" in report.by_rule()
        assert report.by_rule()["correlated_number"] == 1


# ---------------------------------------------------------------------------
# Rule 4: Where-list conversion
# ---------------------------------------------------------------------------

class TestWhereLists:

    def _make_ul(self, parent: etree._Element, type_attr: str = "none") -> etree._Element:
        ul = _sub(parent, "ul", {"type": type_attr})
        for label_text, def_text in [("A", "= first term"), ("B", "= second term")]:
            li = _sub(ul, "li")
            _sub(li, "p", text=f"{label_text} {def_text}")
        return ul

    def test_flagged_ul_converted(self):
        """<ul type='where'> is converted to <where-list>."""
        root = _make_publication()
        body = _sub(root, "body")
        ul = self._make_ul(body, type_attr="where")

        XMLEnricher().enrich(root)

        where_lists = _find_all(root, "where-list")
        assert len(where_lists) == 1, "Expected one <where-list>"
        ul_remaining = _find_all(root, "ul")
        assert ul_remaining == [], "<ul> should be removed"

    def test_where_list_items_created(self):
        """<li> children become <where-list-item> elements."""
        root = _make_publication()
        body = _sub(root, "body")
        ul = _sub(body, "ul", {"type": "where"})
        li1 = _sub(ul, "li")
        _sub(li1, "p", text="A = term one")
        li2 = _sub(ul, "li")
        _sub(li2, "p", text="B = term two")

        XMLEnricher().enrich(root)

        wl = _find_all(root, "where-list")[0]
        items = [c for c in wl if _local(c.tag) == "where-list-item"]
        assert len(items) == 2

    def test_non_where_ul_not_converted(self):
        """A <ul type='none'> must not be converted."""
        root = _make_publication()
        body = _sub(root, "body")
        self._make_ul(body, type_attr="none")

        _, report = XMLEnricher().enrich(root)

        assert "where_list" not in report.by_rule()
        assert _find_all(root, "ul"), "<ul> should still be present"

    def test_paragraph_followed_by_ul_converted(self):
        """<p>where:</p> immediately followed by <ul> is converted."""
        root = _make_publication()
        body = _sub(root, "body")
        p = _sub(body, "p", text="where:")
        ul = _sub(body, "ul", {"type": "none"})
        li = _sub(ul, "li")
        _sub(li, "p", text="A = something")

        XMLEnricher().enrich(root)

        where_lists = _find_all(root, "where-list")
        assert len(where_lists) == 1, "Should have converted 'where:' paragraph + list"
        # The original "where:" <p> should be removed
        remaining_p = [c for c in body if _local(c.tag) == "p"]
        assert remaining_p == [], "The 'where:' paragraph should be removed"

    def test_where_paragraph_case_insensitive(self):
        """'WHERE:' and 'Where:' also trigger the conversion."""
        root = _make_publication()
        body = _sub(root, "body")
        _sub(body, "p", text="WHERE:")
        ul = _sub(body, "ul", {"type": "none"})
        _sub(ul, "li")

        XMLEnricher().enrich(root)

        assert _find_all(root, "where-list"), "Case-insensitive 'where:' should match"

    def test_paragraph_without_following_list_not_converted(self):
        """A 'where:' paragraph NOT followed by a list is left alone."""
        root = _make_publication()
        body = _sub(root, "body")
        _sub(body, "p", text="where: x = y")
        _sub(body, "p", text="next paragraph")

        _, report = XMLEnricher().enrich(root)

        # where-list rule fires only when followed by a list
        where_from_para = [
            f for f in report.fixes_applied
            if f.rule == "where_list" and "paragraph" in f.description
        ]
        assert where_from_para == [], "Should not convert 'where:' paragraph not followed by a list"

    def test_report_records_fix(self):
        root = _make_publication()
        body = _sub(root, "body")
        ul = _sub(body, "ul", {"type": "where"})
        _sub(ul, "li")

        _, report = XMLEnricher().enrich(root)

        assert "where_list" in report.by_rule()


# ---------------------------------------------------------------------------
# EnrichmentReport
# ---------------------------------------------------------------------------

class TestEnrichmentReport:

    def test_by_rule_counts_correctly(self):
        report = EnrichmentReport()
        from app.pipeline.enricher import EnrichmentFix
        report.fixes_applied = [
            EnrichmentFix("missing_body", "level-2", "a", ""),
            EnrichmentFix("missing_body", "level-3", "b", ""),
            EnrichmentFix("correlated_number", "number", "c", ""),
        ]
        counts = report.by_rule()
        assert counts["missing_body"] == 2
        assert counts["correlated_number"] == 1

    def test_to_dict_keys(self):
        _, report = XMLEnricher().enrich(_make_publication())
        d = report.to_dict()
        assert "total_fixes" in d
        assert "fixes_by_rule" in d
        assert "flags_for_review" in d

    def test_zero_fixes_on_clean_tree(self):
        """A valid, well-formed tree should produce zero fixes."""
        root = _make_publication()
        level1 = _sub(root, "level-1", {"id": "ch1", "role": "chapter"})
        tg = _sub(level1, "titlegroup")
        _sub(tg, "number", text="1")
        _sub(tg, "title", text="General")
        body = _sub(level1, "body")
        _sub(body, "p", text="Content")

        _, report = XMLEnricher().enrich(root)
        assert report.total_fixes == 0


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------

class TestEnrichXmlConvenience:

    def test_returns_same_root(self):
        root = _make_publication()
        returned_root, report = enrich_xml(root)
        assert returned_root is root

    def test_returns_report(self):
        root = _make_publication()
        _, report = enrich_xml(root)
        assert isinstance(report, EnrichmentReport)


# ---------------------------------------------------------------------------
# Helper function tests
# ---------------------------------------------------------------------------

class TestHelpers:

    def test_local_strips_namespace(self):
        assert _local(f"{{{NS}}}level-1") == "level-1"
        assert _local("plain") == "plain"
        assert _local("") == ""

    def test_is_where_paragraph_true(self):
        p = _el("p", text="where:")
        assert _is_where_paragraph(p) is True

    def test_is_where_paragraph_case_insensitive(self):
        p = _el("p", text="WHERE:")
        assert _is_where_paragraph(p) is True

    def test_is_where_paragraph_false(self):
        p = _el("p", text="This is not a where paragraph")
        assert _is_where_paragraph(p) is False

    def test_is_where_paragraph_empty(self):
        p = _el("p")
        assert _is_where_paragraph(p) is False
