<template>
	<span class="iz-badge" :class="badgeClass">
		<span class="w-1.5 h-1.5 rounded-full" :style="{ backgroundColor: dotColor }"></span>
		{{ label || status }}
	</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
	status: { type: String, required: true },
	label: { type: String, default: '' },
})

const TONES = {
	Published: 'iz-badge-success',
	Approved: 'iz-badge-success',
	Accepted: 'iz-badge-success',
	Completed: 'iz-badge-success',
	Pending: 'iz-badge-warning',
	Draft: 'iz-badge-neutral',
	Failed: 'iz-badge-danger',
	Rejected: 'iz-badge-danger',
}

const DOTS = {
	Published: 'var(--iz-success)',
	Approved: 'var(--iz-success)',
	Accepted: 'var(--iz-success)',
	Completed: 'var(--iz-success)',
	Pending: 'var(--iz-warning)',
	Draft: 'var(--iz-text-secondary)',
	Failed: 'var(--iz-danger)',
	Rejected: 'var(--iz-danger)',
}

const badgeClass = computed(() => TONES[props.status] || 'iz-badge-info')
const dotColor = computed(() => DOTS[props.status] || 'var(--iz-info)')
</script>
