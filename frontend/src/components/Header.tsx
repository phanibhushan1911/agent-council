import React from 'react';
import { ThemeToggle } from './common';

interface HeaderProps {
    theme: 'light' | 'dark';
    onThemeToggle: () => void;
}

export const Header: React.FC<HeaderProps> = ({ theme, onThemeToggle }) => {
    return (
        <header className="header">
            <div className="logo">
                <div className="logo-icon">⚡</div>
                Agent Council
            </div>
            <ThemeToggle theme={theme} onToggle={onThemeToggle} />
        </header>
    );
};

export default Header;
