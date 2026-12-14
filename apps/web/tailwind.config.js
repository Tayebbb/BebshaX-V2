/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class', '[data-theme="dark"]'],
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: 'var(--bg)',
        surface: 'var(--surface)',
        'surface-2': 'var(--surface-2)',
        ink: 'var(--ink)',
        'ink-2': 'var(--ink-2)',
        border: 'var(--border)',
        evidence: 'var(--evidence)',
        synthetic: 'var(--synthetic)',
        assumption: 'var(--assumption)',
        alarm: 'var(--alarm)',
      },
      fontFamily: {
        // The Bengali faces are deliberately absent from the default stacks.
        // Naming them here makes the browser fetch them on every English
        // page, because Tailwind emits the utility as soon as any component
        // uses it. The Bengali stacks are set in index.css under the
        // `html[data-language="bn"]` attribute instead.
        ui: ['Geist', 'sans-serif'],
        display: ['Geist', 'serif'],
        'bn-ui': ['Hind Siliguri', 'sans-serif'],
        'bn-editorial': ['Noto Serif Bengali', 'serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      fontSize: {
        12: ['12px', '1.4'],
        14: ['14px', '1.45'],
        16: ['16px', '1.5'],
        18: ['18px', '1.5'],
        22: ['22px', '1.35'],
        28: ['28px', '1.25'],
        36: ['36px', '1.15'],
        48: ['48px', '1.05'],
        64: ['64px', '1.04'],
        80: ['80px', '1.02'],
      },
      borderRadius: {
        6: '6px',
        10: '10px',
        full: '999px',
      },
      maxWidth: {
        1200: '1200px',
        720: '720px',
      },
      transitionTimingFunction: {
        ledger: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      transitionDuration: {
        150: '150ms',
        250: '250ms',
        400: '400ms',
        700: '700ms',
      },
      spacing: {
        1: '4px',
        2: '8px',
        3: '12px',
        4: '16px',
        5: '20px',
        6: '24px',
        8: '32px',
        10: '40px',
        12: '48px',
        16: '64px',
      },
    },
  },
  plugins: [],
}
