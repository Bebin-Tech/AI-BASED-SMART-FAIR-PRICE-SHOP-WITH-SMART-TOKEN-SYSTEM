const colors = Object.fromEntries(
  ['primary-900', 'primary-700', 'primary-500', 'primary-100', 'primary-50',
    'accent-600', 'accent-400', 'accent-100', 'ink', 'text', 'muted', 'border',
    'surface', 'canvas', 'sidebar', 'success', 'warning', 'danger', 'info']
    .map(name => [name, `var(--color-${name})`]),
)

export default {
  theme: {
    extend: {
      colors,
      fontFamily: { sans: ['Inter Variable', 'sans-serif'], heading: ['Plus Jakarta Sans Variable', 'sans-serif'] },
      screens: { xs: '360px' },
      borderRadius: { input: '8px', control: '12px', panel: '16px', sheet: '24px' },
    },
  },
}
