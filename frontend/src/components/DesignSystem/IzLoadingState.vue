<template>
	<div class="space-y-3 animate-pulse" role="status" :aria-label="label">
		<div v-for="n in rows" :key="n" class="h-12 rounded-lg bg-slate-200/70 dark:bg-slate-800/70"></div>
		<span class="sr-only">{{ label }}</span>
	</div>
</template>

<script setup>
defineProps({
	rows: { type: Number, default: 3 },
	label: { type: String, default: 'Loading...' },
})
</script>
