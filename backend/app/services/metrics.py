"""
Model performance metrics service.

Aggregates metrics from conversation history for the dashboard.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from app.services.history import get_conversation_store


@dataclass
class ModelMetrics:
    """Performance metrics for a single model."""
    model: str
    total_queries: int
    success_count: int
    success_rate: float
    avg_latency_ms: float
    total_input_tokens: int
    total_output_tokens: int


@dataclass
class DashboardMetrics:
    """Aggregated metrics for all models."""
    total_conversations: int
    models: list[ModelMetrics]
    most_used_models: list[str]
    avg_models_per_query: float


def get_model_metrics() -> DashboardMetrics:
    """
    Compute aggregated metrics from conversation history.
    
    Returns dashboard-ready metrics for all models.
    """
    store = get_conversation_store()
    conversations = store.list_conversations(limit=500)
    
    if not conversations:
        return DashboardMetrics(
            total_conversations=0,
            models=[],
            most_used_models=[],
            avg_models_per_query=0,
        )
    
    # Aggregate per-model stats
    model_stats: dict[str, dict] = defaultdict(lambda: {
        "total": 0,
        "success": 0,
        "latencies": [],
        "input_tokens": 0,
        "output_tokens": 0,
    })
    
    total_models_used = 0
    
    for summary in conversations:
        for model in summary.models:
            model_stats[model]["total"] += 1
            if summary.success:
                model_stats[model]["success"] += 1
        total_models_used += len(summary.models)
    
    # Load full conversations for latency data
    for summary in conversations[:100]:  # Limit for performance
        record = store.get(summary.id)
        if not record:
            continue
        
        for analyzer in record.analyzers:
            model = analyzer.get("model", "")
            if model in model_stats:
                latency = analyzer.get("latencyMs", 0)
                if latency > 0:
                    model_stats[model]["latencies"].append(latency)
                
                model_stats[model]["input_tokens"] += analyzer.get("inputTokens") or 0
                model_stats[model]["output_tokens"] += analyzer.get("outputTokens") or 0
    
    # Build model metrics list
    model_metrics: list[ModelMetrics] = []
    for model, stats in model_stats.items():
        latencies = stats["latencies"]
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        success_rate = (stats["success"] / stats["total"] * 100) if stats["total"] > 0 else 0
        
        model_metrics.append(ModelMetrics(
            model=model,
            total_queries=stats["total"],
            success_count=stats["success"],
            success_rate=round(success_rate, 1),
            avg_latency_ms=round(avg_latency, 0),
            total_input_tokens=stats["input_tokens"],
            total_output_tokens=stats["output_tokens"],
        ))
    
    # Sort by usage
    model_metrics.sort(key=lambda m: m.total_queries, reverse=True)
    most_used = [m.model for m in model_metrics[:5]]
    
    avg_models = total_models_used / len(conversations) if conversations else 0
    
    return DashboardMetrics(
        total_conversations=len(conversations),
        models=model_metrics,
        most_used_models=most_used,
        avg_models_per_query=round(avg_models, 1),
    )
