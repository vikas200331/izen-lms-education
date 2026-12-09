import frappeUIPreset from 'frappe-ui/tailwind'
import colors from 'tailwindcss/colors'
import { safeAreaPlugin } from './tailwind/safeArea.js'

export default {
	presets: [frappeUIPreset],
	darkMode: ['selector', '[data-theme="dark"]'],
	content: [
		'./index.html',
		'./src/**/*.{vue,js,ts,jsx,tsx}',
		'./node_modules/frappe-ui/src/**/*.{vue,js,ts,jsx,tsx}',
		'../node_modules/frappe-ui/src/**/*.{vue,js,ts,jsx,tsx}',
		'./node_modules/frappe-ui/frappe/**/*.{vue,js,ts,jsx,tsx}',
		'../node_modules/frappe-ui/frappe/**/*.{vue,js,ts,jsx,tsx}',
	],
	theme: {
		extend: {
			fontFamily: {
				sans: ['"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'sans-serif'],
			},
			colors: {
				iz: {
					bg: 'var(--iz-bg-main)',
					surface: 'var(--iz-surface-main)',
					secondarySurface: 'var(--iz-surface-secondary)',
					primary: 'var(--iz-primary)',
					secondary: 'var(--iz-secondary)',
					accent: 'var(--iz-accent)',
					text: 'var(--iz-text-primary)',
					muted: 'var(--iz-text-secondary)',
					border: 'var(--iz-border)',
					success: 'var(--iz-success)',
					warning: 'var(--iz-warning)',
					danger: 'var(--iz-danger)',
					pastelBlue: '#A5B4FC',
					pastelPink: '#FBCFE8',
					lavender: '#C4B5FD',
					mint: '#A7F3D0',
					peach: '#FED7AA',
					sky: '#BAE6FD',
				},
				navy: {
					700: '#334155',
					800: '#25263A',
					900: '#27334B',
				},
				slate: colors.slate,
				emerald: colors.emerald,
				indigo: colors.indigo,
				violet: colors.violet,
				purple: colors.purple,
				cyan: colors.cyan,
			},
			strokeWidth: {
				1.5: '1.5',
			},
			screens: {
				'2xl': '1600px',
				'3xl': '1920px',
			},
		},
	},
	plugins: [safeAreaPlugin],
}
