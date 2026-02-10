import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Header } from '../Header';

describe('Header', () => {
    it('renders the logo text', () => {
        render(<Header theme="light" onThemeToggle={vi.fn()} />);
        expect(screen.getByText('Agent Council')).toBeInTheDocument();
    });

    it('renders the logo icon', () => {
        render(<Header theme="light" onThemeToggle={vi.fn()} />);
        expect(screen.getByText('⚡')).toBeInTheDocument();
    });

    it('calls onThemeToggle when toggle is clicked', () => {
        const onToggle = vi.fn();
        render(<Header theme="light" onThemeToggle={onToggle} />);

        const toggle = screen.getByRole('switch');
        fireEvent.click(toggle);

        expect(onToggle).toHaveBeenCalledTimes(1);
    });

    it('shows correct state for dark theme', () => {
        render(<Header theme="dark" onThemeToggle={vi.fn()} />);

        const toggle = screen.getByRole('switch');
        expect(toggle).toHaveAttribute('aria-checked', 'true');
    });

    it('shows correct state for light theme', () => {
        render(<Header theme="light" onThemeToggle={vi.fn()} />);

        const toggle = screen.getByRole('switch');
        expect(toggle).toHaveAttribute('aria-checked', 'false');
    });
});
