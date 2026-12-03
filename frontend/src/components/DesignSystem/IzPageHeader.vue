<template>
	<header class="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 bg-surface-white px-5 min-h-[48px] py-2.5">
		<div class="flex items-center gap-3 min-w-0">
			<slot name="leading" />
			<div class="min-w-0">
				<h1 class="text-base font-semibold text-navy-900 dark:text-white truncate">
					{{ title }}
				</h1>
				<p v-if="subtitle" class="text-xs text-slate-500 dark:text-slate-400 truncate">
					{{ subtitle }}
				</p>
			</div>
			<slot name="badges" />
		</div>
		<div class="flex flex-wrap items-center gap-2">
			<slot name="actions" />
		</div>
	</header>
</template>

<script setup>
defineProps({
	title: { type: String, required: true },
	subtitle: { type: String, default: '' },
})
</script>
