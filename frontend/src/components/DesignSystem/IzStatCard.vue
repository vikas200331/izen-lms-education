<template>
	<div class="iz-card p-4 flex items-start justify-between gap-3">
		<div class="min-w-0">
			<div class="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
				{{ label }}
			</div>
			<div class="mt-1 text-2xl font-bold text-navy-900 dark:text-white tabular-nums">
				{{ value }}
			</div>
			<div v-if="hint" class="mt-1 text-xs text-slate-500 dark:text-slate-400">
				{{ hint }}
			</div>
		</div>
		<div
			v-if="$slots.icon"
			class="w-9 h-9 rounded-lg bg-slate-100 dark:bg-slate-800 text-navy-900 dark:text-slate-200 flex items-center justify-center shrink-0"
		>
			<slot name="icon" />
		</div>
	</div>
</template>

<script setup>
defineProps({
	label: { type: String, required: true },
	value: { type: [String, Number], required: true },
	hint: { type: String, default: '' },
})
</script>
