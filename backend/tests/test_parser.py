"""
Tests for JSON parsing utilities in council module.
"""
import pytest
import json
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.council import _parse_analyzer_json
from app.schemas import AnalyzerParsed


class TestParseAnalyzerJson:
    """Tests for _parse_analyzer_json function."""
    
    def test_parse_valid_json(self):
        """Valid JSON should parse successfully."""
        content = json.dumps({
            "answer": "This is the answer",
            "keyPoints": ["Point 1", "Point 2"],
            "assumptions": ["Assumption 1"],
            "uncertainties": [],
            "citations": ["S1"]
        })
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert result.answer == "This is the answer"
        assert result.key_points == ["Point 1", "Point 2"]
        assert result.assumptions == ["Assumption 1"]
        assert result.uncertainties == []
        assert result.citations == ["S1"]
    
    def test_parse_minimal_json(self):
        """JSON with only required 'answer' field should work."""
        content = '{"answer": "Simple answer"}'
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert result.answer == "Simple answer"
        assert result.key_points == []  # Default empty list
    
    def test_parse_json_in_markdown_block(self):
        """JSON wrapped in ```json code blocks should parse."""
        content = '''Some text before
```json
{"answer": "Markdown wrapped", "keyPoints": ["A"]}
```
Some text after'''
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert result.answer == "Markdown wrapped"
        assert result.key_points == ["A"]
    
    def test_parse_json_in_plain_code_block(self):
        """JSON wrapped in plain ``` code blocks should parse."""
        content = '''Here is the result:
```
{"answer": "Plain block", "keyPoints": []}
```
'''
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert result.answer == "Plain block"
    
    def test_parse_json_with_extra_text(self):
        """JSON with text before/after should be extracted."""
        content = '''I think the answer is:
{"answer": "Extracted answer", "keyPoints": ["Point"]}
That's my analysis.'''
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert result.answer == "Extracted answer"
    
    def test_parse_empty_string_returns_none(self):
        """Empty string should return None."""
        result = _parse_analyzer_json("")
        assert result is None
    
    def test_parse_whitespace_only_returns_none(self):
        """Whitespace-only string should return None."""
        result = _parse_analyzer_json("   \n\t  ")
        assert result is None
    
    def test_parse_invalid_json_returns_none(self):
        """Invalid JSON should return None."""
        result = _parse_analyzer_json("This is not JSON at all")
        assert result is None
    
    def test_parse_json_missing_answer_returns_none(self):
        """JSON without required 'answer' field should return None."""
        content = '{"keyPoints": ["Point 1"]}'
        result = _parse_analyzer_json(content)
        assert result is None
    
    def test_parse_nested_json(self):
        """JSON with complex nested structure should parse."""
        content = json.dumps({
            "answer": "Complex answer with special chars: 'quotes' and \"double quotes\"",
            "keyPoints": ["Point with: colons", "Point with, commas"],
            "assumptions": [],
            "uncertainties": ["Maybe?"],
            "citations": []
        })
        result = _parse_analyzer_json(content)
        
        assert result is not None
        assert "special chars" in result.answer
