<template>
	<div class="space-y-6">
		<div class="flex items-center justify-between">
			<div>
				<h2 class="text-lg font-semibold text-slate-900">{{ __('Execution Engine Comparison & Health') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Live provider diagnostics, runtime availability, and execution metrics.') }}</p>
			</div>
			<Button variant="outline" size="sm" :loading="loading" @click="load">{{ __('Refresh') }}</Button>
		</div>

		<div class="grid grid-cols-1 md:grid-cols-3 gap-4">
			<div
				v-for="p in comparison.providers || []"
				:key="p.provider"
				class="bg-white border rounded-xl p-4 space-y-2 text-xs"
			>
				<div class="flex items-center justify-between">
					<h3 class="text-sm font-semibold text-slate-900">{{ p.provider }}</h3>
					<Badge :theme="p.healthy ? 'green' : 'red'">
						{{ p.healthy ? __('Online') : __('Offline') }}
					</Badge>
				</div>
				<div class="text-slate-600 space-y-1">
					<div><span class="font-medium">{{ __('Latency:') }}</span> {{ p.api_latency_ms ?? '—' }} ms</div>
					<div><span class="font-medium">{{ __('Total Runs:') }}</span> {{ p.total_executions }}</div>
					<div><span class="font-medium">{{ __('Success Rate:') }}</span> {{ p.success_rate_pct ?? '—' }}%</div>
					<div><span class="font-medium">{{ __('Languages:') }}</span> {{ p.language_availability }}</div>
					<div><span class="font-medium">{{ __('Timeout:') }}</span> {{ p.timeout_enforcement }}</div>
					<div><span class="font-medium">{{ __('Memory:') }}</span> {{ p.memory_restrictions }}</div>
					<div><span class="font-medium">{{ __('Hosting:') }}</span> {{ p.hosting_requirements }}</div>
					<div v-if="p.error" class="text-rose-600">{{ p.error }}</div>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Badge, Button, call } from 'frappe-ui'

const comparison = ref<Record<string, any>>({})
const loading = ref(false)

const load = async () => {
	loading.value = true
	try {
		comparison.value = await call('lms.elab.api.compare_execution_engines')
	} finally {
		loading.value = false
	}
}

onMounted(load)
</script>
