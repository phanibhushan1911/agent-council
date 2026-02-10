export type CouncilMode = "ungrounded" | "grounded";

export type CouncilRequest = {
  prompt: string;
  models: string[];
  mode: CouncilMode;
  generation: {
    temperature: number;
    maxTokens: number;
  };
  search?: {
    queryOverride?: string;
    numResults?: number;
  };
};

export type AnalyzerParsed = {
  answer: string;
  keyPoints: string[];
  assumptions: string[];
  uncertainties: string[];
  citations: string[];
};

export type AnalyzerResult = {
  model: string;
  ok: boolean;
  parsed?: AnalyzerParsed;
  rawText?: string;
  error?: string;
  latencyMs: number;
};

export type CouncilResponse = {
  runId: string;
  mode: CouncilMode;
  sources: SourceItem[];
  analyzers: AnalyzerResult[];
  synthesis: {
    model: string;
    ok: boolean;
    text?: string;
    error?: string;
    latencyMs: number;
  };
  agreements: AgreementItem[];
  disagreements: DisagreementItem[];
  warnings: string[];
};

export type AgreementItem = {
  finding: string;
  evidence: string;
  models: string[];
};

export type DisagreementItem = {
  topic: string;
  modelViews: Record<string, string>;
  explanation?: string;
};

export type SourceItem = {
  id: string;
  title: string;
  url: string;
  snippet: string;
};

export type ModelOption = {
  id: string;
  label: string;
  icon?: string;
};

const apiBase = import.meta.env.VITE_API_BASE_URL?.trim() || "";

function apiUrl(path: string): string {
  return `${apiBase}${path}`;
}

export async function fetchModels(): Promise<{ default: string[]; maxModels: number; catalog: ModelOption[] }> {
  const response = await fetch(apiUrl("/api/models"));
  if (!response.ok) {
    throw new Error(`Failed to load models: ${response.status}`);
  }
  return response.json();
}

export async function runCouncil(request: CouncilRequest): Promise<CouncilResponse> {
  const response = await fetch(apiUrl("/api/council"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request)
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data?.detail || `Council request failed (${response.status})`);
  }
  return normalizeResponse(data);
}

type StreamEventName = "meta" | "sources" | "analyzers" | "warning" | "token" | "analyzer_token" | "agent_tool_call" | "done" | "error";

type RunCouncilStreamHandlers = {
  onEvent: (event: StreamEventName, data: any) => void;
};

export async function runCouncilStream(request: CouncilRequest, handlers: RunCouncilStreamHandlers): Promise<void> {
  const response = await fetch(apiUrl("/api/council/stream"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request)
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Council stream request failed (${response.status})`);
  }
  if (!response.body) {
    throw new Error("No stream body returned by backend");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    buffer = consumeEvents(buffer, handlers.onEvent);
  }
  buffer += decoder.decode();
  consumeEvents(buffer, handlers.onEvent);
}

function normalizeResponse(data: any): CouncilResponse {
  if (data.runId) {
    return {
      ...data,
      sources: data.sources || [],
      agreements: data.agreements || [],
      disagreements: data.disagreements || [],
    };
  }
  return {
    runId: data.run_id,
    mode: data.mode,
    sources: data.sources || [],
    analyzers: (data.analyzers || []).map((item: any) => ({
      model: item.model,
      ok: item.ok,
      parsed: item.parsed,
      rawText: item.rawText ?? item.raw_text,
      error: item.error,
      latencyMs: item.latencyMs ?? item.latency_ms
    })),
    synthesis: {
      model: data.synthesis?.model,
      ok: data.synthesis?.ok,
      text: data.synthesis?.text,
      error: data.synthesis?.error,
      latencyMs: data.synthesis?.latencyMs ?? data.synthesis?.latency_ms
    },
    agreements: data.agreements || [],
    disagreements: data.disagreements || [],
    warnings: data.warnings || []
  };
}

function consumeEvents(buffer: string, onEvent: (event: StreamEventName, data: any) => void): string {
  while (true) {
    const boundary = buffer.indexOf("\n\n");
    if (boundary === -1) {
      return buffer;
    }
    const raw = buffer.slice(0, boundary);
    buffer = buffer.slice(boundary + 2);
    const parsed = parseEvent(raw);
    if (!parsed) {
      continue;
    }
    onEvent(parsed.event, parsed.data);
  }
}

function parseEvent(raw: string): { event: StreamEventName; data: any } | null {
  const lines = raw.split(/\r?\n/);
  let eventName: StreamEventName = "meta";
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("event:")) {
      const value = line.slice(6).trim();
      if (isStreamEvent(value)) {
        eventName = value;
      }
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }
  if (dataLines.length === 0) {
    return null;
  }
  const payload = dataLines.join("\n");
  try {
    return { event: eventName, data: JSON.parse(payload) };
  } catch {
    return { event: eventName, data: payload };
  }
}

function isStreamEvent(value: string): value is StreamEventName {
  return value === "meta" || value === "sources" || value === "analyzers" || value === "warning" || value === "token" || value === "analyzer_token" || value === "agent_tool_call" || value === "done" || value === "error";
}
