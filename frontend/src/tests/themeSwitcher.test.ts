import { describe, expect, it, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import ThemeSwitcher from '@/components/ThemeSwitcher.vue'
import { setThemePreference, theme, themePreference } from '@/utils/theme'

describe('ThemeSwitcher', () => {
	beforeEach(() => {
		;(globalThis as any).__ = (s: string) => s
		localStorage.clear()
		setThemePreference('light')
	})

	it('renders Light, Dark, and System options with accessible radio roles', () => {
		const wrapper = mount(ThemeSwitcher, {
			global: {
				mocks: { __: (s: string) => s },
			},
		})
		const radios = wrapper.findAll('[role="radio"]')
		expect(radios).toHaveLength(3)
		expect(radios[0].attributes('aria-checked')).toBe('true')
		expect(radios[1].attributes('aria-checked')).toBe('false')
		expect(radios[2].attributes('aria-checked')).toBe('false')
	})

	it('switches immediately between light, dark, and system and persists preference', async () => {
		const wrapper = mount(ThemeSwitcher, {
			global: {
				mocks: { __: (s: string) => s },
			},
		})
		const radios = wrapper.findAll('[role="radio"]')

		await radios[1].trigger('click')
		expect(themePreference.value).toBe('dark')
		expect(theme.value).toBe('dark')
		expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
		expect(localStorage.getItem('themePreference')).toBe('dark')

		await radios[2].trigger('click')
		expect(themePreference.value).toBe('system')
		expect(localStorage.getItem('themePreference')).toBe('system')

		await radios[0].trigger('click')
		expect(themePreference.value).toBe('light')
		expect(theme.value).toBe('light')
		expect(document.documentElement.getAttribute('data-theme')).toBe('light')
	})
})
