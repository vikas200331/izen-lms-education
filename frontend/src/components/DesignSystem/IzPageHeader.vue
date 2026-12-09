<template>
	<header class="header-frame sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 py-2.5">
		<div class="flex items-center gap-3 min-w-0">
			<slot name="leading" />
			<div class="min-w-0">
				<h1
					class="text-base font-semibold truncate"
					style="color: var(--iz-text-primary)"
				>
					{{ title }}
				</h1>
				<p
					v-if="subtitle"
					class="text-xs truncate"
					style="color: var(--iz-text-secondary)"
				>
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
