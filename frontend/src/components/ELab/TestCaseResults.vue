<template>
	<div class="flex flex-col border rounded-lg bg-white h-full overflow-hidden">
		<div class="px-3 py-2 border-b bg-slate-50 flex items-center justify-between">
			<span class="text-xs font-semibold text-slate-800">
				{{ __('Test Cases & Evaluation') }}
			</span>
			<Badge v-if="submission" :theme="evalTheme" size="sm">
				{{ submission.evaluation_status }}
			</Badge>
		</div>

		<div class="flex-1 overflow-y-auto p-3 space-y-3 text-xs">
			<div v-if="submission" class="rounded-lg border bg-slate-50 p-2.5 space-y-1.5">
				<div class="flex items-center justify-between">
					<span class="text-slate-500">{{ __('Submission') }}</span>
					<span class="font-mono font-medium">{{ submission.name }}</span>
				</div>
				<div class="flex items-center justify-between">
					<span class="text-slate-500">{{ __('Passed Tests') }}</span>
					<span class="font-semibold">
						{{ submission.passed_test_cases }} / {{ submission.total_test_cases }}
					</span>
				</div>
				<div class="flex items-center justify-between">
					<span class="text-slate-500">{{ __('Auto Marks') }}</span>
					<span class="font-semibold">{{ submission.automatic_marks }}</span>
				</div>
				<div v-if="submission.published" class="flex items-center justify-between">
					<span class="text-slate-500">{{ __('Final Marks') }}</span>
					<span class="font-bold text-emerald-700">
						{{ submission.final_marks }} / {{ submission.max_marks }}
					</span>
				</div>
				<div v-if="submission.provider_used" class="flex items-center justify-between">
					<span class="text-slate-500">{{ __('Engine') }}</span>
					<span>{{ submission.provider_used }} ({{ submission.runtime_version || 'default' }})</span>
				</div>
				<div v-if="submission.teacher_comments && submission.published" class="pt-1 border-t">
					<div class="text-slate-500 mb-0.5">{{ __('Teacher Feedback') }}</div>
					<div class="text-slate-800 whitespace-pre-wrap">{{ submission.teacher_comments }}</div>
				</div>
			</div>

			<div v-if="results.length === 0" class="text-slate-500 text-center py-6">
				{{ __('Run sample tests or submit your code to see test case results.') }}
			</div>

			<div
				v-for="(tc, idx) in results"
				:key="idx"
				class="rounded-lg border p-2.5 space-y-1.5"
				:class="tc.passed ? 'border-emerald-200 bg-emerald-50/40' : 'border-rose-200 bg-rose-50/40'"
			>
				<div class="flex items-center justify-between gap-2">
					<span class="font-medium text-slate-900">
						{{ tc.test_case_title || `Test Case #${idx + 1}` }}
						<span v-if="tc.is_hidden" class="text-[10px] text-slate-500 ml-1">({{ __('Hidden') }})</span>
					</span>
					<Badge :theme="tc.passed ? 'green' : 'red'" size="sm">
						{{ tc.status || (tc.passed ? 'Passed' : 'Failed') }}
					</Badge>
				</div>
				<div v-if="!tc.is_hidden" class="space-y-1 text-[11px] font-mono">
					<div v-if="tc.expected_output !== undefined">
						<span class="text-slate-500 font-sans">{{ __('Expected:') }}</span>
						<pre class="bg-white border rounded p-1 mt-0.5 whitespace-pre-wrap">{{ tc.expected_output }}</pre>
					</div>
					<div v-if="tc.actual_output !== undefined">
						<span class="text-slate-500 font-sans">{{ __('Actual:') }}</span>
						<pre class="bg-white border rounded p-1 mt-0.5 whitespace-pre-wrap">{{ tc.actual_output }}</pre>
					</div>
					<div v-if="tc.error_output" class="text-rose-700">
						<pre class="bg-white border border-rose-200 rounded p-1 whitespace-pre-wrap">{{ tc.error_output }}</pre>
					</div>
				</div>
				<div v-if="tc.execution_time_ms" class="text-[10px] text-slate-500">
					{{ tc.execution_time_ms }} ms
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Badge } from 'frappe-ui'

const props = defineProps<{
	results: Record<string, any>[]
	submission?: Record<string, any> | null
}>()

const evalTheme = computed(() => {
	const st = props.submission?.evaluation_status
	if (st === 'Published' || st === 'Evaluated') return 'green'
	if (st === 'Resubmission Requested') return 'orange'
	return 'blue'
})
</script>
