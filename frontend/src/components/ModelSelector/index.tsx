import React from 'react';
import { ChevronIcon } from '../common';

interface ModelOption {
    id: string;
    label: string;
    icon?: string;
}

interface ModelSelectorProps {
    catalog: ModelOption[];
    selectedModels: string[];
    maxModels: number;
    isOpen: boolean;
    onToggleOpen: () => void;
    onToggleModel: (modelId: string) => void;
}

export const ModelSelector: React.FC<ModelSelectorProps> = ({
    catalog,
    selectedModels,
    maxModels,
    isOpen,
    onToggleOpen,
    onToggleModel,
}) => {
    const selectedSet = new Set(selectedModels);

    return (
        <div className="model-selector">
            <button
                type="button"
                className="model-trigger"
                onClick={onToggleOpen}
                aria-haspopup="listbox"
                aria-expanded={isOpen}
            >
                {selectedModels.length} models
                <ChevronIcon />
            </button>

            {isOpen && (
                <div className="model-dropdown" role="listbox">
                    {catalog.map((model) => {
                        const selected = selectedSet.has(model.id);
                        const canToggle = selected
                            ? selectedModels.length > 2
                            : selectedModels.length < maxModels;

                        return (
                            <div
                                key={model.id}
                                className="model-item"
                                role="option"
                                aria-selected={selected}
                            >
                                <div className="model-info">
                                    <div className="model-icon">
                                        {model.icon || model.label.charAt(0)}
                                    </div>
                                    <span className="model-name">{model.label}</span>
                                </div>
                                <div
                                    className={`model-toggle ${selected ? 'on' : ''} ${!canToggle ? 'disabled' : ''}`}
                                    onClick={() => canToggle && onToggleModel(model.id)}
                                    role="switch"
                                    aria-checked={selected}
                                    aria-disabled={!canToggle}
                                />
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
};

export default ModelSelector;
