import { FormEvent, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { fetchModels, ModelOption, runCouncilStream, CouncilResponse, CouncilMode } from "./api";
import { HistorySidebar } from "./components/HistorySidebar";
import { Dashboard } from "./components/Dashboard";
import "./styles.css";

const LOCAL_STORAGE_KEY = "agent-council.selected-models";
const THEME_KEY = "agent-council.theme";

const fallbackCatalog: ModelOption[] = [
  { id: "tngtech/deepseek-r1t2-chimera:free", label: "DeepSeek R1T2 Chimera (free)", icon: "D" },
  { id: "mistralai/mistral-small-3.1-24b-instruct", label: "Mistral Small 3.1 24B", icon: "M" },
  { id: "google/gemma-3-12b-it:free", label: "Gemma 3 12B (free)", icon: "G" },
];

const fallbackDefault = fallbackCatalog.map((entry) => entry.id);

// SVG Icons
const CouncilIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
    <circle cx="9" cy="7" r="4" />
    <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
    <path d="M16 3.13a4 4 0 0 1 0 7.75" />
  </svg>
);

const ChevronIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <polyline points="6 9 12 15 18 9" />
  </svg>
);

const ArrowIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <line x1="5" y1="12" x2="19" y2="12" />
    <polyline points="12 5 19 12 12 19" />
  </svg>
);

const SunIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <circle cx="12" cy="12" r="5" />
    <line x1="12" y1="1" x2="12" y2="3" />
    <line x1="12" y1="21" x2="12" y2="23" />
    <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
    <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
    <line x1="1" y1="12" x2="3" y2="12" />
    <line x1="21" y1="12" x2="23" y2="12" />
    <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
    <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
  </svg>
);

const MoonIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
    <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
  </svg>
);

// Helper component for auto-scrolling
const AutoScrollFollower = () => {
  const containerRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const container = containerRef.current?.parentElement;
    if (!container) return;

    // Only scroll if the user is already near the bottom (within 100px)
    const threshold = 100;
    const isAtBottom = container.scrollHeight - container.scrollTop - container.clientHeight <= threshold;

    if (isAtBottom) {
      container.scrollTop = container.scrollHeight;
    }
  }); // Run on every render to follow streaming tokens

  return <div ref={containerRef} style={{ height: 1 }} />;
};

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [prompt, setPrompt] = useState("");
  const [catalog, setCatalog] = useState<ModelOption[]>(fallbackCatalog);
  const [maxModels, setMaxModels] = useState(5);
  const [selectedModels, setSelectedModels] = useState<string[]>(fallbackDefault);
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(900);
  const [mode, setMode] = useState<CouncilMode>("ungrounded");
  const [queryOverride, setQueryOverride] = useState("");
  const [numResults, setNumResults] = useState(5);
  const [loading, setLoading] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CouncilResponse | null>(null);
  const [expandedCards, setExpandedCards] = useState<Set<string>>(new Set());
  const [analyzerStreams, setAnalyzerStreams] = useState<Record<string, { content: string; reasoning: string; toolCalls: Array<{ tool: string; result: string }> }>>({});
  const [view, setView] = useState<"council" | "dashboard">("council");
  const [historyOpen, setHistoryOpen] = useState(false);

  // Theme initialization
  useEffect(() => {
    const savedTheme = localStorage.getItem(THEME_KEY);
    if (savedTheme === "dark" || savedTheme === "light") {
      setTheme(savedTheme);
      document.documentElement.setAttribute("data-theme", savedTheme);
    }
  }, []);

  // Theme toggle
  const toggleTheme = () => {
    const newTheme = theme === "light" ? "dark" : "light";
    setTheme(newTheme);
    document.documentElement.setAttribute("data-theme", newTheme);
    localStorage.setItem(THEME_KEY, newTheme);
  };

  useEffect(() => {
    const saved = localStorage.getItem(LOCAL_STORAGE_KEY);
    if (saved) {
      try {
        const parsed = JSON.parse(saved) as string[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setSelectedModels(parsed);
        }
      } catch {
        localStorage.removeItem(LOCAL_STORAGE_KEY);
      }
    }
    fetchModels()
      .then((data) => {
        const catalogWithIcons = data.catalog.map((m: ModelOption) => ({
          ...m,
          icon: m.label.charAt(0).toUpperCase(),
        }));
        setCatalog(catalogWithIcons);
        setMaxModels(data.maxModels || 5);
        setSelectedModels((current) => {
          const validCurrent = current.filter((model) => data.catalog.some((entry: ModelOption) => entry.id === model));
          if (validCurrent.length >= 2) {
            return validCurrent.slice(0, data.maxModels || 5);
          }
          return (data.default || fallbackDefault).slice(0, data.maxModels || 5);
        });
      })
      .catch(() => {
        setCatalog(fallbackCatalog);
      });
  }, []);

  useEffect(() => {
    localStorage.setItem(LOCAL_STORAGE_KEY, JSON.stringify(selectedModels));
  }, [selectedModels]);

  const selectedSet = useMemo(() => new Set(selectedModels), [selectedModels]);

  const onToggleModel = (modelId: string) => {
    setSelectedModels((current) => {
      if (current.includes(modelId)) {
        if (current.length <= 2) {
          return current;
        }
        return current.filter((item) => item !== modelId);
      }
      if (current.length >= maxModels) {
        return current;
      }
      return [...current, modelId];
    });
  };

  const toggleCardExpanded = (modelId: string) => {
    setExpandedCards((current) => {
      const next = new Set(current);
      if (next.has(modelId)) {
        next.delete(modelId);
      } else {
        next.add(modelId);
      }
      return next;
    });
  };

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!prompt.trim()) {
      setError("Please enter a question for the council.");
      return;
    }
    if (selectedModels.length < 2) {
      setError("Select at least 2 models.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    setAnalyzerStreams({});
    setExpandedCards(new Set(selectedModels)); // Auto-expand selected models to show thinking

    try {
      setResult({
        runId: "",
        mode,
        sources: [],
        analyzers: [],
        synthesis: {
          model: selectedModels[0],
          ok: true,
          text: "",
          latencyMs: 0
        },
        agreements: [],
        disagreements: [],
        warnings: []
      });
      await runCouncilStream(
        {
          prompt: prompt.trim(),
          models: selectedModels,
          mode,
          generation: { temperature, maxTokens },
          search: {
            queryOverride: queryOverride.trim() || undefined,
            numResults
          }
        },
        {
          onEvent: (eventName, data) => {
            if (eventName === "meta") {
              setResult((current) =>
                current
                  ? {
                    ...current,
                    runId: data.runId || current.runId,
                    mode: data.mode || current.mode,
                    synthesis: { ...current.synthesis, model: data.synthesisModel || current.synthesis.model }
                  }
                  : current
              );
              return;
            }
            if (eventName === "sources") {
              setResult((current) => (current ? { ...current, sources: data.sources || [] } : current));
              return;
            }
            if (eventName === "analyzers") {
              setResult((current) => (current ? { ...current, analyzers: data.analyzers || [] } : current));
              return;
            }
            if (eventName === "warning") {
              setResult((current) => {
                if (!current || !data.message) {
                  return current;
                }
                if (current.warnings.includes(data.message)) {
                  return current;
                }
                return { ...current, warnings: [...current.warnings, data.message] };
              });
              return;
            }
            if (eventName === "token") {
              setResult((current) => {
                if (!current) return null;
                const newText = `${current.synthesis.text || ""}${data.delta || ""}`;
                // Hide analysis block during streaming
                const cleanText = newText.split("<analysis>")[0];
                return {
                  ...current,
                  synthesis: { ...current.synthesis, text: cleanText }
                };
              });
              return;
            }
            if (eventName === "analyzer_token") {
              const { model, delta, type } = data;
              setAnalyzerStreams((prev) => {
                const current = prev[model] || { content: "", reasoning: "", toolCalls: [] };
                if (type === "reasoning") {
                  return { ...prev, [model]: { ...current, reasoning: current.reasoning + delta } };
                }
                // For content, we want to try and hide/filter raw JSON if possible, 
                // but usually the backend will just send what it has.
                // If it's the start of a JSON block, we might want to be careful.
                return { ...prev, [model]: { ...current, content: current.content + delta } };
              });
              return;
            }
            if (eventName === "agent_tool_call") {
              const { model, tool, result } = data;
              setAnalyzerStreams((prev) => {
                const current = prev[model] || { content: "", reasoning: "", toolCalls: [] };
                return {
                  ...prev,
                  [model]: {
                    ...current,
                    toolCalls: [...current.toolCalls, { tool, result: result || "" }]
                  }
                };
              });
              // Auto-expand the card when a tool call happens
              setExpandedCards((prev) => new Set([...prev, model]));
              return;
            }
            if (eventName === "done") {
              setResult((current) =>
                current
                  ? {
                    ...current,
                    runId: data.runId || current.runId,
                    mode: data.mode || current.mode,
                    sources: data.sources || current.sources,
                    synthesis: data.synthesis || current.synthesis,
                    agreements: data.agreements || current.agreements,
                    disagreements: data.disagreements || current.disagreements,
                    warnings: data.warnings || current.warnings
                  }
                  : current
              );
              return;
            }
            if (eventName === "error") {
              setError(data.message || "Streaming request failed");
            }
          }
        }
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Request failed");
    } finally {
      setLoading(false);
    }
  };

  // Get model label from id
  const getModelLabel = (id: string) => {
    const model = catalog.find((m) => m.id === id);
    return model?.label || id.split("/").pop()?.split(":")[0] || id;
  };

  const getModelIcon = (id: string) => {
    const model = catalog.find((m) => m.id === id);
    return model?.icon || id.charAt(0).toUpperCase();
  };

  return (
    <div className="app">
      {/* Header */}
      <header className="header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <button
            className="history-toggle-btn"
            onClick={() => setHistoryOpen(true)}
            title="History"
          >
            📋
          </button>
          <div className="logo">
            <div className="logo-icon">⚡</div>
            Agent Council
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div className="view-toggle">
            <button
              className={`view-toggle-btn ${view === 'council' ? 'active' : ''}`}
              onClick={() => setView('council')}
            >
              Council
            </button>
            <button
              className={`view-toggle-btn ${view === 'dashboard' ? 'active' : ''}`}
              onClick={() => setView('dashboard')}
            >
              Dashboard
            </button>
          </div>
          <div className="theme-toggle">
            <SunIcon />
            <div
              className={`toggle-switch ${theme === "dark" ? "active" : ""}`}
              onClick={toggleTheme}
              role="switch"
              aria-checked={theme === "dark"}
            />
            <MoonIcon />
          </div>
        </div>
      </header>

      {/* History Sidebar */}
      <HistorySidebar
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelectConversation={async (id) => {
          try {
            const res = await fetch(`/api/history/${id}`);
            const data = await res.json();
            if (data) {
              setPrompt(data.prompt);
              setResult({
                runId: data.id,
                mode: data.mode,
                sources: data.sources,
                analyzers: data.analyzers,
                synthesis: data.synthesis,
                agreements: data.agreements,
                disagreements: data.disagreements,
                warnings: data.warnings,
              });
              setHistoryOpen(false);
            }
          } catch (e) {
            console.error('Failed to load conversation:', e);
          }
        }}
      />

      {/* Dashboard View */}
      {view === 'dashboard' ? (
        <Dashboard onBack={() => setView('council')} />
      ) : (
        <main className="main">
          {/* Search Card */}
          <form className="search-card" onSubmit={onSubmit}>
            <textarea
              className="search-input"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ask anything. Type @ for sources and / for shortcuts."
              rows={3}
            />

            <div className="search-controls">
              <div className="search-left">
                <button type="button" className="council-chip">
                  <CouncilIcon />
                  Model council
                </button>
              </div>

              <div className="search-right">
                {/* Mode selector */}
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as CouncilMode)}
                  style={{
                    background: "transparent",
                    border: `1px solid var(--border-color)`,
                    borderRadius: "var(--radius-md)",
                    padding: "8px 12px",
                    fontSize: "0.875rem",
                    color: "var(--text-secondary)",
                    cursor: "pointer"
                  }}
                >
                  <option value="ungrounded">Direct</option>
                  <option value="grounded">Grounded</option>
                </select>

                {/* Model Selector */}
                <div className="model-selector">
                  <button
                    type="button"
                    className="model-trigger"
                    onClick={() => setDropdownOpen(!dropdownOpen)}
                  >
                    {selectedModels.length} models
                    <ChevronIcon />
                  </button>

                  {dropdownOpen && (
                    <div className="model-dropdown">
                      {catalog.map((model) => {
                        const selected = selectedSet.has(model.id);
                        return (
                          <div key={model.id} className="model-item">
                            <div className="model-info">
                              <div className="model-icon">{model.icon || model.label.charAt(0)}</div>
                              <span className="model-name">{model.label}</span>
                            </div>
                            <div
                              className={`model-toggle ${selected ? "on" : ""}`}
                              onClick={() => onToggleModel(model.id)}
                              role="switch"
                              aria-checked={selected}
                            />
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Submit Button */}
                <button type="submit" className="submit-btn" disabled={loading}>
                  <ArrowIcon />
                </button>
              </div>
            </div>
          </form>

          {/* Grounded mode options */}
          {mode === "grounded" && (
            <div style={{ marginTop: "16px", display: "flex", gap: "12px", maxWidth: "720px", width: "100%" }}>
              <input
                type="text"
                placeholder="Custom search query (optional)"
                value={queryOverride}
                onChange={(e) => setQueryOverride(e.target.value)}
                style={{
                  flex: 1,
                  padding: "10px 14px",
                  border: "1px solid var(--border-color)",
                  borderRadius: "var(--radius-md)",
                  background: "var(--bg-card)",
                  color: "var(--text-primary)",
                  fontSize: "0.9rem"
                }}
              />
              <input
                type="number"
                min={1}
                max={10}
                value={numResults}
                onChange={(e) => setNumResults(Number(e.target.value))}
                style={{
                  width: "80px",
                  padding: "10px 14px",
                  border: "1px solid var(--border-color)",
                  borderRadius: "var(--radius-md)",
                  background: "var(--bg-card)",
                  color: "var(--text-primary)",
                  fontSize: "0.9rem"
                }}
              />
            </div>
          )}

          {/* Error Message */}
          {error && <div className="error-message" style={{ marginTop: "16px", maxWidth: "720px", width: "100%" }}>{error}</div>}

          {/* Results */}
          {result && (
            <div className="results">
              {/* Question Display */}
              <div className="question-display">
                <div className="question-text">{prompt}</div>
              </div>

              {/* Warnings */}
              {result.warnings.length > 0 && (
                <div className="warning-banner">
                  {result.warnings.map((w, i) => (
                    <p key={i}>{w}</p>
                  ))}
                </div>
              )}

              {/* Thinking Section */}
              {(loading || result.analyzers.length > 0) && (
                <div className="thinking-section">
                  <div className="thinking-header">
                    {loading && <div className="thinking-dot" />}
                    <span>{loading ? "Thinking" : "Analysis Complete"}</span>
                  </div>

                  {loading && !result.analyzers.length && (
                    <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "16px" }}>
                      Consulting {selectedModels.length} models...
                    </p>
                  )}

                  <div className="model-cards">
                    {result.analyzers.map((analyzer) => {
                      const isExpanded = expandedCards.has(analyzer.model);
                      return (
                        <div key={analyzer.model} className={`model-card ${isExpanded ? "open" : ""}`}>
                          <div className="model-card-header" onClick={() => toggleCardExpanded(analyzer.model)}>
                            <div className="model-card-left">
                              <div className="model-card-badge">
                                <span>{getModelIcon(analyzer.model)}</span>
                                <span>{getModelLabel(analyzer.model)}</span>
                                {analyzer.ok && <span style={{ color: "var(--accent)" }}>✓</span>}
                              </div>
                            </div>
                            <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                              <span className="model-card-status">
                                {analyzer.ok ? `${analyzer.latencyMs}ms` : "Failed"}
                              </span>
                              <span className="model-card-chevron">›</span>
                            </div>
                          </div>
                          {isExpanded && (
                            <div className="model-card-content">
                              {analyzer.parsed ? (
                                <>
                                  <p>{analyzer.parsed.answer}</p>
                                  {analyzer.parsed.keyPoints && analyzer.parsed.keyPoints.length > 0 && (
                                    <ul style={{ marginTop: "12px", paddingLeft: "20px" }}>
                                      {analyzer.parsed.keyPoints.map((point, i) => (
                                        <li key={i}>{point}</li>
                                      ))}
                                    </ul>
                                  )}
                                </>
                              ) : (
                                <div className="live-thinking-container">
                                  {/* Tool calls display */}
                                  {analyzerStreams[analyzer.model]?.toolCalls?.length > 0 && (
                                    <div className="tool-calls-section">
                                      <div className="block-label">🔧 Tool Calls</div>
                                      <div className="tool-calls-list">
                                        {analyzerStreams[analyzer.model].toolCalls.map((tc, i) => (
                                          <div key={i} className="tool-call-badge">
                                            <span className="tool-name">{tc.tool}</span>
                                            {tc.result && (
                                              <span className="tool-result">
                                                {tc.result.length > 100 ? tc.result.slice(0, 100) + "..." : tc.result}
                                              </span>
                                            )}
                                          </div>
                                        ))}
                                      </div>
                                    </div>
                                  )}
                                  {analyzerStreams[analyzer.model]?.reasoning && (
                                    <div className="reasoning-block">
                                      <div className="block-label">Reasoning</div>
                                      <div className="streaming-text">{analyzerStreams[analyzer.model].reasoning}</div>
                                    </div>
                                  )}
                                  {analyzerStreams[analyzer.model]?.content && !analyzerStreams[analyzer.model].content.trim().startsWith("{") && (
                                    <div className="content-block">
                                      <div className="block-label">Output</div>
                                      <div className="streaming-text">
                                        {analyzerStreams[analyzer.model].content
                                          .replace(/```json\n?|```/g, "")
                                          .split("{")[0]}
                                      </div>
                                    </div>
                                  )}
                                  {!analyzerStreams[analyzer.model]?.reasoning && !analyzerStreams[analyzer.model]?.content && !analyzerStreams[analyzer.model]?.toolCalls?.length && !analyzer.error && (
                                    <p className="thinking-placeholder">Waiting for response...</p>
                                  )}
                                  {analyzer.error && (
                                    <div className="error-card-content">
                                      <span style={{ color: "var(--error)", fontWeight: 600 }}>Error: </span>
                                      <span style={{ color: "var(--text-secondary)" }}>{analyzer.error}</span>
                                    </div>
                                  )}
                                  <AutoScrollFollower />
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Synthesis */}
              {result.synthesis.text && (
                <div style={{ marginTop: "32px" }}>
                  <h3 className="section-title">Synthesized Answer</h3>
                  <div
                    style={{
                      background: "var(--bg-card)",
                      border: "1px solid var(--border-color)",
                      borderRadius: "var(--radius-md)",
                      padding: "24px",
                      whiteSpace: "pre-wrap",
                      lineHeight: 1.7,
                      fontSize: "1rem"
                    }}
                  >
                    {result.synthesis.text}
                  </div>
                </div>
              )}

              {/* Sources */}
              {result.sources.length > 0 && (
                <div style={{ marginTop: "32px" }}>
                  <h3 className="section-title">Sources</h3>
                  <div style={{ display: "grid", gap: "12px" }}>
                    {result.sources.map((source) => (
                      <div
                        key={source.id}
                        style={{
                          background: "var(--bg-card)",
                          border: "1px solid var(--border-color)",
                          borderRadius: "var(--radius-md)",
                          padding: "16px"
                        }}
                      >
                        <a
                          href={source.url}
                          target="_blank"
                          rel="noreferrer"
                          style={{ color: "var(--accent)", fontWeight: 600, textDecoration: "none" }}
                        >
                          [{source.id}] {source.title}
                        </a>
                        <p style={{ marginTop: "8px", color: "var(--text-secondary)", fontSize: "0.9rem" }}>
                          {source.snippet}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Where Models Agree */}
              {result.agreements.length > 0 && (
                <div style={{ marginTop: "32px" }}>
                  <h3 className="section-title">Where Models Agree</h3>
                  <div className="agreement-table">
                    <div className="table-header">
                      <div className="table-header-cell">Finding</div>
                      {result.agreements[0]?.models.map((model) => {
                        const modelOption = fallbackCatalog.find(
                          m => m.id.includes(model.toLowerCase()) || m.label.toLowerCase().includes(model.toLowerCase())
                        );
                        return (
                          <div key={model} className="table-header-cell">
                            <div className="table-header-model-info">
                              <div className="table-header-model-logo">
                                {modelOption?.icon || model.slice(0, 1).toUpperCase()}
                              </div>
                              <div style={{ fontSize: "10px", marginTop: "2px" }}>{modelOption?.label || model}</div>
                            </div>
                          </div>
                        );
                      })}
                      <div className="table-header-cell">Evidence</div>
                    </div>
                    {result.agreements.map((item, idx) => (
                      <div key={idx} className="table-row">
                        <div className="table-cell finding">{item.finding}</div>
                        {item.models.map((model) => (
                          <div key={model} className="table-cell check">✓</div>
                        ))}
                        <div className="table-cell evidence">{item.evidence}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Where Models Disagree */}
              {result.disagreements.length > 0 && (
                <div style={{ marginTop: "32px" }}>
                  <h3 className="section-title">Where Models Disagree</h3>
                  <div className="disagreement-table">
                    <div className="table-header">
                      <div className="table-header-cell" style={{ width: "15%" }}>Topic</div>
                      {Object.keys(result.disagreements[0]?.modelViews || {}).map((model) => {
                        const modelOption = fallbackCatalog.find(
                          m => m.id.includes(model.toLowerCase()) || m.label.toLowerCase().includes(model.toLowerCase())
                        );
                        return (
                          <div key={model} className="table-header-cell" style={{ flex: 1 }}>
                            <div className="table-header-model-info">
                              <div className="table-header-model-logo">
                                {modelOption?.icon || model.slice(0, 1).toUpperCase()}
                              </div>
                              <div style={{ fontSize: "10px", marginTop: "2px" }}>{modelOption?.label || model}</div>
                            </div>
                          </div>
                        );
                      })}
                      <div className="table-header-cell" style={{ width: "20%" }}>Why They Differ</div>
                    </div>
                    {result.disagreements.map((item, idx) => (
                      <div key={idx} className="table-row">
                        <div className="table-cell finding" style={{ width: "15%" }}>{item.topic}</div>
                        {Object.entries(item.modelViews).map(([model, view]) => (
                          <div key={model} className="table-cell" style={{ flex: 1, fontSize: "0.8rem", lineHeight: 1.4 }}>{view}</div>
                        ))}
                        <div className="table-cell evidence" style={{ width: "20%" }}>{item.explanation || "—"}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )
          }
        </main >
      )}

      {/* Click outside to close dropdown */}
      {
        dropdownOpen && (
          <div
            style={{
              position: "fixed",
              inset: 0,
              zIndex: 50
            }}
            onClick={() => setDropdownOpen(false)}
          />
        )
      }
    </div >
  );
}
