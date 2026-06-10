"""
Tests for XML validator module.

Tests XSD and Schematron validation functionality.
"""

import pytest
from pathlib import Path
from lxml import etree
from unittest.mock import Mock, patch, MagicMock

from app.pipeline.validator import (
    XMLValidator,
    ValidatorError,
    validate_xml_file,
    validate_xml_string,
)
from app.models.validation import (
    ValidationSeverity,
    ValidationType,
)


ICC_NS = "https://schema.iccsafe.org/book/schema/1.0"

MINIMAL_VALID_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<publication xmlns="{ICC_NS}" id="TEST2024V1.0">
  <volume id="TEST2024V1.0_Vo1">
    <metadata>
      <meta name="publication-id">TEST2024V1.0</meta>
      <meta name="title">Test Publication</meta>
    </metadata>
    <titlegroup>
      <title>Test Publication</title>
    </titlegroup>
  </volume>
</publication>"""


class TestXMLValidator:
    """Test XMLValidator class."""

    def test_initialization_with_schemas(self):
        """Test validator initializes and loads real schemas from configured path."""
        validator = XMLValidator()

        assert validator.xsd_schema is not None
        assert validator.schematron is not None
        assert validator.stats["validations_performed"] == 0

    def test_initialization_with_nonexistent_paths(self, tmp_path):
        """Test validator with explicit nonexistent paths."""
        xsd_path = tmp_path / "nonexistent.xsd"
        sch_path = tmp_path / "nonexistent.sch"
        
        validator = XMLValidator(
            xsd_schema_path=xsd_path,
            schematron_schema_path=sch_path,
        )
        
        assert validator.xsd_schema is None
        assert validator.schematron is None
    
    def test_validate_string_well_formed(self):
        """Test validation of a minimal valid ICC XML v2.0 string."""
        validator = XMLValidator()

        report = validator.validate_string(MINIMAL_VALID_XML)

        assert report.xsd_validation.valid is True, report.xsd_validation.errors
        assert report.schematron_validation.valid is True, report.schematron_validation.errors
        assert report.valid is True
        assert validator.stats["validations_performed"] == 1
        assert validator.stats["valid_documents"] == 1
    
    def test_validate_string_malformed(self):
        """Test validation of malformed XML string."""
        validator = XMLValidator()
        
        xml_string = """<?xml version="1.0" encoding="UTF-8"?>
        <root>
            <unclosed>
        </root>
        """
        
        report = validator.validate_string(xml_string)
        
        # Should fail due to syntax error
        assert report.valid is False
        assert report.xsd_validation.valid is False
        assert len(report.xsd_validation.errors) > 0
        assert report.xsd_validation.errors[0].severity == ValidationSeverity.ERROR
    
    def test_validate_tree(self):
        """Test validation of a minimal valid ICC XML v2.0 lxml element tree."""
        validator = XMLValidator()

        root = etree.fromstring(MINIMAL_VALID_XML.encode())

        report = validator.validate_tree(root)

        assert report.valid is True, report.xsd_validation.errors
        assert validator.stats["validations_performed"] == 1

    def test_validate_tree_from_element_tree(self):
        """Test validation of lxml ElementTree object (wraps element)."""
        validator = XMLValidator()

        root = etree.fromstring(MINIMAL_VALID_XML.encode())
        tree = etree.ElementTree(root)

        report = validator.validate_tree(tree)

        assert report.valid is True
    
    def test_get_statistics(self, tmp_path):
        """Test statistics retrieval using no-schema validator."""
        xsd_path = tmp_path / "missing.xsd"
        sch_path = tmp_path / "missing.sch"
        validator = XMLValidator(xsd_schema_path=xsd_path, schematron_schema_path=sch_path)

        xml_string = "<root><body></body></root>"
        validator.validate_string(xml_string)
        validator.validate_string(xml_string)

        stats = validator.get_statistics()

        assert stats["validations_performed"] == 2
        assert stats["valid_documents"] == 2
        assert stats["invalid_documents"] == 0
        assert stats["xsd_validations"] == 2
        assert stats["schematron_validations"] == 2
    
    def test_validate_file_not_found(self, tmp_path):
        """Test validation of nonexistent file."""
        validator = XMLValidator()
        
        nonexistent_file = tmp_path / "nonexistent.xml"
        
        with pytest.raises(ValidatorError, match="XML file not found"):
            validator.validate_file(nonexistent_file)
    
    def test_validate_file_success(self, tmp_path):
        """Test validation of a valid ICC XML v2.0 file."""
        validator = XMLValidator()

        xml_file = tmp_path / "test.xml"
        xml_file.write_text(MINIMAL_VALID_XML)

        report = validator.validate_file(xml_file)

        assert report.valid is True, report.xsd_validation.errors
        assert report.validated_at is not None
    
    def test_validate_file_malformed(self, tmp_path):
        """Test validation of malformed XML file."""
        validator = XMLValidator()
        
        xml_file = tmp_path / "malformed.xml"
        xml_file.write_text("<root><unclosed></root>")
        
        report = validator.validate_file(xml_file)
        
        assert report.valid is False
        assert len(report.xsd_validation.errors) > 0
    
    @patch('app.pipeline.validator.etree.XMLSchema')
    def test_xsd_validation_with_schema(self, mock_xsd_class, tmp_path):
        """Test XSD validation with loaded schema."""
        # Create a mock XSD schema file
        schema_file = tmp_path / "test.xsd"
        schema_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
            <xs:element name="root" type="xs:string"/>
        </xs:schema>
        """)
        
        # Mock the XMLSchema class
        mock_schema = Mock()
        mock_schema.validate.return_value = True
        mock_schema.error_log = []
        mock_xsd_class.return_value = mock_schema
        
        # Create validator with mocked schema
        validator = XMLValidator(xsd_schema_path=schema_file)
        
        xml_string = "<root>test</root>"
        report = validator.validate_string(xml_string)
        
        assert report.xsd_validation.valid is True
        assert mock_schema.validate.called
    
    @patch('app.pipeline.validator.etree.XMLSchema')
    def test_xsd_validation_with_errors(self, mock_xsd_class, tmp_path):
        """Test XSD validation with schema errors."""
        schema_file = tmp_path / "test.xsd"
        schema_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
            <xs:element name="root"/>
        </xs:schema>
        """)
        
        # Mock schema with validation errors
        # Configure mock to only have specific attributes
        mock_error = Mock(spec=['message', 'line', 'column'])
        mock_error.message = "Element validation failed"
        mock_error.line = 2
        mock_error.column = 5
        
        mock_schema = Mock()
        mock_schema.validate.return_value = False
        mock_schema.error_log = [mock_error]
        mock_xsd_class.return_value = mock_schema
        
        validator = XMLValidator(xsd_schema_path=schema_file)
        
        xml_string = "<root>test</root>"
        report = validator.validate_string(xml_string)
        
        assert report.xsd_validation.valid is False
        assert len(report.xsd_validation.errors) == 1
        assert report.xsd_validation.errors[0].message == "Element validation failed"
        assert report.xsd_validation.errors[0].line == 2
        assert report.xsd_validation.errors[0].severity == ValidationSeverity.ERROR
    
    @patch('app.pipeline.validator.isoschematron.Schematron')
    def test_schematron_validation_with_schema(self, mock_sch_class, tmp_path):
        """Test Schematron validation with loaded schema."""
        schema_file = tmp_path / "test.sch"
        schema_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <schema xmlns="http://purl.oclc.org/dsdl/schematron">
            <pattern>
                <rule context="root">
                    <assert test="body">Root must have body</assert>
                </rule>
            </pattern>
        </schema>
        """)
        
        # Mock Schematron
        mock_schematron = Mock()
        mock_schematron.validate.return_value = True
        mock_schematron.validation_report = None
        mock_sch_class.return_value = mock_schematron
        
        validator = XMLValidator(schematron_schema_path=schema_file)
        
        xml_string = "<root><body/></root>"
        report = validator.validate_string(xml_string)
        
        assert report.schematron_validation.valid is True
        assert mock_schematron.validate.called
    
    @patch('app.pipeline.validator.isoschematron.Schematron')
    def test_schematron_validation_with_errors(self, mock_sch_class, tmp_path):
        """Test Schematron validation with rule failures."""
        schema_file = tmp_path / "test.sch"
        schema_file.write_text("<schema></schema>")
        
        # Create mock validation report with failed assertion
        failed_assert = etree.Element("failed-assert")
        failed_assert.set("location", "/root[1]")
        failed_assert.set("test", "body")
        failed_assert.set("id", "rule-001")
        text_elem = etree.SubElement(failed_assert, "text")
        text_elem.text = "Root must have body element"
        
        report_elem = etree.Element("report")
        report_elem.append(failed_assert)
        
        mock_schematron = Mock()
        mock_schematron.validate.return_value = False
        mock_schematron.validation_report = report_elem
        mock_sch_class.return_value = mock_schematron
        
        validator = XMLValidator(schematron_schema_path=schema_file)
        
        xml_string = "<root></root>"
        report = validator.validate_string(xml_string)
        
        assert report.schematron_validation.valid is False
        assert len(report.schematron_validation.errors) == 1
        assert report.schematron_validation.errors[0].message == "Root must have body element"
        assert report.schematron_validation.errors[0].rule_id == "rule-001"
    
    @patch('app.pipeline.validator.isoschematron.Schematron')
    def test_schematron_validation_with_warnings(self, mock_sch_class, tmp_path):
        """Test Schematron validation with warnings (successful-report)."""
        schema_file = tmp_path / "test.sch"
        schema_file.write_text("<schema></schema>")
        
        # Create mock validation report with successful-report (warning)
        successful_report = etree.Element("successful-report")
        successful_report.set("location", "/root[1]/deprecated[1]")
        successful_report.set("test", "deprecated")
        successful_report.set("id", "warn-001")
        text_elem = etree.SubElement(successful_report, "text")
        text_elem.text = "Deprecated element used"
        
        report_elem = etree.Element("report")
        report_elem.append(successful_report)
        
        mock_schematron = Mock()
        mock_schematron.validate.return_value = False
        mock_schematron.validation_report = report_elem
        mock_sch_class.return_value = mock_schematron
        
        validator = XMLValidator(schematron_schema_path=schema_file)
        
        xml_string = "<root><deprecated/></root>"
        report = validator.validate_string(xml_string)
        
        assert len(report.schematron_validation.warnings) == 1
        assert report.schematron_validation.warnings[0].message == "Deprecated element used"
        assert report.schematron_validation.warnings[0].severity == ValidationSeverity.WARNING
    
    def test_validation_report_structure(self):
        """Test validation report has the expected shape."""
        validator = XMLValidator()

        report = validator.validate_string(MINIMAL_VALID_XML)

        assert hasattr(report, 'valid')
        assert hasattr(report, 'xsd_validation')
        assert hasattr(report, 'schematron_validation')
        assert hasattr(report, 'total_errors')
        assert hasattr(report, 'total_warnings')
        assert hasattr(report, 'validated_at')
        assert report.validated_at is not None


class TestConvenienceFunctions:
    """Test convenience functions."""

    def test_validate_xml_string(self):
        """Test validate_xml_string with a valid ICC XML v2.0 string."""
        report = validate_xml_string(MINIMAL_VALID_XML)

        assert report.valid is True

    def test_validate_xml_file(self, tmp_path):
        """Test validate_xml_file with a valid ICC XML v2.0 file."""
        xml_file = tmp_path / "test.xml"
        xml_file.write_text(MINIMAL_VALID_XML)

        report = validate_xml_file(xml_file)

        assert report.valid is True

    def test_validate_with_custom_schemas(self, tmp_path):
        """Test convenience functions with explicit non-existent schema paths (no-schema mode)."""
        xml_file = tmp_path / "test.xml"
        xml_file.write_text("<root><body/></root>")

        xsd_path = tmp_path / "custom.xsd"
        sch_path = tmp_path / "custom.sch"

        # Schemas don't exist → both validations pass-through
        report = validate_xml_file(xml_file, xsd_path, sch_path)

        assert report.valid is True


class TestValidatorIntegration:
    """Integration tests for validator."""
    
    def test_full_validation_workflow(self, tmp_path):
        """Test complete validation workflow against real ICC XML v2.0 schemas."""
        validator = XMLValidator()

        xml_file = tmp_path / "test.xml"
        xml_file.write_text(MINIMAL_VALID_XML)

        report = validator.validate_file(xml_file)

        assert report.valid is True, report.xsd_validation.errors
        assert report.total_errors == 0

        report2 = validator.validate_string(MINIMAL_VALID_XML)
        assert report2.valid is True

        stats = validator.get_statistics()
        assert stats["validations_performed"] == 2
        assert stats["valid_documents"] == 2

    def test_statistics_tracking(self, tmp_path):
        """Test that statistics are tracked correctly across valid and invalid documents."""
        xsd_path = tmp_path / "missing.xsd"
        sch_path = tmp_path / "missing.sch"
        validator = XMLValidator(xsd_schema_path=xsd_path, schematron_schema_path=sch_path)

        validator.validate_string("<root><body/></root>")
        validator.validate_string("<root><unclosed></root>")

        stats = validator.get_statistics()
        assert stats["validations_performed"] == 2
        assert stats["valid_documents"] == 1
        assert stats["invalid_documents"] == 1
        assert stats["xsd_validations"] == 2
        assert stats["schematron_validations"] == 2
