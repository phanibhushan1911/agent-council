import React, { useState, useEffect } from 'react';

interface ModelMetric {
    model: string;
    totalQueries: number;
    successCount: number;
    successRate: number;
    avgLatencyMs: number;
    totalInputTokens: number;
    totalOutputTokens: number;
}

interface DashboardMetrics {
    totalConversations: number;
    avgModelsPerQuery: number;
    mostUsedModels: string[];
    models: ModelMetric[];
}

interface DashboardProps {
    onBack: () => void;
}

export const Dashboard: React.FC<DashboardProps> = ({ onBack }) => {
    const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        loadMetrics();
    }, []);

    const loadMetrics = async () => {
        try {
            const res = await fetch('/api/metrics');
            const data = await res.json();
            setMetrics(data);
        } catch (e) {
            console.error('Failed to load metrics:', e);
        } finally {
            setLoading(false);
        }
    };

    const getModelShortName = (id: string) => {
        const parts = id.split('/');
        return parts[parts.length - 1]?.replace(':free', '') || id;
    };

    const getLatencyColor = (ms: number) => {
        if (ms < 2000) return 'var(--accent)';
        if (ms < 5000) return '#f59e0b';
        return '#ef4444';
    };

    if (loading) {
        return (
            <div className="dashboard">
                <div className="dashboard-header">
                    <button onClick={onBack} className="back-btn">← Back</button>
                    <h2>Model Performance Dashboard</h2>
                </div>
                <div className="dashboard-loading">Loading metrics...</div>
            </div>
        );
    }

    if (!metrics || metrics.totalConversations === 0) {
        return (
            <div className="dashboard">
                <div className="dashboard-header">
                    <button onClick={onBack} className="back-btn">← Back</button>
                    <h2>Model Performance Dashboard</h2>
                </div>
                <div className="dashboard-empty">
                    <p>No data yet. Run some council queries to see metrics!</p>
                </div>
            </div>
        );
    }

    const maxLatency = Math.max(...metrics.models.map(m => m.avgLatencyMs), 1);

    return (
        <div className="dashboard">
            <div className="dashboard-header">
                <button onClick={onBack} className="back-btn">← Back</button>
                <h2>Model Performance Dashboard</h2>
            </div>

            {/* Overview Cards */}
            <div className="dashboard-overview">
                <div className="overview-card">
                    <div className="overview-value">{metrics.totalConversations}</div>
                    <div className="overview-label">Total Queries</div>
                </div>
                <div className="overview-card">
                    <div className="overview-value">{metrics.avgModelsPerQuery}</div>
                    <div className="overview-label">Avg Models/Query</div>
                </div>
                <div className="overview-card">
                    <div className="overview-value">{metrics.models.length}</div>
                    <div className="overview-label">Models Used</div>
                </div>
            </div>

            {/* Model Performance Table */}
            <div className="dashboard-section">
                <h3>Model Performance</h3>
                <div className="metrics-table">
                    <div className="metrics-header">
                        <span>Model</span>
                        <span>Queries</span>
                        <span>Success Rate</span>
                        <span>Avg Latency</span>
                    </div>
                    {metrics.models.map(m => (
                        <div key={m.model} className="metrics-row">
                            <div className="metrics-model">{getModelShortName(m.model)}</div>
                            <div className="metrics-queries">{m.totalQueries}</div>
                            <div className="metrics-success">
                                <span style={{ color: m.successRate >= 90 ? 'var(--accent)' : m.successRate >= 70 ? '#f59e0b' : '#ef4444' }}>
                                    {m.successRate}%
                                </span>
                            </div>
                            <div className="metrics-latency">
                                <div className="latency-bar-bg">
                                    <div
                                        className="latency-bar-fg"
                                        style={{
                                            width: `${(m.avgLatencyMs / maxLatency) * 100}%`,
                                            background: getLatencyColor(m.avgLatencyMs)
                                        }}
                                    />
                                </div>
                                <span className="latency-value">{(m.avgLatencyMs / 1000).toFixed(1)}s</span>
                            </div>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
};

export default Dashboard;
