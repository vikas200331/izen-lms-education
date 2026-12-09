<template>
	<div
		role="radiogroup"
		:aria-label="__('Theme appearance')"
		class="inline-flex items-center rounded-lg border p-0.5 transition-colors"
		:style="{
			backgroundColor: 'var(--iz-surface-secondary)',
			borderColor: 'var(--iz-border)',
		}"
	>
		<button
			v-for="option in options"
			:key="option.value"
			type="button"
			role="radio"
			:aria-checked="themePreference === option.value"
			:aria-label="option.label"
			:title="option.label"
			@click="setThemePreference(option.value)"
			class="inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-all focus-visible:outline-none"
			:class="[
				compact ? 'px-2 py-1 text-xs' : 'px-3 py-1.5 text-xs',
				themePreference === option.value
					? 'shadow-sm'
					: 'hover:opacity-90',
			]"
			:style="
				themePreference === option.value
					? {
							backgroundColor: 'var(--iz-surface-main)',
							color: 'var(--iz-primary)',
						}
					: {
							color: 'var(--iz-text-secondary)',
						}
			"
		>
			<component :is="option.icon" class="size-3.5 shrink-0" />
			<span v-if="!iconOnly">{{ option.label }}</span>
		</button>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Monitor, Moon, Sun } from 'lucide-vue-next'
import { setThemePreference, themePreference } from '@/utils/theme'
import type { ThemePreference } from '@/utils/theme'

withDefaults(
	defineProps<{
		compact?: boolean
		iconOnly?: boolean
	}>(),
	{
		compact: false,
		iconOnly: false,
	}
)

const options = computed<
	Array<{ value: ThemePreference; label: string; icon: any }>
>(() => [
	{ value: 'light', label: __('Light'), icon: Sun },
	{ value: 'dark', label: __('Dark'), icon: Moon },
	{ value: 'system', label: __('System'), icon: Monitor },
])
</script>
