import type { Config } from 'tailwindcss';

/**
 * Design tokens from the pitch deck (CLAUDE.md §11). Keep every colour here so a screen never
 * hard-codes a hex value.
 */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#13202B',
        ink: '#2A3C48',
        teal: '#16A085',
        mint: '#D6F0EA',
        amber: '#C9801A',
        coral: '#D9472B',
        slate: '#6B7B85',
        paper: '#F2F6F7',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(19, 32, 43, 0.06), 0 1px 3px rgba(19, 32, 43, 0.04)',
        pop: '0 12px 32px rgba(19, 32, 43, 0.16)',
      },
      borderRadius: {
        card: '10px',
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '0.875rem' }],
      },
    },
  },
  plugins: [],
} satisfies Config;
