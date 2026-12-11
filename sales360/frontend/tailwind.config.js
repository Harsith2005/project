/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        primary: { 50: '#EEF2FF', 100: '#E0E7FF', 200: '#C7D2FE', 500: '#6366F1', 600: '#4F46E5', 700: '#4338CA' },
        secondary: { 500: '#8B5CF6', 600: '#7C3AED' },
        ink: { DEFAULT: '#0F172A', muted: '#64748B' },
        canvas: '#F8FAFC',
        success: '#16A34A',
        warning: '#F59E0B',
        danger: '#DC2626',
      },
      boxShadow: { card: '0 1px 2px 0 rgb(15 23 42 / 0.04)', pop: '0 10px 30px -10px rgb(15 23 42 / 0.25)' },
      keyframes: {
        'fade-in': { from: { opacity: 0, transform: 'translateY(4px)' }, to: { opacity: 1, transform: 'none' } },
      },
      animation: { 'fade-in': 'fade-in .15s ease-out' },
    },
  },
  plugins: [],
}
