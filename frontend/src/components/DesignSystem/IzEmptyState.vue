<template>
	<div class="iz-card p-8 text-center flex flex-col items-center justify-center">
		<div
			class="w-11 h-11 rounded-full flex items-center justify-center mb-3"
			style="background-color: var(--iz-primary-soft); color: var(--iz-primary)"
		>
			<slot name="icon">
				<Inbox class="w-5 h-5" />
			</slot>
		</div>
		<h3 class="text-sm font-semibold" style="color: var(--iz-text-primary)">
			{{ title }}
		</h3>
		<p
			v-if="description"
			class="mt-1 text-xs max-w-sm"
			style="color: var(--iz-text-secondary)"
		>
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
