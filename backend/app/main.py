from __future__ import annotations

import json
import time
from uuid import uuid4
import asyncio

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import get_settings
from app.logging_config import setup_logging, get_logger
from app.schemas import AnalyzerResult, CouncilRequest, CouncilResponse, SourceItem, SynthesisResult
from app.services.council import (
    analyze_with_model,
    analyze_with_model_stream,
    build_synthesis_messages,
    clean_synthesis_text,
    extract_agreements_disagreements,
    fallback_synthesis_text,
    run_council,
)
from app.services.grounding import collect_sources
from app.services.openrouter import OpenRouterClient
from app.services.history import get_conversation_store
from app.services.metrics import get_model_metrics

# Initialize logging
setup_logging(json_format=False)  # Set to True for production
logger = get_logger("main")

settings = get_settings()
app = FastAPI(title="Agent Council API", version="0.2.0")

# Rate limiting
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, object]:
    """Basic health check endpoint."""
    return {
        "status": "ok",
        "version": "0.2.0",
        "searxng_configured": bool(settings.searxng_base_url),
        "models_configured": len(settings.default_models),
    }


@app.get("/health/ready")
async def readiness() -> dict[str, object]:
    """
    Readiness check - verifies external dependencies.
    Use this for k8s readiness probes.
    """
    checks: dict[str, str] = {}
    
    # Check if API key is configured
    if settings.openrouter_api_key:
        checks["openrouter_api_key"] = "configured"
    else:
        checks["openrouter_api_key"] = "missing"
    
    # Check SearXNG if configured
    if settings.searxng_base_url:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{settings.searxng_base_url.rstrip('/')}/")
                checks["searxng"] = "ok" if resp.status_code < 400 else f"error: {resp.status_code}"
        except Exception as e:
            checks["searxng"] = f"unreachable: {str(e)[:50]}"
    else:
        checks["searxng"] = "not_configured"
    
    all_ok = all(v in ("ok", "configured", "not_configured") for v in checks.values())
    
    return {
        "ready": all_ok,
        "checks": checks,
    }


@app.get("/api/models")
async def list_models() -> dict[str, object]:
    return {
        "default": settings.default_models,
        "maxModels": settings.max_models,
        "catalog": [
            {"id": "meta-llama/llama-3.3-70b-instruct:free", "label": "Llama 3.3 70B (free)"},
            {"id": "openai/gpt-oss-120b:free", "label": "gpt-oss-120b (free)"},
            {"id": "qwen/qwen3-next-80b-a3b-instruct:free", "label": "Qwen3 Next 80B A3B (free)"},
            {"id": "deepseek/deepseek-r1-0528:free", "label": "DeepSeek R1 0528 (free)"},
            {"id": "tngtech/deepseek-r1t2-chimera:free", "label": "DeepSeek R1T2 Chimera (free)"},
            {"id": "openai/gpt-oss-20b:free", "label": "gpt-oss-20b (free)"},
            {"id": "mistralai/mistral-small-3.1-24b-instruct", "label": "Mistral Small 3.1 24B"},
            {"id": "google/gemma-3-12b-it:free", "label": "Gemma 3 12B (free)"},
            {"id": "google/gemma-3-4b-it:free", "label": "Gemma 3 4B (free)"},
            {"id": "qwen/qwen3-coder", "label": "Qwen3 Coder"},
        ],
    }


@app.post("/api/council", response_model=CouncilResponse)
async def council(request: Request, body: CouncilRequest) -> CouncilResponse:
    logger.info("council_request", mode=body.mode, model_count=len(body.models or []))
    
    models = _validated_models(body.models)
    synthesis_model = settings.council_synth_model or models[0]
    sources, grounding_warnings = await _resolve_sources(body)
    client = OpenRouterClient(settings)
    try:
        run = await run_council(
            client=client,
            request=body,
            models=models,
            synthesis_model=synthesis_model,
            sources=sources,
        )
    finally:
        await client.close()
    
    agreements, disagreements = extract_agreements_disagreements(run.analyzers, run.synthesis.text)
    clean_text = clean_synthesis_text(run.synthesis.text or "") if run.synthesis.text else run.synthesis.text
    
    logger.info("council_complete", 
                run_id=str(uuid4())[:8],
                analyzer_count=len(run.analyzers),
                successful=sum(1 for a in run.analyzers if a.ok))
    
    # Auto-save to history
    try:
        store = get_conversation_store()
        store.save(
            prompt=body.prompt,
            mode=body.mode,
            models=models,
            sources=[s.model_dump(by_alias=True) for s in run.sources],
            analyzers=[a.model_dump(by_alias=True) for a in run.analyzers],
            synthesis={**run.synthesis.model_dump(by_alias=True), "text": clean_text},
            agreements=agreements,
            disagreements=disagreements,
            warnings=[*grounding_warnings, *run.warnings],
        )
    except Exception as e:
        logger.warning("failed_to_save_history", error=str(e))
    
    return CouncilResponse(
        mode=body.mode,
        sources=run.sources,
        analyzers=run.analyzers,
        synthesis={**run.synthesis.model_dump(by_alias=True), "text": clean_text},
        agreements=agreements,
        disagreements=disagreements,
        warnings=[*grounding_warnings, *run.warnings],
    )


@app.post("/api/council/stream")
async def council_stream(request: Request, body: CouncilRequest) -> StreamingResponse:
    logger.info("council_stream_request", mode=body.mode, model_count=len(body.models or []))
    
    models = _validated_models(body.models)
    synthesis_model = settings.council_synth_model or models[0]
    run_id = str(uuid4())

    async def event_generator():
        client = OpenRouterClient(settings)
        warnings: list[str] = []
        started = time.perf_counter()
        try:
            sources, grounding_warnings = await _resolve_sources(body)
            warnings.extend(grounding_warnings)
            yield _sse("meta", {"runId": run_id, "mode": body.mode, "models": models, "synthesisModel": synthesis_model})
            yield _sse("sources", {"sources": [source.model_dump(by_alias=True) for source in sources]})

            # Parallel streaming for agents with small jitter to avoid 429
            analyzers_queue = asyncio.Queue()
            
            async def _stream_agent(m, idx):
                await asyncio.sleep(idx * 0.5)  # 500ms jitter
                async for item in analyze_with_model_stream(
                    client=client,
                    model=m,
                    prompt=body.prompt,
                    sources=sources,
                    temperature=body.generation.temperature,
                    max_tokens=body.generation.max_tokens,
                ):
                    await analyzers_queue.put((m, item))
            
            agent_tasks = [asyncio.create_task(_stream_agent(m, i)) for i, m in enumerate(models)]
            results_map = {}
            active_agents = len(models)
            
            while active_agents > 0:
                m, item = await analyzers_queue.get()
                if isinstance(item, tuple):
                    # Chunk: (text, type)
                    yield _sse("analyzer_token", {"model": m, "delta": item[0], "type": item[1]})
                else:
                    # Final AnalyzerResult
                    results_map[m] = item
                    active_agents -= 1
            
            await asyncio.gather(*agent_tasks)
            analyzers = [results_map[m] for m in models]
            yield _sse("analyzers", {"analyzers": [result.model_dump(by_alias=True) for result in analyzers]})

            failed_models = [result.model for result in analyzers if not result.ok]
            if failed_models:
                message = f"Some analyzers failed: {', '.join(failed_models)}"
                warnings.append(message)
                yield _sse("warning", {"message": message})

            synthesis_started = time.perf_counter()
            synthesis_text = ""
            synthesis_ok = True
            synthesis_error: str | None = None
            try:
                messages = build_synthesis_messages(prompt=body.prompt, analyzer_results=analyzers, sources=sources)
                async for delta_text, delta_type in client.chat_completion_stream(
                    model=synthesis_model,
                    messages=messages,
                    temperature=body.generation.temperature,
                    max_tokens=body.generation.max_tokens,
                ):
                    if delta_text:
                        synthesis_text += delta_text
                        yield _sse("token", {"delta": delta_text})
            except Exception as error:
                synthesis_ok = False
                synthesis_error = str(error)
                synthesis_text = fallback_synthesis_text(analyzers)
                warnings.append(f"Synthesis fallback used: {synthesis_error}")

            synthesis = SynthesisResult(
                model=synthesis_model,
                ok=synthesis_ok,
                text=synthesis_text,
                error=synthesis_error,
                latencyMs=int((time.perf_counter() - synthesis_started) * 1000),
            )
            agreements, disagreements = extract_agreements_disagreements(analyzers, synthesis_text)
            clean_text = clean_synthesis_text(synthesis_text)
            
            total_ms = int((time.perf_counter() - started) * 1000)
            logger.info("council_stream_complete", run_id=run_id[:8], total_ms=total_ms)
            
            yield _sse(
                "done",
                {
                    "runId": run_id,
                    "mode": body.mode,
                    "sources": [source.model_dump(by_alias=True) for source in sources],
                    "synthesis": {**synthesis.model_dump(by_alias=True), "text": clean_text},
                    "agreements": agreements,
                    "disagreements": disagreements,
                    "warnings": warnings,
                    "timings": {"totalMs": total_ms},
                },
            )
        except Exception as error:
            logger.error("council_stream_error", run_id=run_id[:8], error=str(error))
            yield _sse("error", {"message": str(error)})
        finally:
            await client.close()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _validated_models(request_models: list[str] | None) -> list[str]:
    models = request_models or settings.default_models
    if not models:
        raise HTTPException(status_code=400, detail="No models configured")
    if len(models) < 2:
        raise HTTPException(status_code=400, detail="Select at least 2 models")
    if len(models) > settings.max_models:
        raise HTTPException(status_code=400, detail=f"You can select up to {settings.max_models} models")
    if len(set(models)) != len(models):
        raise HTTPException(status_code=400, detail="Duplicate models are not allowed")
    return models


async def _resolve_sources(request: CouncilRequest) -> tuple[list[SourceItem], list[str]]:
    if request.mode != "grounded":
        return [], []
    if not settings.searxng_base_url:
        return [], ["Grounded mode requested, but SEARXNG_BASE_URL is not configured; running ungrounded."]
    query = request.search.query_override or request.prompt[:300]
    try:
        sources = await collect_sources(
            searxng_base_url=settings.searxng_base_url,
            query=query,
            num_results=request.search.num_results,
            timeout_seconds=settings.source_fetch_timeout_seconds,
            max_source_chars=settings.max_source_chars,
        )
        if not sources:
            return [], ["Grounded mode found no sources; running with model-only context."]
        return sources, []
    except Exception as error:
        logger.warning("grounding_failed", error=str(error))
        return [], [f"Grounded mode failed to fetch sources ({error}); running ungrounded."]


async def _run_analyzers(
    *,
    client: OpenRouterClient,
    request: CouncilRequest,
    models: list[str],
    sources: list[SourceItem],
)-> list[AnalyzerResult]:
    tasks = [
        analyze_with_model(
            client=client,
            model=model,
            prompt=request.prompt,
            sources=sources,
            temperature=request.generation.temperature,
            max_tokens=request.generation.max_tokens,
        )
        for model in models
    ]
    return await asyncio.gather(*tasks)


def _sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=True)}\n\n"


# =============================================
# History Endpoints
# =============================================

@app.get("/api/history")
async def list_history(limit: int = 50):
    """List recent conversations."""
    store = get_conversation_store()
    conversations = store.list_conversations(limit=limit)
    return {
        "conversations": [
            {
                "id": c.id,
                "timestamp": c.timestamp,
                "prompt": c.prompt,
                "mode": c.mode,
                "models": c.models,
                "synthesisPreview": c.synthesis_preview,
                "success": c.success,
            }
            for c in conversations
        ]
    }


@app.get("/api/history/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get a specific conversation by ID."""
    store = get_conversation_store()
    record = store.get(conversation_id)
    
    if not record:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    return {
        "id": record.id,
        "timestamp": record.timestamp,
        "prompt": record.prompt,
        "mode": record.mode,
        "models": record.models,
        "sources": record.sources,
        "analyzers": record.analyzers,
        "synthesis": record.synthesis,
        "agreements": record.agreements,
        "disagreements": record.disagreements,
        "warnings": record.warnings,
    }


@app.delete("/api/history/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """Delete a conversation."""
    store = get_conversation_store()
    deleted = store.delete(conversation_id)
    
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    return {"deleted": True, "id": conversation_id}


# =============================================
# Metrics Endpoints
# =============================================

@app.get("/api/metrics")
async def get_metrics():
    """Get aggregated model performance metrics."""
    metrics = get_model_metrics()
    
    return {
        "totalConversations": metrics.total_conversations,
        "avgModelsPerQuery": metrics.avg_models_per_query,
        "mostUsedModels": metrics.most_used_models,
        "models": [
            {
                "model": m.model,
                "totalQueries": m.total_queries,
                "successCount": m.success_count,
                "successRate": m.success_rate,
                "avgLatencyMs": m.avg_latency_ms,
                "totalInputTokens": m.total_input_tokens,
                "totalOutputTokens": m.total_output_tokens,
            }
            for m in metrics.models
        ],
    }

