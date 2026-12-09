<template>
	<div class="iz-card p-4 flex items-start justify-between gap-3" :class="toneClass">
		<div class="min-w-0">
			<div
				class="text-xs font-medium uppercase tracking-wider"
				style="color: var(--iz-text-secondary)"
			>
				{{ label }}
			</div>
			<div
				class="mt-1 text-2xl font-bold tabular-nums"
				style="color: var(--iz-text-primary)"
			>
				{{ value }}
			</div>
			<div
				v-if="hint"
				class="mt-1 text-xs"
				style="color: var(--iz-text-secondary)"
			>
				{{ hint }}
			</div>
		</div>
		<div
			v-if="$slots.icon"
			class="iz-stat-icon w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
			:style="tone === 'default' ? 'background-color: var(--iz-primary-soft); color: var(--iz-primary)' : undefined"
		>
			<slot name="icon" />
		</div>
	</div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
	label: { type: String, required: true },
	value: { type: [String, Number], required: true },
	hint: { type: String, default: '' },
	tone: { type: String, default: 'default' },
})

const toneClass = computed(() => {
	const map = {
		indigo: 'iz-stat-indigo',
		pink: 'iz-stat-pink',
		mint: 'iz-stat-mint',
		peach: 'iz-stat-peach',
	}
	return map[props.tone] || ''
})
</script>
