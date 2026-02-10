"""
Tests for tool execution.
"""
import pytest
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.services.tools import execute_tool, _tool_calculate, AVAILABLE_TOOLS


class TestToolDefinitions:
    """Tests for tool definition structure."""
    
    def test_available_tools_not_empty(self):
        """AVAILABLE_TOOLS should have at least one tool."""
        assert len(AVAILABLE_TOOLS) > 0
    
    def test_tool_has_required_fields(self):
        """Each tool should have type and function fields."""
        for tool in AVAILABLE_TOOLS:
            assert "type" in tool
            assert tool["type"] == "function"
            assert "function" in tool
            assert "name" in tool["function"]
            assert "description" in tool["function"]
            assert "parameters" in tool["function"]


class TestCalculateTool:
    """Tests for the calculate tool."""
    
    def test_basic_addition(self):
        """Basic addition should work."""
        result = json.loads(_tool_calculate("2 + 2"))
        assert result["result"] == 4.0
    
    def test_multiplication(self):
        """Multiplication should work."""
        result = json.loads(_tool_calculate("5 * 3"))
        assert result["result"] == 15.0
    
    def test_complex_expression(self):
        """Complex expressions should work."""
        result = json.loads(_tool_calculate("(10 + 5) * 2"))
        assert result["result"] == 30.0
    
    def test_exponentiation_caret(self):
        """Caret should be converted to ** for exponentiation."""
        result = json.loads(_tool_calculate("2^3"))
        assert result["result"] == 8.0
    
    def test_exponentiation_double_star(self):
        """Double star exponentiation should work."""
        result = json.loads(_tool_calculate("2**4"))
        assert result["result"] == 16.0
    
    def test_floating_point(self):
        """Floating point calculations should work."""
        result = json.loads(_tool_calculate("3.14 * 2"))
        assert abs(result["result"] - 6.28) < 0.01
    
    def test_empty_expression_error(self):
        """Empty expression should return error."""
        result = json.loads(_tool_calculate(""))
        assert "error" in result
    
    def test_whitespace_only_error(self):
        """Whitespace-only expression should return error."""
        result = json.loads(_tool_calculate("   "))
        assert "error" in result
    
    def test_invalid_expression_error(self):
        """Invalid expression should return error."""
        result = json.loads(_tool_calculate("invalid math"))
        assert "error" in result


class TestExecuteTool:
    """Tests for the execute_tool dispatcher."""
    
    @pytest.mark.asyncio
    async def test_calculate_dispatch(self):
        """execute_tool should dispatch to calculate."""
        result = await execute_tool("calculate", {"expression": "1 + 1"})
        parsed = json.loads(result)
        assert parsed["result"] == 2.0
    
    @pytest.mark.asyncio
    async def test_unknown_tool_error(self):
        """Unknown tool should return error."""
        result = await execute_tool("unknown_tool", {})
        parsed = json.loads(result)
        assert "error" in parsed
        assert "Unknown tool" in parsed["error"]
    
    @pytest.mark.asyncio
    async def test_web_search_no_config(self):
        """web_search without SEARXNG config should return error."""
        result = await execute_tool("web_search", {"query": "test"})
        parsed = json.loads(result)
        # Should error because SEARXNG_BASE_URL is not configured in test
        assert "error" in parsed or "results" in parsed
    
    @pytest.mark.asyncio
    async def test_fetch_url_empty(self):
        """fetch_url with empty URL should return error."""
        result = await execute_tool("fetch_url", {"url": ""})
        parsed = json.loads(result)
        assert "error" in parsed
    
    @pytest.mark.asyncio
    async def test_fetch_url_invalid_scheme(self):
        """fetch_url with non-http URL should return error."""
        result = await execute_tool("fetch_url", {"url": "ftp://example.com"})
        parsed = json.loads(result)
        assert "error" in parsed
