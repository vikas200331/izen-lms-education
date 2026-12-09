import {
	setThemePreference,
	theme,
	themePreference,
	toggleTheme,
} from '@/utils/theme'

export function useTheme() {
	return {
		theme,
		themePreference,
		setThemePreference,
		toggleTheme,
	}
}

export { setThemePreference, theme, themePreference, toggleTheme }
