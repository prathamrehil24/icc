"""
Unit tests for Pydantic models.

Tests model instantiation, validation, and serialization.
"""

import pytest
from uuid import UUID

from app.models import (
    CINode,
    ConversionJob,
    ConversionStatus,
    ListType,
    NodeType,
    PipelineStage,
    TitleInfo,
    ValidationError,
    ValidationReport,
    ValidationSeverity,
    ValidationType,
    XSDValidationResult,
    SchematronValidationResult,
)


class TestCINode:
    """Tests for CINode model."""
    
    def test_create_basic_node(self):
        """Test creating a basic CI node."""
        node = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            source_classes=["chapter"],
            source_attrs={"id": "IBC2024P1_Ch08"},
        )
        
        assert node.node_id == "n001"
        assert node.node_type == NodeType.STRUCTURAL
        assert node.source_tag == "section"
        assert "chapter" in node.source_classes
        assert node.source_attrs["id"] == "IBC2024P1_Ch08"
    
    def test_node_with_title_info(self):
        """Test node with title information."""
        title_info = TitleInfo(
            label="CHAPTER",
            number="8",
            title="INTERIOR FINISHES",
        )
        
        node = CINode(
            node_id="n001",
            node_type=NodeType.METADATA,
            source_tag="h2",
            title_info=title_info,
        )
        
        assert node.title_info.label == "CHAPTER"
        assert node.title_info.number == "8"
        assert node.title_info.title == "INTERIOR FINISHES"
    
    def test_node_hierarchy(self):
        """Test parent-child relationships."""
        parent = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            nesting_level=0,
        )
        
        child = CINode(
            node_id="n002",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            nesting_level=1,
        )
        
        parent.add_child(child)
        
        assert len(parent.children) == 1
        assert child.parent_id == "n001"
        assert child.nesting_level == 1
        assert parent.has_children()
    
    def test_classification_fields(self):
        """Test AI classification fields."""
        node = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            target_element="level-1",
            role="chapter",
            classification_confidence=0.99,
        )
        
        assert node.target_element == "level-1"
        assert node.role == "chapter"
        assert node.classification_confidence == 0.99
        assert node.is_classified()
    
    def test_to_dict_method(self):
        """Test conversion to dictionary."""
        node = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            source_classes=["chapter"],
            nesting_level=1,
        )
        
        data = node.to_dict()
        
        assert data["node_id"] == "n001"
        assert data["node_type"] == "structural"
        assert data["source_tag"] == "section"
        assert "chapter" in data["source_classes"]
        assert data["nesting_level"] == 1


class TestConversionJob:
    """Tests for ConversionJob model."""
    
    def test_create_job(self):
        """Test creating a conversion job."""
        job = ConversionJob(input_filename="test.xml")
        
        assert isinstance(job.job_id, UUID)
        assert job.status == ConversionStatus.PENDING
        assert job.input_filename == "test.xml"
        assert job.progress_percent == 0.0
    
    def test_update_status(self):
        """Test updating job status."""
        job = ConversionJob(input_filename="test.xml")
        
        job.update_status(
            ConversionStatus.PARSING,
            stage=PipelineStage.PARSE,
            progress=10.0,
        )
        
        assert job.status == ConversionStatus.PARSING
        assert job.current_stage == PipelineStage.PARSE
        assert job.progress_percent == 10.0
    
    def test_mark_completed(self):
        """Test marking job as completed."""
        job = ConversionJob(input_filename="test.xml")
        job.mark_completed()
        
        assert job.status == ConversionStatus.COMPLETED
        assert job.progress_percent == 100.0
    
    def test_mark_failed(self):
        """Test marking job as failed."""
        job = ConversionJob(input_filename="test.xml")
        job.mark_failed("Something went wrong", {"code": "TEST_ERROR"})
        
        assert job.status == ConversionStatus.FAILED
        assert job.error_message == "Something went wrong"
        assert job.error_details["code"] == "TEST_ERROR"
    
    def test_to_summary(self):
        """Test job summary generation."""
        job = ConversionJob(input_filename="test.xml")
        summary = job.to_summary()
        
        assert "job_id" in summary
        assert summary["status"] == "pending"
        assert summary["input_filename"] == "test.xml"


class TestValidationModels:
    """Tests for validation models."""
    
    def test_validation_error(self):
        """Test creating a validation error."""
        error = ValidationError(
            severity=ValidationSeverity.ERROR,
            validation_type=ValidationType.XSD,
            message="Missing required element",
            line=42,
            column=10,
        )
        
        assert error.severity == ValidationSeverity.ERROR
        assert error.validation_type == ValidationType.XSD
        assert "line 42" in str(error)
    
    def test_xsd_validation_result(self):
        """Test XSD validation result."""
        result = XSDValidationResult(
            valid=False,
            schema_version="1.29.04",
            errors=[
                ValidationError(
                    severity=ValidationSeverity.ERROR,
                    validation_type=ValidationType.XSD,
                    message="Invalid element",
                )
            ],
        )
        
        assert not result.valid
        assert result.has_errors()
        assert len(result.errors) == 1
    
    def test_schematron_validation_result(self):
        """Test Schematron validation result."""
        result = SchematronValidationResult(
            valid=True,
            total_rules_checked=100,
            rules_passed=95,
            rules_failed=5,
        )
        
        assert result.valid
        assert result.pass_rate == 95.0
        assert result.total_rules_checked == 100
    
    def test_validation_report(self):
        """Test complete validation report."""
        xsd_result = XSDValidationResult(valid=True, errors=[])
        
        schematron_result = SchematronValidationResult(
            valid=True,
            total_rules_checked=100,
            rules_passed=100,
            rules_failed=0,
            errors=[],
            warnings=[],
        )
        
        report = ValidationReport(
            valid=True,
            xsd_validation=xsd_result,
            schematron_validation=schematron_result,
        )
        
        assert report.valid
        assert report.total_errors == 0
        assert report.total_warnings == 0
        
        summary = report.to_summary()
        assert summary["valid"]
        assert summary["xsd"]["valid"]
        assert summary["schematron"]["pass_rate"] == 100.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
