"""
Tests for consensus extraction (agreements/disagreements).
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.council import (
    extract_agreements_disagreements,
    parse_consensus_from_text,
    clean_synthesis_text,
)
from app.schemas import AnalyzerResult, AnalyzerParsed


class TestParseConsensusFromText:
    """Tests for parsing <analysis> blocks from synthesis text."""
    
    def test_parse_valid_analysis_block(self):
        """Valid analysis block should be parsed."""
        text = '''This is the synthesis answer.

<analysis>
{
    "agreements": [
        {"finding": "All agree on X", "evidence": "Mentioned by all", "models": ["A", "B"]}
    ],
    "disagreements": [
        {"topic": "Y approach", "modelViews": {"A": "Use method 1", "B": "Use method 2"}, "explanation": "Different philosophies"}
    ]
}
</analysis>'''
        
        agreements, disagreements = parse_consensus_from_text(text)
        
        assert len(agreements) == 1
        assert agreements[0]["finding"] == "All agree on X"
        assert len(disagreements) == 1
        assert disagreements[0]["topic"] == "Y approach"
    
    def test_parse_missing_analysis_block(self):
        """Text without analysis block should return empty lists."""
        text = "Just a regular synthesis with no analysis block."
        agreements, disagreements = parse_consensus_from_text(text)
        
        assert agreements == []
        assert disagreements == []
    
    def test_parse_malformed_json_in_block(self):
        """Malformed JSON in analysis block should return empty lists."""
        text = '<analysis>not valid json</analysis>'
        agreements, disagreements = parse_consensus_from_text(text)
        
        assert agreements == []
        assert disagreements == []


class TestCleanSynthesisText:
    """Tests for cleaning synthesis text."""
    
    def test_removes_analysis_block(self):
        """Analysis block should be stripped from synthesis."""
        text = 'The answer is 42.<analysis>{"agreements": []}</analysis>'
        result = clean_synthesis_text(text)
        
        assert result == "The answer is 42."
        assert "<analysis>" not in result
    
    def test_preserves_text_without_block(self):
        """Text without analysis block should be unchanged."""
        text = "Normal synthesis text."
        result = clean_synthesis_text(text)
        
        assert result == "Normal synthesis text."


class TestExtractAgreementsDisagreements:
    """Tests for heuristic agreement/disagreement extraction."""
    
    @pytest.fixture
    def three_agreeing_results(self):
        """Create three analyzer results that agree."""
        base_points = ["Python is popular", "JavaScript is versatile"]
        return [
            AnalyzerResult(
                model="model-a",
                ok=True,
                parsed=AnalyzerParsed(
                    answer="Python and JS are great",
                    key_points=base_points,
                    assumptions=[],
                    uncertainties=[],
                    citations=[],
                ),
                latencyMs=1000,
            ),
            AnalyzerResult(
                model="model-b",
                ok=True,
                parsed=AnalyzerParsed(
                    answer="Python and JS are excellent",
                    key_points=base_points,
                    assumptions=[],
                    uncertainties=[],
                    citations=[],
                ),
                latencyMs=1200,
            ),
            AnalyzerResult(
                model="model-c",
                ok=True,
                parsed=AnalyzerParsed(
                    answer="Both languages are good",
                    key_points=base_points + ["TypeScript extends JS"],
                    assumptions=[],
                    uncertainties=[],
                    citations=[],
                ),
                latencyMs=1100,
            ),
        ]
    
    @pytest.fixture
    def disagreeing_results(self):
        """Create analyzer results that disagree."""
        return [
            AnalyzerResult(
                model="model-a",
                ok=True,
                parsed=AnalyzerParsed(
                    answer="Use Python for this task",
                    key_points=["Python is best for data science"],
                    assumptions=[],
                    uncertainties=["Performance might be an issue"],
                    citations=[],
                ),
                latencyMs=1000,
            ),
            AnalyzerResult(
                model="model-b",
                ok=True,
                parsed=AnalyzerParsed(
                    answer="Use JavaScript for this task",
                    key_points=["JavaScript is best for web"],
                    assumptions=[],
                    uncertainties=[],
                    citations=[],
                ),
                latencyMs=1200,
            ),
        ]
    
    def test_prioritizes_ai_extracted_consensus(self):
        """AI-extracted consensus from synthesis text should be prioritized."""
        synthesis_text = '''Answer summary.
<analysis>
{
    "agreements": [{"finding": "AI found this", "evidence": "Test", "models": ["A"]}],
    "disagreements": []
}
</analysis>'''
        
        results = [
            AnalyzerResult(
                model="model-a",
                ok=True,
                parsed=AnalyzerParsed(answer="Test", key_points=[], assumptions=[], uncertainties=[], citations=[]),
                latencyMs=1000,
            ),
        ]
        
        agreements, disagreements = extract_agreements_disagreements(results, synthesis_text)
        
        assert len(agreements) == 1
        assert agreements[0]["finding"] == "AI found this"
    
    def test_fewer_than_two_results_returns_empty(self):
        """Less than 2 successful results should return empty lists."""
        results = [
            AnalyzerResult(model="only-one", ok=True, parsed=AnalyzerParsed(
                answer="Solo", key_points=[], assumptions=[], uncertainties=[], citations=[]
            ), latencyMs=1000),
        ]
        
        agreements, disagreements = extract_agreements_disagreements(results)
        
        assert agreements == []
        assert disagreements == []
    
    def test_failed_results_excluded(self):
        """Failed analyzer results should be excluded."""
        results = [
            AnalyzerResult(model="ok-1", ok=True, parsed=AnalyzerParsed(
                answer="Good", key_points=["Point"], assumptions=[], uncertainties=[], citations=[]
            ), latencyMs=1000),
            AnalyzerResult(model="failed", ok=False, error="Timeout", latencyMs=5000),
        ]
        
        agreements, disagreements = extract_agreements_disagreements(results)
        
        # Only one successful result, so empty
        assert agreements == []
        assert disagreements == []
