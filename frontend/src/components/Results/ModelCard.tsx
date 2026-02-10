import React from 'react';
import { LatencyBar } from '../common';

interface AnalyzerParsed {
    answer: string;
    keyPoints: string[];
}

interface AnalyzerResult {
    model: string;
    ok: boolean;
    parsed?: AnalyzerParsed;
    error?: string;
    latencyMs: number;
}

interface ToolCallDisplay {
    tool: string;
    args: Record<string, unknown>;
    result?: string;
}

interface AnalyzerStream {
    content: string;
    reasoning: string;
    toolCalls: ToolCallDisplay[];
}

interface ModelCardProps {
    analyzer: AnalyzerResult;
    stream?: AnalyzerStream;
    isExpanded: boolean;
    onToggleExpand: () => void;
    getModelLabel: (id: string) => string;
    getModelIcon: (id: string) => string;
}

export const ModelCard: React.FC<ModelCardProps> = ({
    analyzer,
    stream,
    isExpanded,
    onToggleExpand,
    getModelLabel,
    getModelIcon,
}) => {
    const hasToolCalls = stream?.toolCalls && stream.toolCalls.length > 0;
    const hasReasoning = stream?.reasoning && stream.reasoning.length > 0;
    const hasContent = stream?.content && !stream.content.trim().startsWith('{');

    return (
        <div className={`model-card ${isExpanded ? 'open' : ''}`}>
            <div className="model-card-header" onClick={onToggleExpand}>
                <div className="model-card-left">
                    <div className="model-card-badge">
                        <span>{getModelIcon(analyzer.model)}</span>
                        <span>{getModelLabel(analyzer.model)}</span>
                        {analyzer.ok && <span style={{ color: 'var(--accent)' }}>✓</span>}
                    </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    {analyzer.latencyMs > 0 && (
                        <LatencyBar latencyMs={analyzer.latencyMs} />
                    )}
                    <span className="model-card-status">
                        {analyzer.ok ? '' : 'Failed'}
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
                                <ul style={{ marginTop: '12px', paddingLeft: '20px' }}>
                                    {analyzer.parsed.keyPoints.map((point, i) => (
                                        <li key={i}>{point}</li>
                                    ))}
                                </ul>
                            )}
                        </>
                    ) : (
                        <div className="live-thinking-container">
                            {/* Tool calls display */}
                            {hasToolCalls && (
                                <div className="tool-calls-section">
                                    <div className="block-label">🔧 Tool Calls</div>
                                    <div className="tool-calls-list">
                                        {stream!.toolCalls.map((tc, i) => (
                                            <div key={i} className="tool-call-badge">
                                                <span className="tool-name">{tc.tool}</span>
                                                {tc.result && (
                                                    <span className="tool-result">
                                                        {tc.result.length > 100 ? tc.result.slice(0, 100) + '...' : tc.result}
                                                    </span>
                                                )}
                                            </div>
                                        ))}
                                    </div>
                                </div>
                            )}

                            {hasReasoning && (
                                <div className="reasoning-block">
                                    <div className="block-label">Reasoning</div>
                                    <div className="streaming-text">{stream!.reasoning}</div>
                                </div>
                            )}

                            {hasContent && (
                                <div className="content-block">
                                    <div className="block-label">Output</div>
                                    <div className="streaming-text">
                                        {stream!.content.replace(/```json\n?|```/g, '').split('{')[0]}
                                    </div>
                                </div>
                            )}

                            {!hasReasoning && !hasContent && !hasToolCalls && !analyzer.error && (
                                <p className="thinking-placeholder">Waiting for response...</p>
                            )}

                            {analyzer.error && (
                                <div className="error-card-content">
                                    <span style={{ color: 'var(--error)', fontWeight: 600 }}>Error: </span>
                                    <span style={{ color: 'var(--text-secondary)' }}>{analyzer.error}</span>
                                </div>
                            )}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
};

export default ModelCard;
