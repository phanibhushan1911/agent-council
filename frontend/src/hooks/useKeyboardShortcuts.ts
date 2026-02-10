import { useEffect, useCallback } from 'react';

interface KeyboardShortcutsConfig {
    onSubmit?: () => void;
    onEscape?: () => void;
    onClearInput?: () => void;
    disabled?: boolean;
}

export function useKeyboardShortcuts({
    onSubmit,
    onEscape,
    onClearInput,
    disabled = false,
}: KeyboardShortcutsConfig) {
    const handleKeyDown = useCallback((e: KeyboardEvent) => {
        if (disabled) return;

        // Cmd/Ctrl + Enter to submit
        if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
            e.preventDefault();
            onSubmit?.();
            return;
        }

        // Escape to close dropdowns
        if (e.key === 'Escape') {
            e.preventDefault();
            onEscape?.();
            return;
        }

        // Cmd/Ctrl + K to clear input (common pattern)
        if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
            e.preventDefault();
            onClearInput?.();
            return;
        }
    }, [disabled, onSubmit, onEscape, onClearInput]);

    useEffect(() => {
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [handleKeyDown]);
}

export default useKeyboardShortcuts;
