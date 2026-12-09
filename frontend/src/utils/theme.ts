import { ref } from 'vue'

export type Theme = 'light' | 'dark'
export type ThemePreference = Theme | 'system'
export type BgStyle = 'aurora' | 'waves' | 'gradient' | 'dots' | 'abstract' | 'glass'

export const BG_STYLES: Array<{ id: BgStyle; label: string; recommended?: boolean }> = [
	{ id: 'aurora', label: 'Soft Aurora', recommended: true },
	{ id: 'waves', label: 'Elegant Waves' },
	{ id: 'gradient', label: 'Modern Gradient' },
	{ id: 'dots', label: 'Minimal Dots' },
	{ id: 'abstract', label: 'Abstract Learning' },
	{ id: 'glass', label: 'Premium Glass' },
]

const BG_STYLE_KEY = 'izBgStyle'
const VALID_BG_STYLES = new Set<string>(BG_STYLES.map((s) => s.id))

// Two keys, deliberately.
//
// `themePreference` holds what the user chose, including 'system'. `theme`
// holds the RESOLVED light/dark value — and has to keep doing so, because
// CodeEditor.vue reads `localStorage.getItem('theme') === 'dark'` directly. If
// 'system' were written into `theme`, that read would silently fall back to
// light for every system-dark user.
const PREFERENCE_KEY = 'themePreference'
const RESOLVED_KEY = 'theme'

const prefersDark = (): boolean =>
	typeof window !== 'undefined' &&
	typeof window.matchMedia === 'function' &&
	window.matchMedia('(prefers-color-scheme: dark)').matches

const safeGet = (key: string): string | null => {
	try {
		return typeof localStorage !== 'undefined' ? localStorage.getItem(key) : null
	} catch {
		return null
	}
}

const safeSet = (key: string, value: string): void => {
	try {
		if (typeof localStorage !== 'undefined') {
			localStorage.setItem(key, value)
		}
	} catch {
		// Private-mode or restricted storage
	}
}

const storedPreference = (): ThemePreference => {
	const stored = safeGet(PREFERENCE_KEY)
	if (stored === 'light' || stored === 'dark' || stored === 'system') {
		return stored
	}
	// No preference key yet: inherit whatever the old single-key setup resolved
	// to, so an existing user's choice survives the upgrade rather than snapping
	// to system on first load after deploy.
	const legacy = safeGet(RESOLVED_KEY)
	return legacy === 'dark' || legacy === 'light' ? legacy : 'system'
}

const resolve = (preference: ThemePreference): Theme =>
	preference === 'system' ? (prefersDark() ? 'dark' : 'light') : preference

const themePreference = ref<ThemePreference>(storedPreference())
const theme = ref<Theme>(resolve(themePreference.value))

const paint = (resolved: Theme): void => {
	if (typeof document !== 'undefined') {
		document.documentElement.setAttribute('data-theme', resolved)
	}
	safeSet(RESOLVED_KEY, resolved)
	theme.value = resolved
}

const setThemePreference = (preference: ThemePreference): void => {
	themePreference.value = preference
	safeSet(PREFERENCE_KEY, preference)
	paint(resolve(preference))
}

// Toggling from 'system' commits to the opposite of whatever system currently
// resolves to, which is what a user flipping a switch means by it.
const toggleTheme = (): void => {
	setThemePreference(theme.value === 'dark' ? 'light' : 'dark')
}

// Paint at module init rather than from a component's onMounted. The previous
// arrangement had UserDropdown call applyTheme(theme.value) on mount, which
// under a tri-state preference would rewrite a 'system' choice into a concrete
// light/dark on every load. Painting here also removes the flash of the wrong
// theme between first paint and that component mounting.
if (typeof document !== 'undefined') {
	// paint(), not a bare setAttribute: `theme` is the resolved key CodeEditor.vue
	// reads directly, and on a load where the user never touches the theme control
	// nothing else writes it — leaving every code editor light inside a dark app.
	paint(theme.value)
	// Writing the resolved key needs the preference written beside it. Otherwise
	// storedPreference()'s legacy fallback reads that value back on the next load
	// as a concrete choice, pinning a 'system' user to whatever their OS happened
	// to be at first paint. The fallback only has to serve the upgrade from the
	// old single-key setup, and it already ran above.
	safeSet(PREFERENCE_KEY, themePreference.value)
}

// While the preference is 'system', follow the OS live rather than only at
// load. Registered once at module scope; there is exactly one theme.
if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
	window
		.matchMedia('(prefers-color-scheme: dark)')
		.addEventListener('change', () => {
			if (themePreference.value === 'system') paint(resolve('system'))
		})
}

const storedBgStyle = (): BgStyle => {
	const stored = safeGet(BG_STYLE_KEY)
	return stored && VALID_BG_STYLES.has(stored) ? (stored as BgStyle) : 'aurora'
}

const bgStyle = ref<BgStyle>(storedBgStyle())

const paintBgStyle = (style: BgStyle): void => {
	if (typeof document !== 'undefined') {
		document.documentElement.setAttribute('data-bg-style', style)
	}
	safeSet(BG_STYLE_KEY, style)
	bgStyle.value = style
}

const setBgStyle = (style: BgStyle): void => {
	if (!VALID_BG_STYLES.has(style)) return
	paintBgStyle(style)
}

if (typeof document !== 'undefined') {
	paintBgStyle(bgStyle.value)
}

export { bgStyle, setBgStyle, setThemePreference, theme, themePreference, toggleTheme }
