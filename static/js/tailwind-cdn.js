// Tailwind CDN (dev only, TAILWIND_USE_CDN=True): the same theme as static/src/input.css,
// so brand-* classes and shadow-soft exist in dev as they do in the compiled CSS.
window.tailwind = window.tailwind || {};
window.tailwind.config = {
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        brand: {
          50: '#EEF2FF', 100: '#E0E7FF', 200: '#C7D2FE', 300: '#A5B4FC', 400: '#818CF8',
          500: '#4F46E5', 600: '#3730A3', 700: '#1A237E', 800: '#111C4E', 900: '#0F172A', 950: '#050A14',
          primary: '#1A237E', secondary: '#0D9488', accent: '#FBBF24',
        },
      },
      boxShadow: {
        soft: '0 1px 2px rgba(15, 23, 42, 0.04)',
        panel: '0 8px 30px rgba(15, 23, 42, 0.18)',
      },
    },
  },
};
