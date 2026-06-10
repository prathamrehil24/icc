"""
Unit tests for the post-classification structural validator.

Tests every check in structure_validator.check_classified_tree():
  1. level_gap
  2. missing_legis_section
  3. multi_level_legis_section
  4. misplaced_appendix
  5. misplaced_frontmatter_section

Helper _n() builds minimal CINode objects for test trees without boilerplate.
"""

import pytest
from app.models import CINode, NodeType, TitleInfo
from app.utils.structure_validator import (
    StructureCheckResult,
    StructureIssue,
    check_classified_tree,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _n(
    node_id: str,
    target_element: str = None,
    role: str = None,
    children: list = None,
    title: str = None,
    number: str = None,
) -> CINode:
    """Build a minimal classified CINode for testing."""
    node = CINode(
        node_id=node_id,
        node_type=NodeType.STRUCTURAL,
        source_tag="section",
        source_classes=[],
        target_element=target_element,
        role=role,
    )
    if title or number:
        node.title_info = TitleInfo(title=title, number=number)
    if children:
        for child in children:
            node.add_child(child)
    return node


def _root(*children) -> CINode:
    """Root container node (no target_element — represents the CI tree root)."""
    return _n("root", children=list(children))


def _issue_types(result: StructureCheckResult) -> list:
    return [i.issue_type for i in result.issues]


def _issue_severities(result: StructureCheckResult) -> list:
    return [i.severity for i in result.issues]


# ---------------------------------------------------------------------------
# 1. Clean tree — no issues
# ---------------------------------------------------------------------------

class TestCleanTree:
    def test_typical_icode_chapter(self):
        """Standard I-Code: chapter → legis-section → subsection → sub-subsection."""
        tree = _root(
            _n("ch1", "level-1", "chapter", number="1", title="SCOPE", children=[
                _n("s101", "level-2", "legis-section", number="101", title="General", children=[
                    _n("s1011", "level-3", None, number="101.1", title="Title", children=[
                        _n("s10111", "level-4", None, number="101.1.1", title="Sub"),
                    ]),
                ]),
                _n("s102", "level-2", "legis-section", number="102", title="Scope"),
            ]),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues

    def test_appendix_at_body_level(self):
        """Appendix as sibling of chapters at body level is valid."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
            _n("appA", "appendix", None, title="Appendix A"),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues

    def test_frontmatter_section_before_body(self):
        """Frontmatter section before any chapter is valid."""
        tree = _root(
            _n("pref", "section", None, title="PREFACE"),
            _n("fwd", "section", None, title="Foreword"),
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues

    def test_standards_parts_with_chapter(self):
        """Standards doc: part → chapter → legis-section (level-3) — no gap."""
        tree = _root(
            _n("p1", "level-1", "part", title="PART I", children=[
                _n("ch1", "level-2", "chapter", title="Chapter A", children=[
                    _n("s1", "level-3", "legis-section", number="A1", title="Scope"),
                    _n("s2", "level-3", "legis-section", number="A2", title="Definitions"),
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues

    def test_errata_chapter_no_legis_section_not_required(self):
        """Errata sections (role='errata') are not chapter-typed — no legis-section needed."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
            _n("err", "level-1", "errata", title="Editorial Changes"),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues

    def test_empty_tree(self):
        """Empty root produces no issues."""
        result = check_classified_tree(_root())
        assert not result.has_issues

    def test_non_classified_nodes_ignored(self):
        """Nodes with target_element=None (unclassified) do not trigger checks."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
                _n("para", None, None),  # paragraph, not classified
            ]),
        )
        result = check_classified_tree(tree)
        assert not result.has_issues, result.issues


# ---------------------------------------------------------------------------
# 2. Level gap detection
# ---------------------------------------------------------------------------

class TestLevelGap:
    def test_gap_level1_to_level3(self):
        """level-3 directly under level-1 (skips level-2)."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section", children=[
                    _n("deep", "level-4", None, number="101.1.1"),  # skips level-3
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert len(gap_issues) == 1
        assert gap_issues[0].severity == "error"
        assert gap_issues[0].node_id == "deep"
        assert "level-4" in gap_issues[0].description
        assert "level-2" in gap_issues[0].description

    def test_gap_level1_to_level4(self):
        """level-4 directly under level-1 (gap of 3)."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("deep", "level-4", None, number="101.1.1"),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert len(gap_issues) == 1
        assert gap_issues[0].severity == "error"
        assert "2 intermediate levels" in gap_issues[0].description

    def test_gap_level2_to_level4(self):
        """level-4 directly under level-2 (skips level-3)."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section", children=[
                    _n("deep", "level-4", None),
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert len(gap_issues) == 1
        assert gap_issues[0].node_id == "deep"

    def test_no_gap_consecutive_levels(self):
        """Consecutive levels 1→2→3→4→5→6 produce no gap issues."""
        tree = _root(
            _n("l1", "level-1", "chapter", children=[
                _n("l2", "level-2", "legis-section", children=[
                    _n("l3", "level-3", None, children=[
                        _n("l4", "level-4", None, children=[
                            _n("l5", "level-5", None, children=[
                                _n("l6", "level-6", None),
                            ]),
                        ]),
                    ]),
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert gap_issues == []

    def test_gap_not_flagged_at_root_level(self):
        """A level-3 as first element under root is not flagged (no established parent level)."""
        tree = _root(
            _n("s", "level-3", "legis-section"),  # odd but no established parent level
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert gap_issues == []

    def test_multiple_gaps_in_same_document(self):
        """Multiple gap violations are all reported."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section", children=[
                    _n("deep1", "level-4", None),   # gap: 2→4
                    _n("deep2", "level-5", None),   # gap: 2→5
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert len(gap_issues) == 2

    def test_non_level_nodes_transparent_to_gap_check(self):
        """Non-level nodes (appendix, section, None) don't affect the parent_level tracking."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("pref", "section", None),           # frontmatter-type — transparent
                _n("s101", "level-2", "legis-section", children=[
                    _n("s1011", "level-3", None),      # no gap
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        gap_issues = [i for i in result.issues if i.issue_type == "level_gap"]
        assert gap_issues == []


# ---------------------------------------------------------------------------
# 3. Missing legis-section
# ---------------------------------------------------------------------------

class TestLegisSection:
    def test_missing_legis_section_in_chapter(self):
        """Chapter with no legis-section descendants triggers error."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Chapter 1", children=[
                _n("s101", "level-2", None, number="101"),   # role=None, should be legis-section
                _n("s102", "level-2", None, number="102"),
            ]),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert len(legis_issues) == 1
        assert legis_issues[0].severity == "error"
        assert legis_issues[0].node_id == "ch1"

    def test_missing_legis_section_multiple_chapters(self):
        """Each chapter without a legis-section gets its own error."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Ch1", children=[
                _n("s1", "level-2", None),
            ]),
            _n("ch2", "level-1", "chapter", title="Ch2", children=[
                _n("s2", "level-2", None),
            ]),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert len(legis_issues) == 2
        node_ids = {i.node_id for i in legis_issues}
        assert node_ids == {"ch1", "ch2"}

    def test_legis_section_deep_in_subtree(self):
        """legis-section at level-3 (inside a part) satisfies the chapter check."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Ch1", children=[
                _n("s1", "level-2", None, children=[
                    _n("s11", "level-3", "legis-section"),
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert legis_issues == []

    def test_chapter_with_no_children_flagged(self):
        """Chapter with zero children has no legis-section."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Empty Chapter"),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert len(legis_issues) == 1

    def test_non_chapter_level1_not_checked(self):
        """Parts (role='part') and errata are not chapters — no legis-section required."""
        tree = _root(
            _n("p1", "level-1", "part", title="Part I", children=[
                _n("s1", "level-2", None),
            ]),
            _n("err", "level-1", "errata", title="Editorial"),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert legis_issues == []

    def test_multi_level_legis_section_warning(self):
        """legis-section appearing at both level-2 and level-3 within one chapter is a warning."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Ch1", children=[
                _n("s101", "level-2", "legis-section", number="101", children=[
                    _n("s1011", "level-3", "legis-section", number="101.1"),  # also legis
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        multi_issues = [i for i in result.issues if i.issue_type == "multi_level_legis_section"]
        assert len(multi_issues) == 1
        assert multi_issues[0].severity == "warning"
        assert multi_issues[0].node_id == "ch1"
        assert "2" in multi_issues[0].description
        assert "3" in multi_issues[0].description

    def test_all_legis_at_same_level_no_multi_warning(self):
        """Multiple legis-section nodes all at level-2 is perfectly fine."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
                _n("s102", "level-2", "legis-section"),
                _n("s103", "level-2", "legis-section"),
            ]),
        )
        result = check_classified_tree(tree)
        multi_issues = [i for i in result.issues if i.issue_type == "multi_level_legis_section"]
        assert multi_issues == []

    def test_standards_chapter_at_level2_is_checked(self):
        """Standards doc: chapter at level-2 (inside a part) is still checked for legis-section."""
        tree = _root(
            _n("p1", "level-1", "part", title="Part I", children=[
                _n("ch1", "level-2", "chapter", title="Chapter A", children=[
                    _n("s1", "level-3", None),  # missing legis-section
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        legis_issues = [i for i in result.issues if i.issue_type == "missing_legis_section"]
        assert len(legis_issues) == 1
        assert legis_issues[0].node_id == "ch1"


# ---------------------------------------------------------------------------
# 4. Misplaced appendix
# ---------------------------------------------------------------------------

class TestMisplacedAppendix:
    def test_appendix_inside_chapter_flagged(self):
        """Appendix nested inside a chapter body is a warning."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
                _n("appA", "appendix", None, title="Appendix A"),  # wrong place
            ]),
        )
        result = check_classified_tree(tree)
        app_issues = [i for i in result.issues if i.issue_type == "misplaced_appendix"]
        assert len(app_issues) == 1
        assert app_issues[0].severity == "warning"
        assert app_issues[0].node_id == "appA"

    def test_appendix_deeply_nested_inside_chapter_flagged(self):
        """Appendix nested 3 levels deep inside a chapter is still caught."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section", children=[
                    _n("s1011", "level-3", None, children=[
                        _n("appA", "appendix", None, title="Appendix A"),
                    ]),
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        app_issues = [i for i in result.issues if i.issue_type == "misplaced_appendix"]
        assert len(app_issues) == 1
        assert app_issues[0].node_id == "appA"

    def test_appendix_at_body_level_ok(self):
        """Appendix at the root/body level alongside chapters is valid."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
            _n("appA", "appendix", None, title="Appendix A"),
        )
        result = check_classified_tree(tree)
        app_issues = [i for i in result.issues if i.issue_type == "misplaced_appendix"]
        assert app_issues == []

    def test_multiple_misplaced_appendices(self):
        """Multiple misplaced appendices all reported."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
                _n("appA", "appendix", None, title="App A"),
                _n("appB", "appendix", None, title="App B"),
            ]),
        )
        result = check_classified_tree(tree)
        app_issues = [i for i in result.issues if i.issue_type == "misplaced_appendix"]
        assert len(app_issues) == 2


# ---------------------------------------------------------------------------
# 5. Misplaced frontmatter section
# ---------------------------------------------------------------------------

class TestMisplacedFrontmatterSection:
    def test_section_inside_chapter_flagged(self):
        """target_element='section' (frontmatter) inside a chapter is a warning."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("pref", "section", None, title="Preface"),   # wrong context
                _n("s101", "level-2", "legis-section"),
            ]),
        )
        result = check_classified_tree(tree)
        sec_issues = [i for i in result.issues if i.issue_type == "misplaced_frontmatter_section"]
        assert len(sec_issues) == 1
        assert sec_issues[0].severity == "warning"
        assert sec_issues[0].node_id == "pref"

    def test_section_before_chapter_ok(self):
        """Frontmatter sections before any chapter are valid."""
        tree = _root(
            _n("pref", "section", None, title="PREFACE"),
            _n("fwd", "section", None, title="Foreword"),
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
        )
        result = check_classified_tree(tree)
        sec_issues = [i for i in result.issues if i.issue_type == "misplaced_frontmatter_section"]
        assert sec_issues == []

    def test_section_inside_part_flagged(self):
        """Frontmatter section inside a part structure is also flagged."""
        tree = _root(
            _n("p1", "level-1", "part", title="Part I", children=[
                _n("pref", "section", None, title="PREFACE"),
            ]),
        )
        result = check_classified_tree(tree)
        sec_issues = [i for i in result.issues if i.issue_type == "misplaced_frontmatter_section"]
        assert len(sec_issues) == 1

    def test_section_after_all_chapters_ok(self):
        """Frontmatter section after chapters at the root level is not flagged
        (it's at body level, not inside a chapter — unusual but not invalid)."""
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
            _n("post", "section", None, title="Index"),  # at root — not inside chapter
        )
        result = check_classified_tree(tree)
        sec_issues = [i for i in result.issues if i.issue_type == "misplaced_frontmatter_section"]
        assert sec_issues == []


# ---------------------------------------------------------------------------
# 6. Combined / StructureCheckResult API
# ---------------------------------------------------------------------------

class TestStructureCheckResult:
    def test_to_dict_structure(self):
        """to_dict() returns expected keys and counts."""
        tree = _root(
            _n("ch1", "level-1", "chapter", title="Ch1", children=[
                _n("deep", "level-4", None),           # gap error (1→4)
                _n("appA", "appendix", None),           # misplaced appendix warning
                # also missing_legis_section error on ch1
            ]),
        )
        result = check_classified_tree(tree)
        d = result.to_dict()

        assert "total_issues" in d
        assert "errors" in d
        assert "warnings" in d
        assert "by_type" in d
        assert "issues" in d
        assert d["errors"] + d["warnings"] == d["total_issues"]
        assert d["total_issues"] == len(d["issues"])
        for issue in d["issues"]:
            assert "node_id" in issue
            assert "issue_type" in issue
            assert "severity" in issue
            assert "description" in issue

    def test_has_errors_false_when_only_warnings(self):
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
                _n("appA", "appendix", None),   # warning only
            ]),
        )
        result = check_classified_tree(tree)
        assert result.warning_count >= 1
        assert not result.has_errors

    def test_has_errors_true_with_gap(self):
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section", children=[
                    _n("deep", "level-5", None),   # gap error
                ]),
            ]),
        )
        result = check_classified_tree(tree)
        assert result.has_errors

    def test_clean_tree_to_dict_has_zero_issues(self):
        tree = _root(
            _n("ch1", "level-1", "chapter", children=[
                _n("s101", "level-2", "legis-section"),
            ]),
        )
        result = check_classified_tree(tree)
        d = result.to_dict()
        assert d["total_issues"] == 0
        assert d["errors"] == 0
        assert d["warnings"] == 0
        assert d["by_type"] == {}
        assert d["issues"] == []
