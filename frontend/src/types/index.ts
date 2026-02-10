// Shared types for frontend
export interface ModelOption {
    id: string;
    label: string;
    icon?: string;
}

export interface SourceItem {
    id: string;
    title: string;
    url: string;
    snippet: string;
}

export interface AnalyzerParsed {
    answer: string;
    keyPoints: string[];
    assumptions?: string[];
    uncertainties?: string[];
    citations?: string[];
}

export interface AnalyzerResult {
    model: string;
    ok: boolean;
    parsed?: AnalyzerParsed;
    rawText?: string;
    error?: string;
    latencyMs: number;
    toolCalls?: ToolCallInfo[];
}

export interface ToolCallInfo {
    name: string;
    arguments: Record<string, unknown>;
    result?: string;
}

export interface AnalyzerStream {
    content: string;
    reasoning: string;
    toolCalls: Array<{
        tool: string;
        args: Record<string, unknown>;
        result?: string;
    }>;
}

export interface SynthesisResult {
    model: string;
    ok: boolean;
    text?: string;
    error?: string;
    latencyMs: number;
}

export interface Agreement {
    finding: string;
    evidence: string;
    models: string[];
}

export interface Disagreement {
    topic: string;
    modelViews: Record<string, string>;
    explanation: string;
}

export interface CouncilResponse {
    mode: 'grounded' | 'ungrounded';
    sources: SourceItem[];
    analyzers: AnalyzerResult[];
    synthesis: SynthesisResult;
    agreements: Agreement[];
    disagreements: Disagreement[];
    warnings?: string[];
}
