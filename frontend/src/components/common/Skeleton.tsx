import React from 'react';

interface SkeletonProps {
    className?: string;
    width?: string;
    height?: string;
}

export const Skeleton: React.FC<SkeletonProps> = ({
    className = '',
    width = '100%',
    height = '1rem'
}) => (
    <div
        className={`skeleton shimmer ${className}`}
        style={{ width, height }}
    />
);

export const SkeletonCard: React.FC = () => (
    <div className="skeleton-card">
        <div className="skeleton-header">
            <div className="skeleton-badge">
                <Skeleton width="32px" height="32px" className="skeleton-avatar" />
                <Skeleton width="120px" height="16px" />
            </div>
            <Skeleton width="60px" height="14px" />
        </div>
        <div className="skeleton-content">
            <Skeleton width="95%" height="14px" />
            <Skeleton width="80%" height="14px" />
            <Skeleton width="88%" height="14px" />
            <Skeleton width="70%" height="14px" />
        </div>
    </div>
);

export const SkeletonText: React.FC<{ lines?: number }> = ({ lines = 3 }) => (
    <div className="skeleton-text">
        {Array.from({ length: lines }).map((_, i) => (
            <Skeleton
                key={i}
                width={`${90 - i * 10}%`}
                height="14px"
            />
        ))}
    </div>
);

export const LatencyBar: React.FC<{
    latencyMs: number;
    maxMs?: number
}> = ({ latencyMs, maxMs = 30000 }) => {
    const percentage = Math.min((latencyMs / maxMs) * 100, 100);
    const color = latencyMs < 5000
        ? 'var(--success, #22c55e)'
        : latencyMs < 15000
            ? 'var(--warning, #f59e0b)'
            : 'var(--error, #ef4444)';

    return (
        <div className="latency-bar-container">
            <div
                className="latency-bar-fill"
                style={{
                    width: `${percentage}%`,
                    background: color,
                }}
            />
            <span className="latency-text">
                {latencyMs >= 1000
                    ? `${(latencyMs / 1000).toFixed(1)}s`
                    : `${latencyMs}ms`
                }
            </span>
        </div>
    );
};

export default Skeleton;
