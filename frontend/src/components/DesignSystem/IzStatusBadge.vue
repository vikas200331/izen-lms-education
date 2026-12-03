<template>
	<span
		class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border"
		:class="badgeClass"
	>
		<span class="w-1.5 h-1.5 rounded-full" :class="dotClass"></span>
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
	Published: 'bg-emerald-50 text-emerald-800 border-emerald-200',
	Approved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
	Accepted: 'bg-emerald-50 text-emerald-800 border-emerald-200',
	Completed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
	Pending: 'bg-amber-50 text-amber-800 border-amber-200',
	Draft: 'bg-slate-100 text-slate-700 border-slate-200',
	Failed: 'bg-red-50 text-red-700 border-red-200',
	Rejected: 'bg-red-50 text-red-700 border-red-200',
}

const DOTS = {
	Published: 'bg-emerald-600',
	Approved: 'bg-emerald-600',
	Accepted: 'bg-emerald-600',
	Completed: 'bg-emerald-600',
	Pending: 'bg-amber-600',
	Draft: 'bg-slate-500',
	Failed: 'bg-red-600',
	Rejected: 'bg-red-600',
}

const badgeClass = computed(() => TONES[props.status] || 'bg-blue-50 text-blue-800 border-blue-200')
const dotClass = computed(() => DOTS[props.status] || 'bg-blue-600')
</script>
