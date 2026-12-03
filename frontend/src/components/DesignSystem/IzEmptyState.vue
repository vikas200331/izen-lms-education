<template>
	<div class="iz-card p-8 text-center flex flex-col items-center justify-center">
		<div class="w-11 h-11 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-500 flex items-center justify-center mb-3">
			<slot name="icon">
				<Inbox class="w-5 h-5" />
			</slot>
		</div>
		<h3 class="text-sm font-semibold text-navy-900 dark:text-white">
			{{ title }}
		</h3>
		<p v-if="description" class="mt-1 text-xs text-slate-500 dark:text-slate-400 max-w-sm">
			{{ description }}
		</p>
		<div v-if="$slots.action" class="mt-4">
			<slot name="action" />
		</div>
	</div>
</template>

<script setup>
import { Inbox } from 'lucide-vue-next'

defineProps({
	title: { type: String, required: true },
	description: { type: String, default: '' },
})
</script>
