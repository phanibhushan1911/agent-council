import { useState, useCallback, useEffect } from 'react';
import { fetchModels } from '../api';
import { ModelOption } from '../types';

const STORAGE_KEY = 'agent-council-models';

export function useModels(defaultModels: string[] = []) {
    const [catalog, setCatalog] = useState<ModelOption[]>([]);
    const [selectedModels, setSelectedModels] = useState<string[]>([]);
    const [maxModels, setMaxModels] = useState(5);
    const [isLoading, setIsLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);

    // Load catalog and restore selection
    useEffect(() => {
        async function init() {
            try {
                setIsLoading(true);
                const data = await fetchModels();
                setCatalog(data.catalog);
                setMaxModels(data.maxModels);

                // Restore from localStorage or use defaults
                const saved = localStorage.getItem(STORAGE_KEY);
                if (saved) {
                    try {
                        const parsed = JSON.parse(saved);
                        if (Array.isArray(parsed) && parsed.length >= 2) {
                            const validModels = parsed.filter((id: string) =>
                                data.catalog.some((m: ModelOption) => m.id === id)
                            );
                            if (validModels.length >= 2) {
                                setSelectedModels(validModels);
                                setIsLoading(false);
                                return;
                            }
                        }
                    } catch { /* ignore parse errors */ }
                }

                // Use defaults from API or provided defaults
                setSelectedModels(data.default?.length >= 2 ? data.default : defaultModels);
            } catch (e) {
                setError(e instanceof Error ? e.message : 'Failed to load models');
            } finally {
                setIsLoading(false);
            }
        }
        init();
    }, [defaultModels]);

    // Persist selection
    useEffect(() => {
        if (selectedModels.length > 0) {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(selectedModels));
        }
    }, [selectedModels]);

    const toggleModel = useCallback((modelId: string) => {
        setSelectedModels(prev => {
            const has = prev.includes(modelId);
            if (has) {
                // Don't go below 2 models
                if (prev.length <= 2) return prev;
                return prev.filter(id => id !== modelId);
            } else {
                // Don't exceed max
                if (prev.length >= maxModels) return prev;
                return [...prev, modelId];
            }
        });
    }, [maxModels]);

    const getModelLabel = useCallback((id: string) => {
        return catalog.find(m => m.id === id)?.label || id.split('/').pop()?.replace(':free', '') || id;
    }, [catalog]);

    const getModelIcon = useCallback((id: string) => {
        const m = catalog.find(c => c.id === id);
        return m?.icon || m?.label.charAt(0) || '?';
    }, [catalog]);

    return {
        catalog,
        selectedModels,
        maxModels,
        isLoading,
        error,
        toggleModel,
        getModelLabel,
        getModelIcon,
    };
}

export default useModels;
