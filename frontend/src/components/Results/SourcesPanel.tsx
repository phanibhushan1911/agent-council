import React from 'react';

interface SourceItem {
    id: string;
    title: string;
    url: string;
    snippet: string;
}

interface SourcesPanelProps {
    sources: SourceItem[];
}

export const SourcesPanel: React.FC<SourcesPanelProps> = ({ sources }) => {
    if (sources.length === 0) return null;

    return (
        <div style={{ marginTop: '32px' }}>
            <h3 className="section-title">Sources</h3>
            <div style={{ display: 'grid', gap: '12px' }}>
                {sources.map((source) => (
                    <div
                        key={source.id}
                        style={{
                            background: 'var(--bg-card)',
                            border: '1px solid var(--border-color)',
                            borderRadius: 'var(--radius-md)',
                            padding: '16px',
                        }}
                    >
                        <a
                            href={source.url}
                            target="_blank"
                            rel="noreferrer"
                            style={{
                                color: 'var(--accent)',
                                fontWeight: 600,
                                textDecoration: 'none'
                            }}
                        >
                            [{source.id}] {source.title}
                        </a>
                        <p style={{
                            marginTop: '8px',
                            color: 'var(--text-secondary)',
                            fontSize: '0.9rem'
                        }}>
                            {source.snippet}
                        </p>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default SourcesPanel;
