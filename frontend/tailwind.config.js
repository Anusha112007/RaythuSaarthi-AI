/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        forest: {
          DEFAULT: '#166534',
          dark: '#114d28',
          light: '#1d7e42',
          soft: '#e8f3ec',
        },
        sage: {
          DEFAULT: '#84A98C',
          light: '#c9dacd',
          dark: '#5e8166',
        },
        amberwarm: {
          DEFAULT: '#D97706',
          soft: '#fef3c7',
        },
        canvas: '#F8FAF7',
        charcoal: '#172522',
      },
      fontFamily: {
        sans: ['Manrope', 'Inter', 'Noto Sans Telugu', 'system-ui', 'sans-serif'],
        telugu: ['Noto Sans Telugu', 'Manrope', 'sans-serif'],
      },
    },
  },
  plugins: [],
};
