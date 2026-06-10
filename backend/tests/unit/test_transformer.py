"""
Unit tests for transformer module.

Tests XML v2.0 transformation from CI tree.
"""

import pytest
from lxml import etree

from app.pipeline.transformer import XMLTransformer, TransformerError, transform_to_xml_v2
from app.models import CINode, NodeType, TitleInfo, ListType, TableRole
from app.utils.table_transformer import TableTransformer


# Sample nodes for testing
@pytest.fixture
def sample_ci_tree():
    """Fixture providing a sample classified CI tree."""
    # Create chapter node
    chapter = CINode(
        node_id="n000001",
        node_type=NodeType.STRUCTURAL,
        source_tag="section",
        source_classes=["chapter"],
        source_attrs={"id": "IBC2024P1_Ch08"},
        nesting_level=1,
        target_element="level-1",
        role="chapter",
        disp_level="1",
        title_info=TitleInfo(
            label="CHAPTER",
            number="8",
            title="INTERIOR FINISHES",
        ),
    )
    
    # Create section node
    section = CINode(
        node_id="n000002",
        node_type=NodeType.STRUCTURAL,
        source_tag="section",
        source_classes=["section"],
        source_attrs={"id": "IBC2024P1_Ch08_Sec801"},
        nesting_level=2,
        parent_id="n000001",
        target_element="level-2",
        role="section",
        disp_level="2",
        title_info=TitleInfo(
            label="SECTION",
            number="801",
            title="GENERAL",
        ),
    )
    
    # Create paragraph node
    para = CINode(
        node_id="n000003",
        node_type=NodeType.CONTENT,
        source_tag="p",
        nesting_level=3,
        parent_id="n000002",
        target_element="p",
        text_content="This chapter establishes requirements for interior finishes.",
    )
    
    # Build tree
    chapter.children = [section]
    section.children = [para]
    
    return chapter


class TestXMLTransformer:
    """Tests for XML transformer."""
    
    def test_initialization(self):
        """Test transformer initialization."""
        transformer = XMLTransformer()
        
        assert transformer.id_transformer is not None
        assert transformer.element_count == 0
        assert len(transformer.transformed_ids) == 0
    
    def test_transform_basic_tree(self, sample_ci_tree):
        """Test transforming a basic CI tree."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        # Check root element
        assert root_element is not None
        assert root_element.tag.endswith('level-1')
        assert root_element.get('role') == 'chapter'
        assert root_element.get('id') == 'IBC2024V1.0_Vo1_Ch08'
        
        # Check element count
        assert transformer.element_count > 0
    
    def test_id_transformation(self, sample_ci_tree):
        """Test ID transformation during transform."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        # Check that IDs were transformed
        assert len(transformer.transformed_ids) >= 2
        assert 'IBC2024P1_Ch08' in transformer.transformed_ids
        assert transformer.transformed_ids['IBC2024P1_Ch08'] == 'IBC2024V1.0_Vo1_Ch08'
    
    def test_classification_attributes(self, sample_ci_tree):
        """Test that classification attributes are set."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        # Check role attribute
        assert root_element.get('role') == 'chapter'
        
        # Check disp-level attribute
        assert root_element.get('disp-level') == '1'
    
    def test_title_element_creation(self, sample_ci_tree):
        """Test that title elements are created correctly."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        # Find title element - should be direct child of root
        ns = {'ns': transformer.XML_V2_NAMESPACE}
        title_elem = root_element.find('ns:title', namespaces=ns)
        
        assert title_elem is not None, "Title element not found as direct child"
        
        # Check title components
        label = title_elem.find('ns:label', namespaces=ns)
        assert label is not None
        assert label.text == 'CHAPTER'
        
        num = title_elem.find('ns:num', namespaces=ns)
        assert num is not None
        assert num.text == '8'
        
        title_text = title_elem.find('ns:title-text', namespaces=ns)
        assert title_text is not None
        assert title_text.text == 'INTERIOR FINISHES'
    
    def test_nested_elements(self, sample_ci_tree):
        """Test transformation of nested elements."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        # Check that section is nested in chapter
        ns = {'ns': transformer.XML_V2_NAMESPACE}
        sections = root_element.findall('.//ns:level-2', namespaces=ns)
        assert len(sections) >= 1
        
        # Check section attributes
        section = sections[0]
        assert section.get('role') == 'section'
        assert section.get('id') == 'IBC2024V1.0_Vo1_Ch08_Sec801'
    
    def test_get_target_element_name(self):
        """Test target element name resolution."""
        transformer = XMLTransformer()
        
        # Test with classified node
        node = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            target_element="level-1",
        )
        assert transformer._get_target_element_name(node) == 'level-1'
        
        # Test fallback for unclassified structural node
        node = CINode(
            node_id="n002",
            node_type=NodeType.STRUCTURAL,
            source_tag="div",
        )
        assert transformer._get_target_element_name(node) == 'level-2'
    
    def test_transform_list_node(self):
        """Test transformation of list node."""
        transformer = XMLTransformer()
        
        list_node = CINode(
            node_id="n001",
            node_type=NodeType.LIST,
            source_tag="ul",
            target_element="list",
            list_type=ListType.DISC,
        )
        
        element = transformer._transform_node(list_node)
        
        assert element.tag.endswith('list')
        assert element.get('list-type') == 'disc'
    
    def test_transform_image_node(self):
        """Test transformation of image node."""
        transformer = XMLTransformer()
        
        image_node = CINode(
            node_id="n001",
            node_type=NodeType.IMAGE,
            source_tag="img",
            source_attrs={
                'src': 'images/figure1.png',
                'alt': 'Figure 1',
                'width': '500',
                'height': '300',
            },
            target_element="image",
        )
        
        element = transformer._transform_node(image_node)
        
        assert element.tag.endswith('image')
        assert element.get('src') == 'images/figure1.png'
        assert element.get('alt') == 'Figure 1'
        assert element.get('width') == '500'
        assert element.get('height') == '300'
    
    def test_transform_table_node(self):
        """Test transformation of table node."""
        transformer = XMLTransformer()
        
        table_node = CINode(
            node_id="n001",
            node_type=NodeType.TABLE,
            source_tag="table",
            target_element="table",
            table_role=TableRole.CODE,
        )
        
        element = transformer._transform_node(table_node)
        
        assert element.tag.endswith('table')
        assert element.get('table-role') == 'code'
    
    def test_to_xml_string(self, sample_ci_tree):
        """Test XML string generation."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        xml_string = transformer.to_xml_string(root_element, xml_declaration=True)
        
        assert xml_string is not None
        assert '<?xml version' in xml_string
        assert 'level-1' in xml_string
        assert 'IBC2024V1.0_Vo1_Ch08' in xml_string
    
    def test_to_xml_bytes(self, sample_ci_tree):
        """Test XML bytes generation."""
        transformer = XMLTransformer()
        root_element = transformer.transform(sample_ci_tree)
        
        xml_bytes = transformer.to_xml_bytes(root_element)
        
        assert xml_bytes is not None
        assert isinstance(xml_bytes, bytes)
        assert b'level-1' in xml_bytes
    
    def test_get_statistics(self, sample_ci_tree):
        """Test getting transformation statistics."""
        transformer = XMLTransformer()
        transformer.transform(sample_ci_tree)
        
        stats = transformer.get_statistics()
        
        assert 'total_elements' in stats
        assert 'transformed_ids' in stats
        assert stats['total_elements'] > 0
        assert stats['transformed_ids'] >= 2
    
    def test_update_references(self):
        """Test updating rid attributes."""
        transformer = XMLTransformer()
        
        # Create mock element tree with rid
        root = etree.Element('root')
        link = etree.SubElement(root, 'link')
        link.set('rid', 'IBC2024P1_Ch08')
        
        # Add to transformed IDs
        transformer.transformed_ids['IBC2024P1_Ch08'] = 'IBC2024V1.0_Vo1_Ch08'
        
        # Update references
        transformer._update_references(root)
        
        # Check that rid was updated
        assert link.get('rid') == 'IBC2024V1.0_Vo1_Ch08'
    
    def test_transform_and_update_references(self, sample_ci_tree):
        """Test full transform with reference updates."""
        # Add a cross-reference to the tree
        ref_node = CINode(
            node_id="n004",
            node_type=NodeType.INLINE,
            source_tag="a",
            source_attrs={"rid": "IBC2024P1_Ch08"},
            target_element="link",
        )
        sample_ci_tree.children[0].children.append(ref_node)
        
        transformer = XMLTransformer()
        root_element = transformer.transform_and_update_references(sample_ci_tree)
        
        # Find link element
        ns = {'ns': transformer.XML_V2_NAMESPACE}
        links = root_element.findall('.//ns:link', namespaces=ns)
        
        assert len(links) > 0
        # Check that rid was updated
        assert links[0].get('rid') == 'IBC2024V1.0_Vo1_Ch08'
    
    def test_convenience_function(self, sample_ci_tree):
        """Test convenience transform function."""
        root_element = transform_to_xml_v2(sample_ci_tree)
        
        assert root_element is not None
        assert root_element.tag.endswith('level-1')


class TestXrefHandling:
    """Tests for xref / cross-reference generation from <a href="#..."> elements."""

    NS = XMLTransformer.ICC_NAMESPACE

    def _transformer(self):
        return XMLTransformer()

    def _process(self, html: str) -> etree._Element:
        t = self._transformer()
        src = etree.fromstring(html)
        v2_p = etree.Element(f"{{{self.NS}}}p")
        t._copy_inline_content(src, v2_p)
        return v2_p

    def test_direct_anchor_becomes_xref(self):
        """<a href="#SEC1"> directly inside <p> → <xref rid="...">."""
        v2 = self._process('<p><a href="#SEC1">§1</a></p>')
        xrefs = v2.findall(f"{{{self.NS}}}xref")
        assert len(xrefs) == 1
        assert xrefs[0].get("rid") == "SEC1"
        assert xrefs[0].text == "§1"

    def test_anchor_nested_in_unknown_span_preserved(self):
        """<a href="#..."> nested inside an unknown <span> must not be lost."""
        v2 = self._process(
            '<p><span class="locator"><a href="#SEC2">See §2</a></span> text</p>'
        )
        xrefs = v2.findall(f"{{{self.NS}}}xref")
        assert len(xrefs) == 1, f"expected 1 xref, got {etree.tostring(v2).decode()}"
        assert xrefs[0].get("rid") == "SEC2"

    def test_anchor_http_becomes_url(self):
        """<a href="https://..."> → <url href="...">."""
        v2 = self._process('<p><a href="https://example.com">Link</a></p>')
        urls = v2.findall(f"{{{self.NS}}}url")
        assert len(urls) == 1
        assert urls[0].get("href") == "https://example.com"

    def test_anchor_no_href_skipped(self):
        """<a> with no href or relative path → text is preserved, no xref/url."""
        v2 = self._process('<p><a href="relative/path">text</a></p>')
        assert v2.findall(f"{{{self.NS}}}xref") == []
        assert v2.findall(f"{{{self.NS}}}url") == []

    def test_text_around_xref_preserved(self):
        """Text before and after the anchor is not swallowed."""
        v2 = self._process('<p>See <a href="#S1">§1</a> for details</p>')
        assert v2.text == "See "
        xrefs = v2.findall(f"{{{self.NS}}}xref")
        assert xrefs[0].tail == " for details"


class TestTableTransformer:
    """Tests for TableTransformer — CALS table generation."""

    NS = "https://schema.iccsafe.org/book/schema/1.0"

    def _make_table(self, html: str) -> etree._Element:
        return etree.fromstring(html)

    def test_empty_tbody_not_emitted(self):
        """BC-R0060: empty <tbody/> must not be generated for tables with no rows."""
        src = self._make_table("<table><tbody></tbody></table>")
        result = TableTransformer().transform_table(src)
        tbodies = result.findall(f".//{{{self.NS}}}tbody")
        assert tbodies == [], "empty <tbody/> must not appear in output"

    def test_empty_thead_not_emitted(self):
        """Empty <thead/> with no rows must not be generated."""
        src = self._make_table("<table><thead></thead><tbody><tr><td>A</td></tr></tbody></table>")
        result = TableTransformer().transform_table(src)
        theads = result.findall(f".//{{{self.NS}}}thead")
        assert theads == [], "empty <thead/> must not appear in output"

    def test_tbody_with_rows_emitted(self):
        """tbody with rows should still be generated correctly."""
        src = self._make_table("<table><tbody><tr><td>A</td><td>B</td></tr></tbody></table>")
        result = TableTransformer().transform_table(src)
        tbodies = result.findall(f".//{{{self.NS}}}tbody")
        assert len(tbodies) == 1
        rows = tbodies[0].findall(f"{{{self.NS}}}row")
        assert len(rows) == 1

    def test_no_tbody_wrapper_still_works(self):
        """Direct <tr> children of <table> (no <tbody> wrapper) produce a tbody."""
        src = self._make_table("<table><tr><td>X</td></tr></table>")
        result = TableTransformer().transform_table(src)
        tbodies = result.findall(f".//{{{self.NS}}}tbody")
        assert len(tbodies) == 1
        rows = tbodies[0].findall(f"{{{self.NS}}}row")
        assert len(rows) == 1

    def test_fully_empty_table_no_tbody(self):
        """A table with no rows at all should not produce a tbody at all."""
        src = self._make_table("<table></table>")
        result = TableTransformer().transform_table(src)
        tbodies = result.findall(f".//{{{self.NS}}}tbody")
        assert tbodies == []

    def test_inline_content_preserved_in_cells(self):
        """Table cell inline markup (xref, insert, emphasis) must survive via copy_inline_content."""
        from app.pipeline.transformer import XMLTransformer
        t = XMLTransformer()
        src = self._make_table(
            '<table><tbody><tr>'
            '<td><ins data-changed="c1" data-changed-in="P1">new text</ins></td>'
            '</tr></tbody></table>'
        )
        result = t.table_transformer.transform_table(src)
        inserts = result.findall(f".//{{{self.NS}}}insert")
        assert len(inserts) == 1, f"expected <insert>, got {etree.tostring(result).decode()}"
        assert inserts[0].get("data-changed") == "c1"
        assert inserts[0].text == "new text"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
