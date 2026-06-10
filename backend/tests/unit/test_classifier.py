"""
Unit tests for AI classifier module.

Tests classification logic with mocked API calls.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
import json

from app.pipeline.classifier import AIClassifier, ClassifierError, classify_nodes
from app.models import CINode, NodeType, TitleInfo, NodeClassification


# Sample nodes for testing
@pytest.fixture
def sample_nodes():
    """Fixture providing sample CI nodes."""
    nodes = []
    
    # Chapter node
    chapter_node = CINode(
        node_id="n000001",
        node_type=NodeType.STRUCTURAL,
        source_tag="section",
        source_classes=["chapter"],
        nesting_level=1,
        title_info=TitleInfo(
            label="CHAPTER",
            number="8",
            title="INTERIOR FINISHES",
        ),
    )
    nodes.append(chapter_node)
    
    # Section node
    section_node = CINode(
        node_id="n000002",
        node_type=NodeType.STRUCTURAL,
        source_tag="section",
        source_classes=["section"],
        nesting_level=2,
        parent_id="n000001",
        title_info=TitleInfo(
            label="SECTION",
            number="801",
            title="GENERAL",
        ),
    )
    nodes.append(section_node)
    
    # Subsection node
    subsection_node = CINode(
        node_id="n000003",
        node_type=NodeType.STRUCTURAL,
        source_tag="div",
        source_classes=["subsection"],
        nesting_level=3,
        parent_id="n000002",
        text_content="This section establishes requirements...",
    )
    nodes.append(subsection_node)
    
    return nodes


@pytest.fixture
def sample_classification_response():
    """Fixture providing sample Claude API response."""
    return {
        "id": "msg_123",
        "type": "message",
        "role": "assistant",
        "content": [
            {
                "type": "text",
                "text": """```json
[
  {
    "node_id": "n000001",
    "target_element": "level-1",
    "role": "chapter",
    "disp_level": "1",
    "list_type": null,
    "table_role": null,
    "confidence": 0.95
  },
  {
    "node_id": "n000002",
    "target_element": "level-2",
    "role": "section",
    "disp_level": "2",
    "list_type": null,
    "table_role": null,
    "confidence": 0.92
  },
  {
    "node_id": "n000003",
    "target_element": "level-3",
    "role": "subsection",
    "disp_level": "3",
    "list_type": null,
    "table_role": null,
    "confidence": 0.88
  }
]
```"""
            }
        ],
        "usage": {
            "input_tokens": 500,
            "output_tokens": 150,
        },
    }


class TestAIClassifier:
    """Tests for AI classifier."""
    
    def test_initialization(self):
        """Test classifier initialization."""
        classifier = AIClassifier()
        
        assert classifier.api_key is not None
        assert classifier.model is not None
        assert classifier.max_tokens > 0
        assert classifier.total_api_calls == 0
        assert classifier.total_tokens_used == 0
    
    def test_prepare_classification_request(self, sample_nodes):
        """Test preparing classification request."""
        classifier = AIClassifier()
        request = classifier.prepare_classification_request(sample_nodes)
        
        assert len(request.nodes) == 3
        
        # Check first element
        elem = request.nodes[0]
        assert elem["node_id"] == "n000001"
        assert elem["source_tag"] == "section"
        assert "chapter" in elem["source_classes"]
        assert elem["title_info"] is not None
        assert elem["title_info"]["label"] == "CHAPTER"
    
    def test_extract_json_from_response(self):
        """Test extracting JSON from Claude response."""
        classifier = AIClassifier()
        
        # Test with markdown code block
        response_with_markdown = """Here are the classifications:

```json
[
  {"node_id": "n001", "target_element": "level-1", "role": "chapter", "disp_level": 1, "list_type": null, "table_role": null, "classification_confidence": 0.9}
]
```
"""
        result = classifier._extract_json_from_response(response_with_markdown)
        assert len(result) == 1
        assert result[0]["node_id"] == "n001"
        
        # Test with raw JSON
        response_raw = '[{"node_id": "n002", "target_element": "level-2", "role": "section", "disp_level": 2, "list_type": null, "table_role": null, "classification_confidence": 0.85}]'
        result = classifier._extract_json_from_response(response_raw)
        assert len(result) == 1
        assert result[0]["node_id"] == "n002"
    
    def test_extract_json_invalid(self):
        """Test JSON extraction with invalid response."""
        classifier = AIClassifier()
        
        with pytest.raises(ClassifierError):
            classifier._extract_json_from_response("No JSON here!")
    
    @pytest.mark.asyncio
    async def test_classify_batch_async(self, sample_nodes, sample_classification_response):
        """Test async batch classification with mocked API."""
        classifier = AIClassifier()

        # Mock OpenAI-compatible response
        in_tokens = sample_classification_response["usage"]["input_tokens"]
        out_tokens = sample_classification_response["usage"]["output_tokens"]
        mock_response = Mock()
        mock_response.usage.prompt_tokens = in_tokens
        mock_response.usage.completion_tokens = out_tokens
        mock_response.usage.total_tokens = in_tokens + out_tokens
        mock_choice = Mock()
        mock_choice.message.content = sample_classification_response["content"][0]["text"]
        mock_response.choices = [mock_choice]

        with patch.object(classifier.async_client.chat.completions, 'create', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            # Classify batch
            results = await classifier.classify_batch_async(sample_nodes)

            # Verify results
            assert len(results) == 3
            assert results[0].node_id == "n000001"
            assert results[0].target_element == "level-1"
            assert results[0].role == "chapter"
            assert results[0].disp_level == "1"
            assert results[0].confidence == 0.95

            # Verify API call made
            assert mock_create.called
            assert classifier.total_api_calls == 1
            assert classifier.total_tokens_used == 650

    def test_classify_batch_sync(self, sample_nodes, sample_classification_response):
        """Test synchronous batch classification."""
        classifier = AIClassifier()

        # Mock OpenAI-compatible response
        in_tokens = sample_classification_response["usage"]["input_tokens"]
        out_tokens = sample_classification_response["usage"]["output_tokens"]
        mock_response = Mock()
        mock_response.usage.prompt_tokens = in_tokens
        mock_response.usage.completion_tokens = out_tokens
        mock_response.usage.total_tokens = in_tokens + out_tokens
        mock_choice = Mock()
        mock_choice.message.content = sample_classification_response["content"][0]["text"]
        mock_response.choices = [mock_choice]

        with patch.object(classifier.async_client.chat.completions, 'create', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            # Classify batch (sync wrapper)
            results = classifier.classify_batch(sample_nodes)

            assert len(results) == 3
            assert results[0].node_id == "n000001"
    
    def test_apply_classifications(self, sample_nodes):
        """Test applying classifications to CI tree."""
        classifier = AIClassifier()
        
        # Build simple tree
        root = sample_nodes[0]
        root.children = [sample_nodes[1]]
        sample_nodes[1].children = [sample_nodes[2]]
        
        # Create mock classifications
        classifications = {
            "n000001": NodeClassification(
                node_id="n000001",
                target_element="level-1",
                role="chapter",
                disp_level="1",
                confidence=0.95,
            ),
            "n000002": NodeClassification(
                node_id="n000002",
                target_element="level-2",
                role="section",
                disp_level="2",
                confidence=0.92,
            ),
            "n000003": NodeClassification(
                node_id="n000003",
                target_element="level-3",
                role="subsection",
                disp_level="3",
                confidence=0.88,
            ),
        }
        
        # Apply classifications
        updated_count = classifier.apply_classifications(root, classifications)
        
        assert updated_count == 3
        assert root.target_element == "level-1"
        assert root.role == "chapter"
        assert root.disp_level == "1"
        assert sample_nodes[1].target_element == "level-2"
        assert sample_nodes[2].target_element == "level-3"
    
    def test_get_statistics(self):
        """Test getting classifier statistics."""
        classifier = AIClassifier()
        
        # Simulate some usage
        classifier.total_api_calls = 5
        classifier.total_tokens_used = 2500
        classifier.total_cost = 0.25
        
        stats = classifier.get_statistics()
        
        assert stats["total_api_calls"] == 5
        assert stats["total_tokens_used"] == 2500
        assert stats["total_cost"] == 0.25
        assert stats["average_tokens_per_call"] == 500
    
    @pytest.mark.asyncio
    async def test_classify_all_async_batching(self, sample_classification_response):
        """Test classify_all splits into multiple batches (65 nodes > batch_size=60)."""
        # 65 nodes forces 2 batches regardless of the current batch_size=60 default
        nodes = [
            CINode(
                node_id=f"n{i:06d}",
                node_type=NodeType.STRUCTURAL,
                source_tag="section",
                nesting_level=1,
            )
            for i in range(65)
        ]

        classifier = AIClassifier()
        
        # Mock OpenAI-compatible client
        call_count = 0

        # batch_size=60: first call gets nodes 0-59, second call gets nodes 60-64
        BATCH_SIZE = 60

        def create_response(batch_size, start_idx):
            classifications = [
                {
                    "node_id": f"n{start_idx + i:06d}",
                    "target_element": "level-1",
                    "role": "chapter",
                    "disp_level": "1",
                    "list_type": None,
                    "table_role": None,
                    "confidence": 0.9,
                }
                for i in range(batch_size)
            ]
            return f"```json\n{json.dumps(classifications)}\n```"

        async def mock_create(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            batch_size = BATCH_SIZE if call_count == 1 else (65 - BATCH_SIZE)
            start_idx = (call_count - 1) * BATCH_SIZE
            mock_response = Mock()
            mock_response.usage.prompt_tokens = 500
            mock_response.usage.completion_tokens = 150
            mock_response.usage.total_tokens = 650
            mock_choice = Mock()
            mock_choice.message.content = create_response(batch_size, start_idx)
            mock_response.choices = [mock_choice]
            return mock_response

        with patch.object(classifier.async_client.chat.completions, 'create', new_callable=AsyncMock) as mock_api:
            mock_api.side_effect = mock_create

            results = await classifier.classify_all_async(nodes)

            # 65 nodes with batch_size=60 → exactly 2 API calls
            assert call_count == 2
            assert len(results) == 65


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
