import frappeUIPreset from 'frappe-ui/tailwind'
import colors from 'tailwindcss/colors'
import { safeAreaPlugin } from './tailwind/safeArea.js'

export default {
	presets: [frappeUIPreset],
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
				canvas: '#F8F9FA',
				lime: {
					primary: '#EBF875',
					hover: '#DFF056',
				},
				charcoal: {
					dark: '#141414',
					hover: '#2A2A2A',
				},
				coral: '#F95759',
				skyblock: '#9AD9F5',
				trust: '#00B67A',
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
