<template>
	<div class="space-y-4">
		<div class="flex flex-wrap items-center justify-between gap-2">
			<h2 class="text-lg font-semibold text-slate-900">{{ __('Submission Review & Evaluation') }}</h2>
			<Button variant="outline" size="sm" @click="loadSubmissions">{{ __('Refresh') }}</Button>
		</div>

		<div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
			<!-- Submissions List -->
			<div class="lg:col-span-5 bg-white border rounded-xl overflow-hidden">
				<div class="divide-y max-h-[540px] overflow-y-auto">
					<button
						v-for="sub in submissions"
						:key="sub.name"
						type="button"
						class="w-full text-left p-3 hover:bg-slate-50 flex items-center justify-between gap-2"
						:class="selected?.name === sub.name ? 'bg-slate-100' : ''"
						@click="selectSubmission(sub.name)"
					>
						<div class="min-w-0">
							<div class="font-medium text-sm text-slate-900 truncate">{{ sub.student_name || sub.student }}</div>
							<div class="text-xs text-slate-500 truncate">{{ sub.experiment_title || sub.experiment }} • {{ sub.language }}</div>
						</div>
						<div class="text-right shrink-0">
							<Badge :theme="sub.published ? 'green' : 'blue'" size="sm">{{ sub.evaluation_status }}</Badge>
							<div class="text-xs font-semibold mt-1">{{ sub.final_marks }} / {{ sub.max_marks }}</div>
						</div>
					</button>
					<div v-if="submissions.length === 0" class="p-6 text-center text-xs text-slate-500">
						{{ __('No submissions to review.') }}
					</div>
				</div>
			</div>

			<!-- Evaluation Panel -->
			<div class="lg:col-span-7 bg-white border rounded-xl p-4 space-y-4">
				<template v-if="selected">
					<div class="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
						<div>
							<h3 class="font-semibold text-slate-900">{{ selected.student_name || selected.student }}</h3>
							<p class="text-xs text-slate-500">{{ selected.name }} • {{ selected.language }} • {{ selected.provider_used }}</p>
						</div>
						<Button variant="outline" size="sm" @click="reEvaluate">
							{{ __('Re-evaluate Auto Tests') }}
						</Button>
					</div>

					<div>
						<div class="text-xs font-semibold text-slate-600 mb-1">{{ __('Submitted Source Code') }}</div>
						<pre class="bg-slate-950 text-slate-100 rounded-lg p-3 text-xs font-mono overflow-x-auto max-h-60">{{ selected.source_code }}</pre>
					</div>

					<div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
						<div class="p-2.5 bg-slate-50 rounded border">
							<div class="text-slate-500">{{ __('Automatic Marks') }}</div>
							<div class="text-base font-bold">{{ selected.automatic_marks }}</div>
						</div>
						<div class="p-2.5 bg-slate-50 rounded border">
							<div class="text-slate-500">{{ __('Manual Marks') }}</div>
							<input v-model.number="manualMarks" type="number" step="0.5" min="0" class="w-full border rounded px-2 py-1 mt-1 text-sm font-semibold bg-white" />
						</div>
						<div class="p-2.5 bg-slate-50 rounded border">
							<div class="text-slate-500">{{ __('Max Marks') }}</div>
							<div class="text-base font-bold">{{ selected.max_marks }}</div>
						</div>
					</div>

					<div>
						<label class="text-xs font-medium text-slate-700">{{ __('Teacher Comments') }}</label>
						<textarea v-model="comments" rows="3" class="w-full border rounded-md p-2 text-sm mt-1" :placeholder="__('Add feedback on code quality, logic, documentation...')" />
					</div>

					<div class="flex flex-wrap gap-2">
						<Button variant="solid" size="sm" :loading="saving" @click="submitEvaluation('Published')">
							{{ __('Save & Publish Marks') }}
						</Button>
						<Button variant="outline" size="sm" :loading="saving" @click="submitEvaluation('Resubmission Requested')">
							{{ __('Request Resubmission') }}
						</Button>
					</div>
				</template>
				<div v-else class="text-sm text-slate-500 py-12 text-center">
					{{ __('Select a student submission from the left to review and grade.') }}
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Badge, Button, call, toast } from 'frappe-ui'

const submissions = ref<Record<string, any>[]>([])
const selected = ref<Record<string, any> | null>(null)
const manualMarks = ref(0)
const comments = ref('')
const saving = ref(false)

const loadSubmissions = async () => {
	submissions.value = await call('lms.elab.api.get_lab_submissions_for_review')
}

const selectSubmission = async (name: string) => {
	const res = await call('lms.elab.api.get_submission_results', { submission: name })
	selected.value = res.submission
	manualMarks.value = Number(res.submission?.manual_marks || 0)
	comments.value = res.submission?.teacher_comments || ''
}

const reEvaluate = async () => {
	if (!selected.value) return
	await call('lms.elab.api.re_evaluate_submission', { submission: selected.value.name })
	toast.success(__('Re-evaluation complete'))
	await selectSubmission(selected.value.name)
	await loadSubmissions()
}

const submitEvaluation = async (status: string) => {
	if (!selected.value) return
	saving.value = true
	try {
		await call('lms.elab.api.evaluate_submission', {
			submission: selected.value.name,
			manual_marks: manualMarks.value,
			comments: comments.value,
			status,
		})
		toast.success(__('Evaluation saved'))
		await selectSubmission(selected.value.name)
		await loadSubmissions()
	} catch (err: any) {
		toast.error(err?.message || __('Evaluation failed'))
	} finally {
		saving.value = false
	}
}

onMounted(loadSubmissions)
</script>
