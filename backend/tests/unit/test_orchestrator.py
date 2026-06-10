"""
Tests for pipeline orchestrator module.

Tests LangGraph orchestration and full pipeline execution.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from lxml import etree

from app.pipeline.orchestrator import (
    ConversionOrchestrator,
    OrchestratorError,
    PipelineState,
    convert_xml_file,
    convert_xml_string,
)
from app.models import (
    CINode,
    NodeType,
    ConversionStatus,
    PipelineStage,
    ValidationReport,
    XSDValidationResult,
    SchematronValidationResult,
)
from app.models.ci_node import NodeClassification

# ICC XML 2.0 namespace produced by the transformer / skeleton builder
ICC_NS = "https://schema.iccsafe.org/book/schema/1.0"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_node_classification(node: CINode) -> NodeClassification:
    """Return a NodeClassification for a CI node based on its source classes."""
    classes = node.source_classes or []
    if "chapter" in classes:
        target, role = "level-1", "chapter"
    elif "section" in classes:
        target, role = "level-2", "legis-section"
    else:
        target, role = "level-2", None
    return NodeClassification(
        node_id=node.node_id,
        target_element=target,
        role=role,
        disp_level="1" if "chapter" in classes else "2",
    )


async def _classify_list(nodes, **kwargs) -> dict:
    """Mock classify_all_async: receives List[CINode], returns Dict[str, NodeClassification]."""
    return {node.node_id: _make_node_classification(node) for node in nodes}


class TestConversionOrchestrator:
    """Test ConversionOrchestrator class."""

    def test_initialization(self):
        """Test orchestrator initialization."""
        orchestrator = ConversionOrchestrator()

        assert orchestrator.parser is not None
        assert orchestrator.normalizer is not None
        assert orchestrator.classifier is not None
        # transformer is intentionally None at init (lazy — needs source filename from run())
        assert orchestrator.transformer is None
        assert orchestrator.enricher is not None   # enabled by default
        assert orchestrator.validator is not None
        assert orchestrator.graph is not None
        assert orchestrator.stats["conversions_started"] == 0

    def test_initialization_without_validation(self):
        """Test orchestrator initialization with validation disabled."""
        orchestrator = ConversionOrchestrator(enable_validation=False)

        assert orchestrator.validator is None
        assert orchestrator.enable_validation is False

    def test_initialization_without_enrichment(self):
        """Test orchestrator initialization with enrichment disabled."""
        orchestrator = ConversionOrchestrator(enable_enrichment=False)

        assert orchestrator.enricher is None
        assert orchestrator.enable_enrichment is False

    @pytest.mark.asyncio
    async def test_parse_stage_from_path(self, tmp_path):
        """Test parse stage with file path."""
        xml_file = tmp_path / "test.xml"
        xml_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml" id="test_root">
            <body>
                <section class="chapter">
                    <h1>Test Chapter</h1>
                </section>
            </body>
        </html>
        """)

        orchestrator = ConversionOrchestrator()

        state: PipelineState = {
            "job_id": "test123",
            "input_path": str(xml_file),
            "input_xml": None,
            "output_path": None,
            "parsed_tree": None,
            "ci_tree": None,
            "classified_tree": None,
            "transformed_element": None,
            "validation_report": None,
            "metadata": {},
            "current_stage": "pending",
            "progress_percent": 0,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._parse_stage(state)

        assert result["parsed_tree"] is not None
        assert result["progress_percent"] == 20
        assert result["current_stage"] == "parsing"
        assert "parser" in result["stats"]

    @pytest.mark.asyncio
    async def test_parse_stage_from_string(self):
        """Test parse stage with XML string."""
        orchestrator = ConversionOrchestrator()

        xml_string = """<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml">
            <body>
                <section class="chapter">
                    <h1>Test</h1>
                </section>
            </body>
        </html>
        """

        state: PipelineState = {
            "job_id": "test123",
            "input_path": None,
            "input_xml": xml_string,
            "output_path": None,
            "parsed_tree": None,
            "ci_tree": None,
            "classified_tree": None,
            "transformed_element": None,
            "validation_report": None,
            "metadata": {},
            "current_stage": "pending",
            "progress_percent": 0,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._parse_stage(state)

        assert result["parsed_tree"] is not None
        assert result["progress_percent"] == 20

    @pytest.mark.asyncio
    async def test_normalize_stage(self):
        """Test normalize stage."""
        orchestrator = ConversionOrchestrator()

        root = etree.Element("{http://www.w3.org/1999/xhtml}html")
        body = etree.SubElement(root, "{http://www.w3.org/1999/xhtml}body")
        section = etree.SubElement(body, "{http://www.w3.org/1999/xhtml}section")
        section.set("class", "chapter")

        tree = etree.ElementTree(root)

        state: PipelineState = {
            "job_id": "test123",
            "input_path": None,
            "input_xml": None,
            "output_path": None,
            "parsed_tree": tree,
            "ci_tree": None,
            "classified_tree": None,
            "transformed_element": None,
            "validation_report": None,
            "metadata": {},
            "current_stage": "parsing",
            "progress_percent": 20,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._normalize_stage(state)

        assert result["ci_tree"] is not None
        assert isinstance(result["ci_tree"], CINode)
        assert result["progress_percent"] == 35
        assert result["current_stage"] == "normalizing"

    @pytest.mark.asyncio
    async def test_classify_stage(self):
        """Test classify stage."""
        orchestrator = ConversionOrchestrator()

        ci_tree = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            source_classes=["chapter"],
        )

        state: PipelineState = {
            "job_id": "test123",
            "input_path": None,
            "input_xml": None,
            "output_path": None,
            "parsed_tree": None,
            "ci_tree": ci_tree,
            "classified_tree": None,
            "transformed_element": None,
            "validation_report": None,
            "metadata": {},
            "current_stage": "normalizing",
            "progress_percent": 35,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        # classify_all_async receives List[CINode] and returns Dict[str, NodeClassification]
        with patch.object(
            orchestrator.classifier, "classify_all_async", new_callable=AsyncMock
        ) as mock_classify:
            mock_classify.side_effect = _classify_list

            result = await orchestrator._classify_stage(state)

            assert result["classified_tree"] is not None
            assert result["progress_percent"] == 60
            assert result["current_stage"] == "classifying"
            assert mock_classify.called

    @pytest.mark.asyncio
    async def test_transform_stage(self, tmp_path):
        """Test transform stage."""
        orchestrator = ConversionOrchestrator()

        classified_tree = CINode(
            node_id="n001",
            node_type=NodeType.STRUCTURAL,
            source_tag="section",
            source_classes=["chapter"],
            source_attrs={"id": "IBC2024P1_Ch08"},
            target_element="level-1",
            role="chapter",
            disp_level="1",
        )

        output_file = tmp_path / "output.xml"

        state: PipelineState = {
            "job_id": "test123",
            "input_path": None,
            "input_xml": None,
            "output_path": str(output_file),
            "parsed_tree": None,
            "ci_tree": None,
            "classified_tree": classified_tree,
            "transformed_element": None,
            "validation_report": None,
            "metadata": {},
            "current_stage": "classifying",
            "progress_percent": 60,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._transform_stage(state)

        assert result["transformed_element"] is not None
        assert result["progress_percent"] == 80
        assert result["current_stage"] == "transforming"
        assert output_file.exists()

    @pytest.mark.asyncio
    async def test_enrich_stage(self):
        """Test enrich stage applies rules to the transformed element."""
        orchestrator = ConversionOrchestrator()

        # Build a minimal v2 element with a stray <p> outside <body>
        root = etree.Element(f"{{{ICC_NS}}}publication")
        level2 = etree.SubElement(root, f"{{{ICC_NS}}}level-2", {"id": "sec1"})
        etree.SubElement(level2, f"{{{ICC_NS}}}titlegroup")
        etree.SubElement(level2, f"{{{ICC_NS}}}p")   # stray — should get wrapped in <body>

        state: PipelineState = {
            "job_id": "test_enrich",
            "input_path": None,
            "input_xml": None,
            "output_path": None,
            "parsed_tree": None,
            "ci_tree": None,
            "classified_tree": None,
            "transformed_element": root,
            "validation_report": None,
            "metadata": {},
            "current_stage": "transforming",
            "progress_percent": 80,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._enrich_stage(state)

        assert result["transformed_element"] is not None
        assert result["progress_percent"] == 84
        assert result["current_stage"] == "enriching"
        assert "enricher" in result["stats"]
        # The stray <p> should now be wrapped in <body>
        body = level2.find(f"{{{ICC_NS}}}body")
        assert body is not None, "Enricher should have created <body>"

    @pytest.mark.asyncio
    async def test_validate_stage_success(self):
        """Test validate stage with successful validation."""
        orchestrator = ConversionOrchestrator()

        # Use the ICC namespace so the element matches what the pipeline produces
        root = etree.Element(f"{{{ICC_NS}}}publication")

        state: PipelineState = {
            "job_id": "test123",
            "input_path": None,
            "input_xml": None,
            "output_path": None,
            "parsed_tree": None,
            "ci_tree": None,
            "classified_tree": None,
            "transformed_element": root,
            "validation_report": None,
            "metadata": {},
            "current_stage": "enriching",
            "progress_percent": 84,
            "status": ConversionStatus.PENDING,
            "error": None,
            "stats": {},
            "job": None,
            "use_cache": False,
        }

        result = await orchestrator._validate_stage(state)

        assert result["validation_report"] is not None
        assert result["progress_percent"] == 100
        assert result["current_stage"] == "validating"
        # Completes with either COMPLETED or COMPLETED_WITH_WARNINGS
        assert result["status"] in [
            ConversionStatus.COMPLETED,
            ConversionStatus.COMPLETED_WITH_WARNINGS,
        ]

    @pytest.mark.asyncio
    async def test_convert_file_success(self, tmp_path):
        """Test full file conversion success."""
        input_file = tmp_path / "input.xml"
        input_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml" id="test_doc">
            <body>
                <section class="chapter">
                    <h1><span class="label">CHAPTER</span> <span class="number">1</span> <span class="chapter_title">TEST</span></h1>
                    <p>Test content</p>
                </section>
            </body>
        </html>
        """)

        output_file = tmp_path / "output.xml"
        orchestrator = ConversionOrchestrator(enable_validation=False)

        with patch.object(
            orchestrator.classifier, "classify_all_async", new_callable=AsyncMock
        ) as mock_classify:
            mock_classify.side_effect = _classify_list

            result = await orchestrator.convert_file(input_file, output_file)

            assert result["status"] == ConversionStatus.COMPLETED
            assert result["progress_percent"] == 100
            assert output_file.exists()
            assert orchestrator.stats["conversions_completed"] == 1

    @pytest.mark.asyncio
    async def test_convert_string_success(self, tmp_path):
        """Test full string conversion success."""
        xml_string = """<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml">
            <body>
                <section class="chapter">
                    <h1>Test</h1>
                </section>
            </body>
        </html>
        """

        output_file = tmp_path / "output.xml"
        orchestrator = ConversionOrchestrator(enable_validation=False)

        with patch.object(
            orchestrator.classifier, "classify_all_async", new_callable=AsyncMock
        ) as mock_classify:
            mock_classify.side_effect = _classify_list

            result = await orchestrator.convert_string(xml_string, output_file)

            assert result["status"] == ConversionStatus.COMPLETED
            assert result["progress_percent"] == 100

    @pytest.mark.asyncio
    async def test_convert_file_with_error(self, tmp_path):
        """Test conversion with error handling."""
        input_file = tmp_path / "nonexistent.xml"
        output_file = tmp_path / "output.xml"

        orchestrator = ConversionOrchestrator()

        with pytest.raises(OrchestratorError):
            await orchestrator.convert_file(input_file, output_file)

        assert orchestrator.stats["conversions_failed"] == 1

    def test_get_statistics(self):
        """Test statistics retrieval."""
        orchestrator = ConversionOrchestrator()

        stats = orchestrator.get_statistics()

        assert "conversions_started" in stats
        assert "conversions_completed" in stats
        assert "conversions_failed" in stats


class TestConvenienceFunctions:
    """Test convenience functions."""

    @pytest.mark.asyncio
    async def test_convert_xml_file(self, tmp_path):
        """Test convert_xml_file convenience function."""
        input_file = tmp_path / "input.xml"
        input_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml">
            <body>
                <section><h1>Test</h1></section>
            </body>
        </html>
        """)

        output_file = tmp_path / "output.xml"

        with patch("app.pipeline.orchestrator.AIClassifier") as MockClassifier:
            mock_instance = Mock()
            mock_instance.classify_all_async = AsyncMock(side_effect=_classify_list)
            mock_instance.get_statistics.return_value = {}
            MockClassifier.return_value = mock_instance

            result = await convert_xml_file(
                input_file, output_file, enable_validation=False
            )

            assert result["status"] == ConversionStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_convert_xml_string(self, tmp_path):
        """Test convert_xml_string convenience function."""
        xml_string = (
            "<html xmlns='http://www.w3.org/1999/xhtml'>"
            "<body><section><h1>Test</h1></section></body></html>"
        )

        with patch("app.pipeline.orchestrator.AIClassifier") as MockClassifier:
            mock_instance = Mock()
            mock_instance.classify_all_async = AsyncMock(side_effect=_classify_list)
            mock_instance.get_statistics.return_value = {}
            MockClassifier.return_value = mock_instance

            result = await convert_xml_string(xml_string, enable_validation=False)

            assert result["status"] == ConversionStatus.COMPLETED


class TestOrchestratorIntegration:
    """Integration tests for full pipeline."""

    @pytest.mark.asyncio
    async def test_full_pipeline_without_validation(self, tmp_path):
        """Test complete pipeline execution without validation."""
        input_file = tmp_path / "input.xml"
        input_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
        <html xmlns="http://www.w3.org/1999/xhtml" id="IBC2024P1">
            <body id="IBC2024P1_body">
                <section class="chapter" id="IBC2024P1_Ch08">
                    <h1>
                        <span class="label">CHAPTER</span>
                        <span class="number">8</span>
                        <span class="chapter_title">INTERIOR FINISHES</span>
                    </h1>
                    <section class="section" id="IBC2024P1_Ch08_Sec801">
                        <h2>
                            <span class="label">SECTION</span>
                            <span class="number">801</span>
                            <span class="section_title">GENERAL</span>
                        </h2>
                        <p>This chapter contains requirements for interior finishes.</p>
                    </section>
                </section>
            </body>
        </html>
        """)

        output_file = tmp_path / "output.xml"
        orchestrator = ConversionOrchestrator(enable_validation=False)

        with patch.object(
            orchestrator.classifier, "classify_all_async", new_callable=AsyncMock
        ) as mock_classify:
            mock_classify.side_effect = _classify_list

            result = await orchestrator.convert_file(input_file, output_file)

            assert result["status"] == ConversionStatus.COMPLETED
            assert result["progress_percent"] == 100
            assert output_file.exists()

            # Verify all stages ran
            assert "parser" in result["stats"]
            assert "normalizer" in result["stats"]
            assert "classifier" in result["stats"]
            assert "transformer" in result["stats"]
            assert "enricher" in result["stats"]   # Stage 5 must appear

            # Verify output is valid XML
            output_tree = etree.parse(str(output_file))
            assert output_tree is not None

            # Verify ICC namespace in output
            root = output_tree.getroot()
            assert ICC_NS in root.tag
