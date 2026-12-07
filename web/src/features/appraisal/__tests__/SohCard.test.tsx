import { render, screen } from '@testing-library/react';
import { SohCard } from '../SohCard';

const baseProps = {
  sohMean: 95.861,
  sohSigma: 0.3559,
  ciLow: 95.276,
  ciHigh: 96.447,
  lcb: 95.2756,
  tiersPresent: ['A', 'B', 'C'],
};

describe('SohCard', () => {
  it('renders the SoH together with its 90% CI, sigma and LCB', () => {
    render(<SohCard {...baseProps} />);

    expect(screen.getByText('95.9')).toBeInTheDocument();
    expect(screen.getByText(/90% CI 95.3 – 96.4%/)).toBeInTheDocument();
    expect(screen.getByText(/σ 0\.36 pts/)).toBeInTheDocument();
    expect(screen.getByText(/LCB 95.3%/)).toBeInTheDocument();
  });

  it('fills the segmented bar proportionally and greys out a missing evidence tier', () => {
    const { container } = render(<SohCard {...baseProps} />);

    const cells = screen.getAllByTestId(/soh-cell-/);
    expect(cells).toHaveLength(10);
    // 95.861% of ten cells: nine full cells and a 0.586-filled tenth.
    const fills = cells.map((cell) => Number(cell.getAttribute('data-fill')));
    expect(fills.slice(0, 9)).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1]);
    expect(fills[9]).toBeCloseTo(0.586, 3);

    const chips = Array.from(container.querySelectorAll('[data-present]'));
    expect(chips).toHaveLength(4);
    const missing = chips.filter((chip) => chip.getAttribute('data-present') === 'false');
    expect(missing).toHaveLength(1);
    expect(missing[0]?.textContent).toContain('Prior');
    expect(missing[0]?.className).toContain('text-slate/60');
  });
});
