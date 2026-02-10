import React from 'react';
import { SunIcon, MoonIcon } from './Icons';

interface ThemeToggleProps {
    theme: 'light' | 'dark';
    onToggle: () => void;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ theme, onToggle }) => {
    return (
        <div className="theme-toggle">
            <SunIcon />
            <div
                className={`toggle-switch ${theme === 'dark' ? 'active' : ''}`}
                onClick={onToggle}
                role="switch"
                aria-checked={theme === 'dark'}
                aria-label="Toggle dark mode"
            />
            <MoonIcon />
        </div>
    );
};

export default ThemeToggle;
