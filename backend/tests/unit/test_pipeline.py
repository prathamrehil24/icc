"""
Unit tests for parser and normalizer modules.

Tests XML parsing and CI tree normalization.
"""

import pytest
from lxml import etree

from app.pipeline.parser import XMLParser, XMLParserError, parse_xml
from app.pipeline.normalizer import XMLNormalizer, normalize_xml
from app.models import CINode, NodeType


# Sample XML for testing
SAMPLE_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
    <body id="IBC2024P1">
        <section id="IBC2024P1_Ch08" class="chapter">
            <h2>
                <span class="label">CHAPTER</span>
                <span class="number">8</span>
                <span class="chapter_title">INTERIOR FINISHES</span>
            </h2>
            <section id="IBC2024P1_Ch08_Sec801" class="section">
                <h3>
                    <span class="label">SECTION</span>
                    <span class="number">801</span>
                    <span class="section_title">GENERAL</span>
                </h3>
                <div class="text">
                    <p>This chapter establishes requirements for interior finishes.</p>
                </div>
            </section>
            <section id="IBC2024P1_Ch08_Sec802" class="section">
                <h3>
                    <span class="label">SECTION</span>
                    <span class="number">802</span>
                    <span class="section_title">DEFINITIONS</span>
                </h3>
                <ul class="definitions">
                    <li><strong>FINISH RATING</strong> - The classification of a finish.</li>
                    <li><strong>FLAME SPREAD</strong> - The propagation of flame.</li>
                </ul>
            </section>
        </section>
    </body>
</html>
'''


class TestXMLParser:
    """Tests for XML parser."""
    
    def test_parse_string(self):
        """Test parsing XML from string."""
        parser = XMLParser()
        tree = parser.parse(SAMPLE_XML)
        
        assert tree is not None
        assert tree.getroot() is not None
    
    def test_parse_validates_structure(self):
        """Test that parser validates structure."""
        parser = XMLParser()
        tree = parser.parse(SAMPLE_XML)
        
        # Should not raise exception
        assert parser.validate_structure(tree) is True
    
    def test_parse_invalid_xml(self):
        """Test parsing invalid XML raises error."""
        parser = XMLParser()
        invalid_xml = '<div>Unclosed tag'
        
        with pytest.raises(XMLParserError):
            parser.parse(invalid_xml)
    
    def test_parse_empty_xml(self):
        """Test parsing empty XML raises error."""
        parser = XMLParser()
        empty_xml = ''
        
        with pytest.raises(XMLParserError):
            parser.parse(empty_xml)
    
    def test_get_statistics(self):
        """Test getting statistics from parsed XML."""
        parser = XMLParser()
        tree = parser.parse(SAMPLE_XML)
        
        stats = parser.get_statistics(tree)
        
        assert stats['total_elements'] > 0
        assert stats['elements_with_id'] >= 4  # body, chapter, 2 sections
        assert 'section' in stats['tag_counts']
        assert 'h2' in stats['tag_counts'] or 'h3' in stats['tag_counts']
    
    def test_extract_metadata(self):
        """Test extracting metadata."""
        parser = XMLParser()
        tree = parser.parse(SAMPLE_XML)
        
        metadata = parser.extract_metadata(tree)
        
        assert metadata is not None
        assert 'root_id' in metadata
        assert metadata['root_id'] == "IBC2024P1"
    
    def test_convenience_parse_string(self):
        """Test convenience method for parsing string."""
        tree = XMLParser.parse_string(SAMPLE_XML)
        assert tree is not None
    
    def test_quick_parse_function(self):
        """Test quick parse function."""
        tree = parse_xml(SAMPLE_XML)
        assert tree is not None


class TestXMLNormalizer:
    """Tests for XML normalizer."""
    
    @pytest.fixture
    def parsed_tree(self):
        """Fixture providing parsed XML tree."""
        parser = XMLParser()
        return parser.parse(SAMPLE_XML)
    
    def test_normalize_creates_ci_tree(self, parsed_tree):
        """Test that normalization creates CI tree."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        assert root_node is not None
        assert isinstance(root_node, CINode)
        assert root_node.node_id is not None
    
    def test_ci_tree_has_children(self, parsed_tree):
        """Test that CI tree has children."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        assert root_node.has_children()
        assert len(root_node.children) > 0
    
    def test_title_info_extracted(self, parsed_tree):
        """Test that title information is extracted."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        # Find heading nodes
        def find_headings(node):
            results = []
            if node.source_tag in ['h2', 'h3']:
                results.append(node)
            for child in node.children:
                results.extend(find_headings(child))
            return results
        
        headings = find_headings(root_node)
        assert len(headings) > 0
        
        # At least one heading should have title info
        has_title_info = any(h.title_info is not None for h in headings)
        assert has_title_info
    
    def test_node_types_assigned(self, parsed_tree):
        """Test that node types are correctly assigned."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        # Collect all nodes
        def collect_nodes(node):
            nodes = [node]
            for child in node.children:
                nodes.extend(collect_nodes(child))
            return nodes
        
        all_nodes = collect_nodes(root_node)
        
        # Should have structural nodes (section, div)
        structural = [n for n in all_nodes if n.node_type == NodeType.STRUCTURAL]
        assert len(structural) > 0
        
        # Should have metadata nodes (headings)
        metadata = [n for n in all_nodes if n.node_type == NodeType.METADATA]
        assert len(metadata) > 0
    
    def test_nesting_levels(self, parsed_tree):
        """Test that nesting levels are tracked."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        # Root should be level 0
        assert root_node.nesting_level == 0
        
        # Children should be level 1+
        if root_node.has_children():
            for child in root_node.children:
                assert child.nesting_level > root_node.nesting_level
    
    def test_get_statistics(self, parsed_tree):
        """Test getting CI tree statistics."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        stats = normalizer.get_statistics(root_node)
        
        assert stats['total_nodes'] > 0
        assert stats['structural_nodes'] >= 0
        assert stats['metadata_nodes'] >= 0
        assert stats['max_nesting_level'] >= 0
    
    def test_find_nodes_by_type(self, parsed_tree):
        """Test finding nodes by type."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        structural_nodes = normalizer.find_nodes_by_type(
            root_node,
            NodeType.STRUCTURAL
        )
        
        assert len(structural_nodes) > 0
        assert all(n.node_type == NodeType.STRUCTURAL for n in structural_nodes)
    
    def test_find_nodes_needing_classification(self, parsed_tree):
        """Test finding nodes needing AI classification."""
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(parsed_tree)
        
        nodes = normalizer.find_nodes_needing_classification(root_node)
        
        # Should return structural nodes
        assert len(nodes) > 0
        assert all(n.node_type == NodeType.STRUCTURAL for n in nodes)
    
    def test_convenience_normalize_tree(self, parsed_tree):
        """Test convenience method."""
        root_node = XMLNormalizer.normalize_tree(parsed_tree)
        assert root_node is not None
    
    def test_quick_normalize_function(self, parsed_tree):
        """Test quick normalize function."""
        root_node = normalize_xml(parsed_tree)
        assert root_node is not None


class TestIntegration:
    """Integration tests for parser + normalizer."""
    
    def test_parse_and_normalize_flow(self):
        """Test full parse → normalize flow."""
        # Parse XML
        parser = XMLParser()
        tree = parser.parse(SAMPLE_XML)
        parser.validate_structure(tree)
        
        # Normalize to CI tree
        normalizer = XMLNormalizer()
        root_node = normalizer.normalize(tree)
        
        # Verify CI tree structure
        assert root_node is not None
        assert root_node.has_children()
        
        # Get statistics
        stats = normalizer.get_statistics(root_node)
        assert stats['total_nodes'] > 10  # Should have many nodes
    
    def test_xml_to_ci_with_all_features(self):
        """Test XML with various features."""
        xml_with_features = '''<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml">
            <body id="test">
                <section class="chapter">
                    <h2>
                        <span class="label">CHAPTER</span>
                        <span class="number">1</span>
                        <span class="chapter_title">TEST</span>
                    </h2>
                    <div class="text">
                        <p>Paragraph with <em>emphasis</em> and <strong>strong</strong>.</p>
                    </div>
                    <ul class="list">
                        <li>Item 1</li>
                        <li>Item 2</li>
                    </ul>
                    <table>
                        <tr><td>Cell</td></tr>
                    </table>
                </section>
            </body>
        </html>
        '''
        
        # Parse and normalize
        tree = parse_xml(xml_with_features)
        root_node = normalize_xml(tree)
        
        # Get statistics
        normalizer = XMLNormalizer()
        stats = normalizer.get_statistics(root_node)
        
        # Should have detected various node types
        assert stats['structural_nodes'] > 0
        assert stats['inline_nodes'] > 0
        assert stats['list_nodes'] > 0
        assert stats['table_nodes'] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
