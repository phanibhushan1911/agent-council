from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass

from app.schemas import AnalyzerParsed, AnalyzerResult, CouncilRequest, SourceItem, SynthesisResult
from app.services.openrouter import OpenRouterClient, ToolCallRequest
from app.services.tools import AVAILABLE_TOOLS, execute_tool


ANALYZER_SYSTEM_PROMPT = """You are one member of a model council.
Return strict JSON only with keys:
- answer (string)
- keyPoints (array of strings)
- assumptions (array of strings)
- uncertainties (array of strings)
- citations (array of strings)
No markdown, no code fences, and no extra keys."""

ANALYZER_GROUNDED_EXTENSION = """Use only provided sources when citing evidence.
Citations must be source IDs like S1, S2.
If evidence is insufficient, explicitly mention uncertainty."""

SYNTHESIS_SYSTEM_PROMPT = """You are the council synthesizer.
Create one final answer from multiple model outputs.
Keep it concise and practical.

At the very end of your response, after your final answer, provide a structured analysis of agreements and disagreements between the models in a JSON-like block delimited by <analysis> and </analysis> tags.

The JSON inside the tags must follow this structure:
{
  "agreements": [
    {
      "finding": "Short description of the common point",
      "evidence": "Brief explanation of why models agree",
      "models": ["Model Label 1", "Model Label 2"]
    }
  ],
  "disagreements": [
    {
      "topic": "Specific area of divergence",
      "modelViews": {
        "Model Label 1": "Full sentence describing this model's specific viewpoint",
        "Model Label 2": "Full sentence describing this model's specific viewpoint"
      },
      "explanation": "Brief summary of why they likely differ"
    }
  ]
}

Ensure the analysis section is comprehensive and objectively reflects the council's diverse perspectives."""


@dataclass
class CouncilRun:
    sources: list[SourceItem]
    analyzers: list[AnalyzerResult]
    synthesis: SynthesisResult
    warnings: list[str]


async def run_council(
    *,
    client: OpenRouterClient,
    request: CouncilRequest,
    models: list[str],
    synthesis_model: str,
    sources: list[SourceItem] | None = None,
) -> CouncilRun:
    source_list = sources or []
    analyzer_tasks = [
        analyze_with_model(
            client=client,
            model=model,
            prompt=request.prompt,
            sources=source_list,
            temperature=request.generation.temperature,
            max_tokens=request.generation.max_tokens,
        )
        for model in models
    ]
    analyzers = await asyncio.gather(*analyzer_tasks)
    synthesis = await synthesize(
        client=client,
        model=synthesis_model,
        prompt=request.prompt,
        analyzer_results=analyzers,
        sources=source_list,
        temperature=request.generation.temperature,
        max_tokens=request.generation.max_tokens,
    )
    warnings: list[str] = []
    failed_models = [result.model for result in analyzers if not result.ok]
    if failed_models:
        warnings.append(f"Some analyzers failed: {', '.join(failed_models)}")
    return CouncilRun(sources=source_list, analyzers=analyzers, synthesis=synthesis, warnings=warnings)


async def analyze_with_model_stream(
    *,
    client: OpenRouterClient,
    model: str,
    prompt: str,
    sources: list[SourceItem],
    temperature: float,
    max_tokens: int,
):
    """
    Streaming version of analyze_with_model.
    Yields (chunk, type) tuples.
    Final yield is the completed AnalyzerResult.
    """
    started = time.perf_counter()
    full_text = ""
    try:
        grounded_context = _build_source_context(sources)
        instructions = ANALYZER_SYSTEM_PROMPT
        if grounded_context:
            instructions = f"{ANALYZER_SYSTEM_PROMPT}\n{ANALYZER_GROUNDED_EXTENSION}"
        
        full_prompt = f"{instructions}\n\nTask:\n{prompt}"
        if grounded_context:
            full_prompt = f"{instructions}\n\nSources:\n{grounded_context}\n\nTask:\n{prompt}"

        async for chunk, chunk_type in client.chat_completion_stream(
            model=model,
            messages=[{"role": "user", "content": full_prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
        ):
            full_text += chunk
            yield chunk, chunk_type
            
        # Complete
        parsed = _parse_analyzer_json(full_text)
        ok = parsed is not None
        error_msg = None
        if not ok:
            if not full_text.strip():
                error_msg = "Model produced no content."
            else:
                error_msg = "Model output was not in the expected JSON format."
                
        yield AnalyzerResult(
            model=model,
            ok=ok,
            parsed=parsed,
            rawText=full_text,
            error=error_msg,
            latencyMs=int((time.perf_counter() - started) * 1000),
        )
    except Exception as error:
        yield AnalyzerResult(
            model=model,
            ok=False,
            error=str(error),
            rawText=full_text,
            latencyMs=int((time.perf_counter() - started) * 1000),
        )


async def analyze_with_model_stream_with_tools(
    *,
    client: OpenRouterClient,
    model: str,
    prompt: str,
    sources: list[SourceItem],
    temperature: float,
    max_tokens: int,
    enable_tools: bool = True,
):
    """
    Streaming analysis with tool-calling support.
    
    Yields:
        - (chunk, type) for content tokens
        - ("tool_call", tool_name, tool_args, tool_result) when a tool is called
        - AnalyzerResult when complete
    """
    started = time.perf_counter()
    full_text = ""
    tool_calls_made: list[dict] = []
    
    try:
        grounded_context = _build_source_context(sources)
        instructions = ANALYZER_SYSTEM_PROMPT
        if grounded_context:
            instructions = f"{ANALYZER_SYSTEM_PROMPT}\n{ANALYZER_GROUNDED_EXTENSION}"
        
        full_prompt = f"{instructions}\n\nTask:\n{prompt}"
        if grounded_context:
            full_prompt = f"{instructions}\n\nSources:\n{grounded_context}\n\nTask:\n{prompt}"
        
        # Initial messages
        messages: list[dict] = [{"role": "user", "content": full_prompt}]
        
        # Tool selection - only if enabled
        tools = AVAILABLE_TOOLS if enable_tools else []
        
        # Agentic loop - max 5 iterations to prevent infinite loops
        max_iterations = 5
        iteration = 0
        
        while iteration < max_iterations:
            iteration += 1
            iteration_text = ""
            tool_calls_this_round: list[ToolCallRequest] = []
            
            async for item in client.chat_completion_stream_with_tools(
                model=model,
                messages=messages,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                if item[0] == "content":
                    # Content token: (kind, text, delta_type)
                    _, text, delta_type = item
                    iteration_text += text
                    full_text += text
                    yield text, delta_type
                    
                elif item[0] == "tool_calls":
                    # Tool calls requested: (kind, list[ToolCallRequest])
                    tool_calls_this_round = item[1]
                    
                elif item[0] == "done":
                    pass  # Stream finished
            
            # If no tool calls, we're done
            if not tool_calls_this_round:
                break
            
            # Append assistant response (with tool calls) to messages
            assistant_msg: dict = {"role": "assistant"}
            if iteration_text:
                assistant_msg["content"] = iteration_text
            assistant_msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)}
                }
                for tc in tool_calls_this_round
            ]
            messages.append(assistant_msg)
            
            # Execute each tool and append results
            for tc in tool_calls_this_round:
                tool_result = await execute_tool(tc.name, tc.arguments)
                tool_calls_made.append({
                    "name": tc.name,
                    "arguments": tc.arguments,
                    "result": tool_result[:500]  # Truncate for display
                })
                
                # Yield tool call event for UI
                yield ("tool_call", tc.name, tc.arguments, tool_result[:500])
                
                # Append tool result to messages
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": tool_result
                })
        
        # Parse final result
        parsed = _parse_analyzer_json(full_text)
        ok = parsed is not None
        error_msg = None
        if not ok:
            if not full_text.strip():
                error_msg = "Model produced no content."
            else:
                error_msg = "Model output was not in the expected JSON format."
        
        yield AnalyzerResult(
            model=model,
            ok=ok,
            parsed=parsed,
            rawText=full_text,
            error=error_msg,
            latencyMs=int((time.perf_counter() - started) * 1000),
            toolCalls=tool_calls_made if tool_calls_made else None,
        )
        
    except Exception as error:
        yield AnalyzerResult(
            model=model,
            ok=False,
            error=str(error),
            rawText=full_text,
            latencyMs=int((time.perf_counter() - started) * 1000),
        )


async def analyze_with_model(
    *,
    client: OpenRouterClient,
    model: str,
    prompt: str,
    sources: list[SourceItem],
    temperature: float,
    max_tokens: int,
) -> AnalyzerResult:
    started = time.perf_counter()
    try:
        grounded_context = _build_source_context(sources)
        instructions = ANALYZER_SYSTEM_PROMPT
        if grounded_context:
            instructions = f"{ANALYZER_SYSTEM_PROMPT}\n{ANALYZER_GROUNDED_EXTENSION}"
        
        # Merge instructions into user prompt for better compatibility with free models
        full_prompt = f"{instructions}\n\nTask:\n{prompt}"
        if grounded_context:
            full_prompt = f"{instructions}\n\nSources:\n{grounded_context}\n\nTask:\n{prompt}"

        content = await client.chat_completion(
            model=model,
            messages=[
                {"role": "user", "content": full_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        parsed = _parse_analyzer_json(content)
        return AnalyzerResult(
            model=model,
            ok=True,
            parsed=parsed,
            rawText=content,
            latencyMs=int((time.perf_counter() - started) * 1000),
        )
    except Exception as error:
        return AnalyzerResult(
            model=model,
            ok=False,
            error=str(error),
            latencyMs=int((time.perf_counter() - started) * 1000),
        )


async def synthesize(
    *,
    client: OpenRouterClient,
    model: str,
    prompt: str,
    analyzer_results: list[AnalyzerResult],
    sources: list[SourceItem],
    temperature: float,
    max_tokens: int,
) -> SynthesisResult:
    started = time.perf_counter()
    user_message = build_synthesis_user_message(prompt=prompt, analyzer_results=analyzer_results, sources=sources)
    # Merge synthesis instructions into user prompt
    full_prompt = f"{SYNTHESIS_SYSTEM_PROMPT}\n\n{user_message}"
    try:
        content = await client.chat_completion(
            model=model,
            messages=[
                {"role": "user", "content": full_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return SynthesisResult(
            model=model,
            ok=True,
            text=content.strip(),
            latencyMs=int((time.perf_counter() - started) * 1000),
        )
    except Exception as error:
        fallback = fallback_synthesis_text(analyzer_results)
        return SynthesisResult(
            model=model,
            ok=False,
            text=fallback,
            error=str(error),
            latencyMs=int((time.perf_counter() - started) * 1000),
        )


def build_synthesis_messages(
    *,
    prompt: str,
    analyzer_results: list[AnalyzerResult],
    sources: list[SourceItem],
) -> list[dict[str, str]]:
    user_message = build_synthesis_user_message(
        prompt=prompt,
        analyzer_results=analyzer_results,
        sources=sources,
    )
    full_prompt = f"{SYNTHESIS_SYSTEM_PROMPT}\n\n{user_message}"
    return [
        {
            "role": "user",
            "content": full_prompt,
        },
    ]


def _parse_analyzer_json(content: str) -> Optional[AnalyzerParsed]:
    """Extremely robust parsing of model-generated JSON."""
    if not content:
        return None
        
    candidate = content.strip()
    
    # 1. Try direct parsing
    try:
        return AnalyzerParsed.model_validate(json.loads(candidate))
    except Exception:
        pass
        
    # 2. Try stripping markdown JSON blocks
    # Look for any block starting with ```json and ending with ```
    import re
    json_match = re.search(r"```json\s*(\{.*?\})\s*```", candidate, re.DOTALL)
    if not json_match:
        # Try just ``` blocks
        json_match = re.search(r"```\s*(\{.*?\})\s*```", candidate, re.DOTALL)
        
    if json_match:
        try:
            return AnalyzerParsed.model_validate(json.loads(json_match.group(1)))
        except Exception:
            pass
            
    # 3. Last ditch: try finding the first '{' and last '}'
    try:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end != -1 and end > start:
            json_str = candidate[start : end + 1]
            return AnalyzerParsed.model_validate(json.loads(json_str))
    except Exception:
        pass
        
    return None


def _build_council_dump(results: list[AnalyzerResult]) -> str:
    rows: list[dict[str, object]] = []
    for result in results:
        rows.append(
            {
                "model": result.model.split("/")[-1].split(":")[0],  # Use short name
                "ok": result.ok,
                "parsed": result.parsed.model_dump(by_alias=True) if result.parsed else None,
                "error": result.error,
            }
        )
    return json.dumps(rows, ensure_ascii=True, indent=2)


def _build_source_context(sources: list[SourceItem]) -> str:
    if not sources:
        return ""
    rows = [f"[{source.id}] {source.title}\nURL: {source.url}\nExcerpt: {source.snippet}" for source in sources]
    return "\n\n".join(rows)


def build_synthesis_user_message(
    *,
    prompt: str,
    analyzer_results: list[AnalyzerResult],
    sources: list[SourceItem],
) -> str:
    council_dump = _build_council_dump(analyzer_results)
    if not sources:
        return f"Original prompt:\n{prompt}\n\nAnalyzer outputs:\n{council_dump}"
    source_context = _build_source_context(sources)
    return f"Original prompt:\n{prompt}\n\nSources:\n{source_context}\n\nAnalyzer outputs:\n{council_dump}"


def fallback_synthesis_text(results: list[AnalyzerResult]) -> str:
    successful = [result for result in results if result.ok and result.parsed]
    if not successful:
        return "No successful analyzer response was available."
    answers = [f"- {result.model}: {result.parsed.answer}" for result in successful]
    return "Final answer could not be synthesized by the selected model.\nAvailable analyzer answers:\n" + "\n".join(answers)


def clean_synthesis_text(text: str) -> str:
    """Remove the <analysis> block from the synthesis text for display."""
    if "<analysis>" in text:
        return text.split("<analysis>")[0].strip()
    return text


def parse_consensus_from_text(text: str) -> tuple[list[dict], list[dict]]:
    """Extract and parse the <analysis> block from synthesis text."""
    try:
        if "<analysis>" not in text or "</analysis>" not in text:
            return [], []
        
        json_str = text.split("<analysis>")[1].split("</analysis>")[0].strip()
        data = json.loads(json_str)
        return data.get("agreements", []), data.get("disagreements", [])
    except Exception:
        return [], []


def extract_agreements_disagreements(
    analyzer_results: list[AnalyzerResult],
    synthesis_text: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """
    Compare key points across models to find agreements and disagreements.
    Prioritizes AI-extracted consensus from synthesis_text if available.
    Returns (agreements, disagreements) as lists of dicts.
    """
    # 1. Try AI-driven parsing first
    if synthesis_text:
        ag_ai, disag_ai = parse_consensus_from_text(synthesis_text)
        if ag_ai or disag_ai:
            return ag_ai, disag_ai

    # 2. Heuristic fallback
    successful = [r for r in analyzer_results if r.ok and r.parsed]
    if len(successful) < 2:
        return [], []

    # Collect all key points per model
    model_points: dict[str, list[str]] = {}
    for result in successful:
        model_name = result.model.split("/")[-1].split(":")[0]
        model_points[model_name] = result.parsed.key_points if result.parsed else []

    # Find common themes (simplified: look for overlapping keywords)
    agreements: list[dict] = []
    disagreements: list[dict] = []

    # Get all unique key points
    all_points: list[tuple[str, str]] = []
    for model, points in model_points.items():
        for point in points:
            all_points.append((model, point))

    # Group similar points (simplified by first few words)
    point_groups: dict[str, list[tuple[str, str]]] = {}
    for model, point in all_points:
        # Use first 5 words as a rough grouping key
        key = " ".join(point.lower().split()[:5])
        if key not in point_groups:
            point_groups[key] = []
        point_groups[key].append((model, point))

    # Points mentioned by all models = agreement
    all_models = set(model_points.keys())
    for key, group in point_groups.items():
        models_in_group = set(m for m, _ in group)
        if len(models_in_group) >= len(all_models) * 0.66:  # 66% agreement threshold
            # This is an agreement
            sample_point = group[0][1]
            agreements.append({
                "finding": sample_point,
                "evidence": f"Supported by {len(models_in_group)} models",
                "models": list(models_in_group),
            })

    # Look for different answers as disagreements
    model_answers: dict[str, str] = {}
    for result in successful:
        model_name = result.model.split("/")[-1].split(":")[0]
        if result.parsed:
            model_answers[model_name] = result.parsed.answer

    # If answers differ significantly, add as disagreement
    if len(set(model_answers.values())) > 1:
        disagreements.append({
            "topic": "Primary conclusion",
            "modelViews": model_answers,
            "explanation": "Models emphasized different aspects in their final answers",
        })

    # Check uncertainties as potential disagreements
    model_uncertainties: dict[str, list[str]] = {}
    for result in successful:
        model_name = result.model.split("/")[-1].split(":")[0]
        if result.parsed and result.parsed.uncertainties:
            model_uncertainties[model_name] = result.parsed.uncertainties

    if model_uncertainties:
        # Find uncertainties unique to specific models
        all_uncertainties = set()
        for uncertains in model_uncertainties.values():
            all_uncertainties.update(uncertains)

        for uncertainty in list(all_uncertainties)[:3]:  # Top 3
            models_with = [m for m, us in model_uncertainties.items() if uncertainty in us]
            if len(models_with) < len(model_uncertainties):
                disagreements.append({
                    "topic": uncertainty[:50] + "..." if len(uncertainty) > 50 else uncertainty,
                    "modelViews": {
                        m: "Flagged as uncertain" if m in models_with else "Not mentioned"
                        for m in model_uncertainties.keys()
                    },
                    "explanation": "Different models expressed varying levels of certainty",
                })

    return agreements[:10], disagreements[:10]  # Limit to 10 each

