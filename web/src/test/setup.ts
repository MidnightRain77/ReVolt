import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

afterEach(() => {
  cleanup();
});

// jsdom has no ResizeObserver; Recharts' ResponsiveContainer needs one to measure its box.
class ResizeObserverStub {
  private readonly callback: ResizeObserverCallback;

  constructor(callback: ResizeObserverCallback) {
    this.callback = callback;
  }

  observe(target: Element): void {
    const rect = { width: 800, height: 320, top: 0, left: 0, bottom: 320, right: 800, x: 0, y: 0 };
    this.callback(
      [{ target, contentRect: rect } as unknown as ResizeObserverEntry],
      this as unknown as ResizeObserver,
    );
  }

  unobserve(): void {}

  disconnect(): void {}
}

vi.stubGlobal('ResizeObserver', ResizeObserverStub);

// Recharts measures label text through getBBox on SVG nodes, which jsdom does not implement.
const svgPrototype = SVGElement.prototype as unknown as { getBBox?: () => DOMRect };
if (!svgPrototype.getBBox) {
  svgPrototype.getBBox = () => ({ x: 0, y: 0, width: 40, height: 12 }) as DOMRect;
}
