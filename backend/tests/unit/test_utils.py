"""
Unit tests for utility functions.

Tests ID transformation and XML helpers.
"""

import pytest
from lxml import etree

from app.utils.id_transformer import IDTransformer, transform_id
from app.utils.xml_helpers import (
    extract_title_parts,
    get_all_text,
    get_classes,
    get_element_text,
    has_class,
    is_empty_element,
    remove_namespace,
)


class TestIDTransformer:
    """Tests for ID transformation."""
    
    def test_basic_transformation(self):
        """Test basic P1 to V1.0 transformation."""
        result = IDTransformer.transform("IBC2024P1_Ch08")
        assert result == "IBC2024V1.0_Vo1_Ch08"
    
    def test_p2_transformation(self):
        """Test P2 to V2.0 transformation."""
        result = IDTransformer.transform("IBC2024P2_Ch08")
        assert result == "IBC2024V2.0_Vo1_Ch08"
    
    def test_with_section(self):
        """Test transformation with section."""
        result = IDTransformer.transform("IBC2024P1_Ch08_Sec802")
        assert result == "IBC2024V1.0_Vo1_Ch08_Sec802"
    
    def test_with_existing_volume(self):
        """Test transformation when volume already exists."""
        result = IDTransformer.transform("IRC2021P1_Vo2_Pt03")
        assert result == "IRC2021V1.0_Vo2_Pt03"
    
    def test_with_part(self):
        """Test transformation with part."""
        result = IDTransformer.transform("IRC2021P1_Pt03_Ch03")
        assert result == "IRC2021V1.0_Vo1_Pt03_Ch03"
    
    def test_invalid_id(self):
        """Test with invalid ID (should return as-is)."""
        invalid_id = "InvalidID123"
        result = IDTransformer.transform(invalid_id)
        assert result == invalid_id
    
    def test_empty_id(self):
        """Test with empty ID."""
        result = IDTransformer.transform("")
        assert result == ""
    
    def test_extract_components(self):
        """Test extracting ID components."""
        components = IDTransformer.extract_components("IBC2024P1_Ch08")
        assert components['abbrev'] == "IBC"
        assert components['year'] == "2024"
        assert components['printing'] == "1"
        assert components['rest'] == "Ch08"
    
    def test_is_valid_v1_id(self):
        """Test ID validation."""
        assert IDTransformer.is_valid_v1_id("IBC2024P1_Ch08") is True
        assert IDTransformer.is_valid_v1_id("InvalidID") is False
    
    def test_get_version_from_printing(self):
        """Test version number generation."""
        assert IDTransformer.get_version_from_printing("1") == "V1.0"
        assert IDTransformer.get_version_from_printing("2") == "V2.0"
        assert IDTransformer.get_version_from_printing("3") == "V3.0"
    
    def test_batch_transform(self):
        """Test batch transformation."""
        ids = ["IBC2024P1_Ch08", "IBC2024P1_Ch09"]
        result = IDTransformer.batch_transform(ids)
        assert result["IBC2024P1_Ch08"] == "IBC2024V1.0_Vo1_Ch08"
        assert result["IBC2024P1_Ch09"] == "IBC2024V1.0_Vo1_Ch09"
    
    def test_transform_rid(self):
        """Test rid transformation (same as regular transform)."""
        result = IDTransformer.transform_rid("IBC2024P1_Ch08")
        assert result == "IBC2024V1.0_Vo1_Ch08"
    
    def test_convenience_function(self):
        """Test convenience function."""
        result = transform_id("IBC2024P1_Ch08")
        assert result == "IBC2024V1.0_Vo1_Ch08"


class TestXMLHelpers:
    """Tests for XML helper functions."""
    
    def test_remove_namespace(self):
        """Test namespace removal."""
        tag = "{http://www.w3.org/1999/xhtml}section"
        result = remove_namespace(tag)
        assert result == "section"
        
        # Test without namespace
        result = remove_namespace("section")
        assert result == "section"
    
    def test_get_element_text(self):
        """Test getting element text."""
        elem = etree.fromstring('<p>Hello World</p>')
        assert get_element_text(elem) == "Hello World"
        
        # Test with whitespace
        elem = etree.fromstring('<p>  Trimmed  </p>')
        assert get_element_text(elem) == "Trimmed"
        
        # Test empty
        elem = etree.fromstring('<p></p>')
        assert get_element_text(elem, default="default") == "default"
    
    def test_get_all_text(self):
        """Test getting all text from element and descendants."""
        elem = etree.fromstring(
            '<div><p>First</p><p>Second</p></div>'
        )
        text = get_all_text(elem)
        assert "First" in text
        assert "Second" in text
    
    def test_get_classes(self):
        """Test extracting CSS classes."""
        elem = etree.fromstring('<div class="foo bar baz"></div>')
        classes = get_classes(elem)
        assert classes == ["foo", "bar", "baz"]
        
        # Test no class attribute
        elem = etree.fromstring('<div></div>')
        classes = get_classes(elem)
        assert classes == []
    
    def test_has_class(self):
        """Test checking for CSS class."""
        elem = etree.fromstring('<div class="foo bar"></div>')
        assert has_class(elem, "foo") is True
        assert has_class(elem, "bar") is True
        assert has_class(elem, "baz") is False
    
    def test_is_empty_element(self):
        """Test checking if element is empty."""
        # Empty element
        elem = etree.fromstring('<div></div>')
        assert is_empty_element(elem) is True
        
        # Element with text
        elem = etree.fromstring('<div>Text</div>')
        assert is_empty_element(elem) is False
        
        # Element with children
        elem = etree.fromstring('<div><p></p></div>')
        assert is_empty_element(elem) is False
    
    def test_extract_title_parts(self):
        """Test extracting title parts from heading."""
        heading = etree.fromstring('''
            <h2>
                <span class="label">CHAPTER</span>
                <span class="number">8</span>
                <span class="chapter_title">INTERIOR FINISHES</span>
            </h2>
        ''')
        
        parts = extract_title_parts(heading)
        assert parts['label'] == "CHAPTER"
        assert parts['number'] == "8"
        assert parts['title'] == "INTERIOR FINISHES"
    
    def test_extract_title_parts_minimal(self):
        """Test extracting title with minimal structure."""
        heading = etree.fromstring('<h2>Simple Title</h2>')
        parts = extract_title_parts(heading)
        assert parts['title'] == "Simple Title"
        assert parts['label'] is None
        assert parts['number'] is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
