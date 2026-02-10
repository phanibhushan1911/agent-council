"""
Shared pytest fixtures for Agent Council tests.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.config import Settings
from app.schemas import AnalyzerResult, AnalyzerParsed, SourceItem


@pytest.fixture
def mock_settings() -> Settings:
    """Create mock settings for testing."""
    return Settings(
        openrouter_api_key="test-api-key",
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_app_url="http://localhost:5173",
        openrouter_app_name="AgentCouncilTest",
        council_default_models="model-a,model-b,model-c",
        max_models=5,
        request_timeout_seconds=30.0,
        allow_origins="*",
    )


@pytest.fixture
def sample_analyzer_result() -> AnalyzerResult:
    """Create a sample analyzer result for testing."""
    return AnalyzerResult(
        model="test-model/test-variant",
        ok=True,
        parsed=AnalyzerParsed(
            answer="This is a test answer",
            key_points=["Point 1", "Point 2", "Point 3"],
            assumptions=["Assumption 1"],
            uncertainties=["Uncertainty 1"],
            citations=["S1", "S2"],
        ),
        rawText='{"answer": "This is a test answer", "keyPoints": ["Point 1", "Point 2", "Point 3"]}',
        latencyMs=1500,
    )


@pytest.fixture
def sample_analyzer_result_failed() -> AnalyzerResult:
    """Create a failed analyzer result for testing."""
    return AnalyzerResult(
        model="failed-model/variant",
        ok=False,
        error="Connection timeout",
        latencyMs=5000,
    )


@pytest.fixture
def sample_sources() -> list[SourceItem]:
    """Create sample sources for testing."""
    return [
        SourceItem(
            id="S1",
            title="Test Source 1",
            url="https://example.com/source1",
            snippet="This is the first test source snippet.",
        ),
        SourceItem(
            id="S2",
            title="Test Source 2",
            url="https://example.com/source2",
            snippet="This is the second test source snippet.",
        ),
    ]


@pytest.fixture
def mock_openrouter_client():
    """Create a mock OpenRouter client."""
    client = MagicMock()
    client.chat_completion = AsyncMock(return_value='{"answer": "test", "keyPoints": []}')
    client.close = AsyncMock()
    return client
