from __future__ import annotations

from typing import List, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


ModeType = Literal["ungrounded", "grounded"]


class GenerationConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    temperature: float = Field(default=0.2, ge=0.0, le=1.5)
    max_tokens: int = Field(default=900, alias="maxTokens", ge=128, le=4096)


class SearchConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    query_override: Optional[str] = Field(default=None, alias="queryOverride")
    num_results: int = Field(default=5, alias="numResults", ge=1, le=10)


class CouncilRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    prompt: str = Field(min_length=1, max_length=20000)
    models: Optional[List[str]] = None
    mode: ModeType = "ungrounded"
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    search: SearchConfig = Field(default_factory=SearchConfig)

    @model_validator(mode="after")
    def strip_models(self) -> "CouncilRequest":
        if self.models is not None:
            self.models = [model.strip() for model in self.models if model.strip()]
        self.prompt = self.prompt.strip()
        return self


class AnalyzerParsed(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    answer: str
    key_points: List[str] = Field(default_factory=list, alias="keyPoints")
    assumptions: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)
    citations: List[str] = Field(default_factory=list)


class AnalyzerResult(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    model: str
    ok: bool
    parsed: Optional[AnalyzerParsed] = None
    raw_text: Optional[str] = Field(default=None, alias="rawText")
    error: Optional[str] = None
    latency_ms: int = Field(alias="latencyMs")
    tool_calls: Optional[List[dict]] = Field(default=None, alias="toolCalls")
    # Token tracking for cost estimation
    input_tokens: Optional[int] = Field(default=None, alias="inputTokens")
    output_tokens: Optional[int] = Field(default=None, alias="outputTokens")
    estimated_cost_usd: Optional[float] = Field(default=None, alias="estimatedCostUsd")


class SynthesisResult(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    model: str
    ok: bool
    text: Optional[str] = None
    error: Optional[str] = None
    latency_ms: int = Field(alias="latencyMs")


class SourceItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    id: str
    title: str
    url: str
    snippet: str


class AgreementItem(BaseModel):
    """A finding that all selected models agree upon."""
    model_config = ConfigDict(populate_by_name=True)
    finding: str
    evidence: str
    models: List[str] = Field(default_factory=list)


class DisagreementItem(BaseModel):
    """A topic where models have differing viewpoints."""
    model_config = ConfigDict(populate_by_name=True)
    topic: str
    model_views: dict[str, str] = Field(default_factory=dict, alias="modelViews")
    explanation: Optional[str] = None


class CouncilResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    run_id: str = Field(default_factory=lambda: str(uuid4()), alias="runId")
    mode: ModeType
    sources: List[SourceItem] = Field(default_factory=list)
    analyzers: List[AnalyzerResult]
    synthesis: SynthesisResult
    agreements: List[AgreementItem] = Field(default_factory=list)
    disagreements: List[DisagreementItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

