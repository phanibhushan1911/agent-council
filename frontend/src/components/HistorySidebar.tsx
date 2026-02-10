import React, { useState, useEffect } from 'react';

interface ConversationSummary {
    id: string;
    timestamp: string;
    prompt: string;
    mode: string;
    models: string[];
    synthesisPreview: string;
    success: boolean;
}

interface HistorySidebarProps {
    isOpen: boolean;
    onClose: () => void;
    onSelectConversation: (id: string) => void;
}

export const HistorySidebar: React.FC<HistorySidebarProps> = ({
    isOpen,
    onClose,
    onSelectConversation,
}) => {
    const [conversations, setConversations] = useState<ConversationSummary[]>([]);
    const [searchQuery, setSearchQuery] = useState('');
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        if (isOpen) {
            loadHistory();
        }
    }, [isOpen]);

    const loadHistory = async () => {
        setLoading(true);
        try {
            const res = await fetch('/api/history');
            const data = await res.json();
            setConversations(data.conversations || []);
        } catch (e) {
            console.error('Failed to load history:', e);
        } finally {
            setLoading(false);
        }
    };

    const handleDelete = async (id: string, e: React.MouseEvent) => {
        e.stopPropagation();
        if (!confirm('Delete this conversation?')) return;

        try {
            await fetch(`/api/history/${id}`, { method: 'DELETE' });
            setConversations(prev => prev.filter(c => c.id !== id));
        } catch (e) {
            console.error('Failed to delete:', e);
        }
    };

    const filteredConversations = conversations.filter(c =>
        c.prompt.toLowerCase().includes(searchQuery.toLowerCase())
    );

    const formatDate = (timestamp: string) => {
        const date = new Date(timestamp);
        const now = new Date();
        const isToday = date.toDateString() === now.toDateString();
        const isYesterday = new Date(now.setDate(now.getDate() - 1)).toDateString() === date.toDateString();

        if (isToday) return 'Today';
        if (isYesterday) return 'Yesterday';
        return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    };

    // Group by date
    const grouped: Record<string, ConversationSummary[]> = {};
    filteredConversations.forEach(c => {
        const key = formatDate(c.timestamp);
        if (!grouped[key]) grouped[key] = [];
        grouped[key].push(c);
    });

    if (!isOpen) return null;

    return (
        <div className="history-sidebar">
            <div className="history-header">
                <h3>History</h3>
                <button className="history-close" onClick={onClose}>×</button>
            </div>

            <input
                type="text"
                className="history-search"
                placeholder="Search conversations..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
            />

            <div className="history-list">
                {loading ? (
                    <div className="history-loading">Loading...</div>
                ) : filteredConversations.length === 0 ? (
                    <div className="history-empty">No conversations yet</div>
                ) : (
                    Object.entries(grouped).map(([date, items]) => (
                        <div key={date} className="history-group">
                            <div className="history-date">{date}</div>
                            {items.map(c => (
                                <div
                                    key={c.id}
                                    className="history-item"
                                    onClick={() => onSelectConversation(c.id)}
                                >
                                    <div className="history-item-prompt">
                                        {c.prompt.length > 60 ? c.prompt.slice(0, 60) + '...' : c.prompt}
                                    </div>
                                    <div className="history-item-meta">
                                        <span className={`history-mode ${c.mode}`}>{c.mode}</span>
                                        <span className="history-models">{c.models.length} models</span>
                                        <button
                                            className="history-delete"
                                            onClick={(e) => handleDelete(c.id, e)}
                                            title="Delete"
                                        >
                                            🗑
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    ))
                )}
            </div>
        </div>
    );
};

export default HistorySidebar;
