<template>
	<div class="flex flex-col border rounded-lg bg-white overflow-hidden h-full">
		<div class="flex items-center justify-between border-b bg-slate-50 px-3 py-1.5">
			<div class="flex items-center gap-1">
				<button
					v-for="tab in tabs"
					:key="tab.key"
					type="button"
					class="px-2.5 py-1 text-xs font-medium rounded transition-colors"
					:class="
						activeTab === tab.key
							? 'bg-slate-900 text-white'
							: 'text-slate-600 hover:bg-slate-200'
					"
					@click="activeTab = tab.key"
				>
					{{ tab.label }}
				</button>
			</div>
			<div v-if="executionResult?.status" class="flex items-center gap-2 text-xs">
				<Badge :theme="statusTheme">{{ executionResult.status }}</Badge>
				<span v-if="executionResult.provider" class="text-slate-500">
					{{ executionResult.provider }}
					<template v-if="executionResult.execution_time_ms">
						• {{ executionResult.execution_time_ms }} ms
					</template>
				</span>
			</div>
		</div>

		<div class="flex-1 p-3 overflow-auto font-mono text-xs bg-slate-950 text-slate-100">
			<div v-if="activeTab === 'stdin'" class="h-full flex flex-col gap-1.5">
				<label class="text-[11px] text-slate-400 font-sans">
					{{ __('Custom Standard Input (stdin)') }}
				</label>
				<textarea
					:value="stdin"
					rows="4"
					class="w-full flex-1 bg-slate-900 text-slate-100 border border-slate-700 rounded p-2 font-mono text-xs focus:outline-none focus:border-slate-500"
					:placeholder="__('Enter custom program input here...')"
					@input="$emit('update:stdin', ($event.target as HTMLTextAreaElement).value)"
				/>
			</div>

			<div v-else-if="activeTab === 'stdout'">
				<div v-if="loading" class="text-slate-400">{{ __('Executing program...') }}</div>
				<pre v-else-if="executionResult?.stdout" class="whitespace-pre-wrap">{{ executionResult.stdout }}</pre>
				<div v-else class="text-slate-500">{{ __('No output yet. Click Run to execute your program.') }}</div>
			</div>

			<div v-else-if="activeTab === 'errors'">
				<div v-if="executionResult?.compile_output" class="mb-3">
					<div class="text-amber-400 font-semibold mb-1">{{ __('Compilation Output') }}</div>
					<pre class="whitespace-pre-wrap text-amber-200">{{ executionResult.compile_output }}</pre>
				</div>
				<div v-if="executionResult?.stderr">
					<div class="text-rose-400 font-semibold mb-1">{{ __('Runtime / Standard Error') }}</div>
					<pre class="whitespace-pre-wrap text-rose-200">{{ executionResult.stderr }}</pre>
				</div>
				<div
					v-if="!executionResult?.compile_output && !executionResult?.stderr"
					class="text-slate-500"
				>
					{{ __('No compilation or runtime errors.') }}
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Badge } from 'frappe-ui'

const props = defineProps<{
	stdin: string
	executionResult: Record<string, any> | null
	loading?: boolean
}>()

defineEmits<{
	(e: 'update:stdin', value: string): void
}>()

const activeTab = ref<'stdin' | 'stdout' | 'errors'>('stdout')

const tabs = [
	{ key: 'stdout' as const, label: __('Output') },
	{ key: 'stdin' as const, label: __('Custom Input') },
	{ key: 'errors' as const, label: __('Errors') },
]

watch(
	() => props.executionResult,
	(res) => {
		if (!res) return
		if (res.compile_output || res.stderr) {
			activeTab.value = 'errors'
		} else {
			activeTab.value = 'stdout'
		}
	}
)

const statusTheme = computed(() => {
	const s = props.executionResult?.status
	if (s === 'Accepted') return 'green'
	if (s === 'Queued' || s === 'Running') return 'blue'
	return 'red'
})
</script>
