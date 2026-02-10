"""
Tool definitions and execution for Agent Council.

This module provides:
1. AVAILABLE_TOOLS - OpenAI-compatible tool definitions
2. execute_tool() - Dispatcher for executing tools by name
3. Individual tool implementations (web_search, fetch_url, etc.)
"""
from __future__ import annotations

import json
import re
from html import unescape
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings


# ============================================================================
# TOOL DEFINITIONS (OpenAI-compatible format)
# ============================================================================

AVAILABLE_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for current information on a topic. Use this when you need recent data, news, or facts you're uncertain about.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to find information about"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch and read the content of a specific URL. Use this when you need to deep-dive into a particular source.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The URL to fetch content from"
                    }
                },
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Evaluate a mathematical expression. Use this for calculations that require precision.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "A mathematical expression to evaluate, e.g. '2 + 2 * 3' or 'sqrt(16)'"
                    }
                },
                "required": ["expression"]
            }
        }
    }
]


# ============================================================================
# TOOL EXECUTOR
# ============================================================================

async def execute_tool(name: str, arguments: dict[str, Any]) -> str:
    """
    Execute a tool by name with the given arguments.
    Returns a string result that can be passed back to the model.
    """
    if name == "web_search":
        return await _tool_web_search(arguments.get("query", ""))
    elif name == "fetch_url":
        return await _tool_fetch_url(arguments.get("url", ""))
    elif name == "calculate":
        return _tool_calculate(arguments.get("expression", ""))
    else:
        return json.dumps({"error": f"Unknown tool: {name}"})


# ============================================================================
# TOOL IMPLEMENTATIONS
# ============================================================================

async def _tool_web_search(query: str) -> str:
    """
    Search the web using SearxNG and return formatted results.
    """
    settings = get_settings()
    
    if not settings.searxng_base_url:
        return json.dumps({
            "error": "Web search is not configured. Set SEARXNG_BASE_URL environment variable."
        })
    
    if not query.strip():
        return json.dumps({"error": "Empty search query"})
    
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(settings.source_fetch_timeout_seconds)) as client:
            response = await client.get(
                f"{settings.searxng_base_url.rstrip('/')}/search",
                params={"q": query, "format": "json"},
            )
            response.raise_for_status()
            payload = response.json()
            
            results = []
            for item in payload.get("results", [])[:5]:  # Top 5 results
                results.append({
                    "title": item.get("title", "")[:100],
                    "url": item.get("url", ""),
                    "snippet": item.get("content", "")[:300]
                })
            
            if not results:
                return json.dumps({"message": "No results found", "results": []})
                
            return json.dumps({"results": results})
            
    except Exception as e:
        return json.dumps({"error": f"Search failed: {str(e)}"})


async def _tool_fetch_url(url: str) -> str:
    """
    Fetch content from a URL and return extracted text.
    """
    settings = get_settings()
    
    if not url.strip():
        return json.dumps({"error": "Empty URL"})
    
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return json.dumps({"error": "Invalid URL format"})
    
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(settings.source_fetch_timeout_seconds)) as client:
            response = await client.get(
                url,
                follow_redirects=True,
                headers={"User-Agent": "AgentCouncil/0.1 (+local)"},
            )
            
            if response.status_code >= 400:
                return json.dumps({"error": f"HTTP {response.status_code}"})
            
            content_type = response.headers.get("content-type", "").lower()
            body = response.text[:100000]  # Limit to 100KB
            
            # Extract text from HTML
            if "html" in content_type or "<html" in body[:500].lower():
                text = _strip_html(body)
            else:
                text = re.sub(r"\s+", " ", body).strip()
            
            # Truncate to reasonable size for model context
            text = text[:settings.max_source_chars]
            
            return json.dumps({
                "url": url,
                "content": text,
                "truncated": len(text) >= settings.max_source_chars
            })
            
    except Exception as e:
        return json.dumps({"error": f"Fetch failed: {str(e)}"})


def _tool_calculate(expression: str) -> str:
    """
    Safely evaluate a mathematical expression using numexpr.
    
    numexpr is a safe alternative to eval() that only supports
    mathematical operations and cannot execute arbitrary code.
    """
    if not expression.strip():
        return json.dumps({"error": "Empty expression"})
    
    try:
        import numexpr as ne
        import math
        
        # Preprocess: replace ^ with ** for exponentiation
        sanitized = expression.replace("^", "**")
        
        # numexpr supports basic math operations safely
        # For functions like sqrt, sin, cos - we need to handle them
        # numexpr has built-in support for these
        result = ne.evaluate(sanitized)
        
        # Convert numpy types to Python types for JSON serialization
        if hasattr(result, 'item'):
            result = result.item()
        
        return json.dumps({"expression": expression, "result": float(result)})
        
    except ImportError:
        # Fallback to safe restricted eval if numexpr not available
        import math
        allowed_names = {
            "abs": abs, "round": round, "min": min, "max": max,
            "pow": pow, "sqrt": math.sqrt, "sin": math.sin,
            "cos": math.cos, "tan": math.tan, "log": math.log,
            "log10": math.log10, "exp": math.exp, "pi": math.pi, "e": math.e,
        }
        try:
            sanitized = expression.replace("^", "**")
            result = eval(sanitized, {"__builtins__": {}}, allowed_names)
            return json.dumps({"expression": expression, "result": result})
        except Exception as e:
            return json.dumps({"error": f"Calculation failed: {str(e)}"})
        
    except Exception as e:
        return json.dumps({"error": f"Calculation failed: {str(e)}"})


# ============================================================================
# HELPERS
# ============================================================================

def _strip_html(html: str) -> str:
    """Strip HTML tags and normalize whitespace."""
    no_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    no_tags = re.sub(r"<[^>]+>", " ", no_scripts)
    compact = re.sub(r"\s+", " ", no_tags)
    return unescape(compact).strip()
