<template>
	<div class="flex flex-col h-[calc(100vh-4rem)] bg-slate-50">
		<!-- Top Toolbar -->
		<div class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-white border-b">
			<div class="flex items-center gap-3 min-w-0">
				<Button variant="ghost" size="sm" @click="$emit('back')">
					<template #icon><span class="lucide-arrow-left size-4" /></template>
				</Button>
				<div class="min-w-0">
					<h1 class="text-sm sm:text-base font-semibold text-slate-900 truncate">
						{{ experiment.title }}
					</h1>
					<div class="flex flex-wrap items-center gap-2 text-xs text-slate-500">
						<Badge theme="gray" size="sm">{{ experiment.difficulty }}</Badge>
						<span>{{ __('Marks:') }} {{ experiment.total_marks }}</span>
						<span v-if="activeAssignment?.due_date">
							• {{ __('Due:') }} {{ activeAssignment.due_date }}
						</span>
					</div>
				</div>
			</div>

			<div class="flex flex-wrap items-center gap-2">
				<LanguageSelector
					v-model="selectedLanguage"
					:languages="languages"
					@update:modelValue="onLanguageChange"
				/>
				<Button variant="outline" size="sm" :loading="savingDraft" @click="saveDraft(false)">
					{{ __('Save') }}
				</Button>
				<Button variant="ghost" size="sm" @click="resetCode">
					{{ __('Reset') }}
				</Button>
				<Button variant="outline" size="sm" :loading="running" @click="runCode(false)">
					<template #prefix><span class="lucide-play size-3.5" /></template>
					{{ __('Run') }}
				</Button>
				<Button
					v-if="publicTestCases.length"
					variant="outline"
					size="sm"
					:loading="running"
					@click="runCode(true)"
				>
					{{ __('Run Sample Tests') }}
				</Button>
				<Button variant="solid" size="sm" :loading="submitting" @click="submitSolution">
					{{ __('Submit') }}
				</Button>
			</div>
		</div>

		<!-- Responsive 4-panel IDE Grid -->
		<div class="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-3 p-3 overflow-hidden min-h-0">
			<!-- LEFT PANEL: Problem Statement & Instructions -->
			<div class="lg:col-span-3 bg-white border rounded-lg p-4 overflow-y-auto space-y-4 text-sm">
				<div>
					<h2 class="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
						{{ __('Problem Statement') }}
					</h2>
					<div class="prose prose-sm max-w-none text-slate-800" v-html="safeProblemHtml" />
				</div>

				<div v-if="experiment.instructions">
					<h2 class="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1.5">
						{{ __('Instructions') }}
					</h2>
					<div class="prose prose-sm max-w-none text-slate-700" v-html="safeInstructionsHtml" />
				</div>

				<div v-if="experiment.sample_input || experiment.expected_output" class="space-y-2">
					<div v-if="experiment.sample_input">
						<div class="text-xs font-semibold text-slate-600 mb-1">{{ __('Sample Input') }}</div>
						<pre class="bg-slate-900 text-slate-100 rounded p-2 text-xs font-mono overflow-x-auto">{{ experiment.sample_input }}</pre>
					</div>
					<div v-if="experiment.expected_output">
						<div class="text-xs font-semibold text-slate-600 mb-1">{{ __('Expected Output') }}</div>
						<pre class="bg-slate-900 text-slate-100 rounded p-2 text-xs font-mono overflow-x-auto">{{ experiment.expected_output }}</pre>
					</div>
				</div>

				<div v-if="experiment.sql_setup_script" class="space-y-1">
					<div class="text-xs font-semibold text-slate-600">{{ __('SQL Schema / Initial Data') }}</div>
					<pre class="bg-slate-100 text-slate-800 rounded p-2 text-[11px] font-mono overflow-x-auto">{{ experiment.sql_setup_script }}</pre>
				</div>

				<div class="pt-2 border-t text-xs text-slate-500 space-y-1">
					<div>{{ __('Evaluation:') }} {{ experiment.evaluation_mode }}</div>
					<div v-if="experiment.evaluation_mode === 'Combined'">
						{{ __('Auto:') }} {{ experiment.automatic_marks }} | {{ __('Manual:') }} {{ experiment.manual_marks }}
					</div>
					<div>{{ __('Limits:') }} {{ experiment.time_limit_seconds }}s / {{ experiment.memory_limit_mb }} MB</div>
				</div>
			</div>

			<!-- CENTER + BOTTOM PANELS: Editor + Output -->
			<div class="lg:col-span-6 flex flex-col gap-3 min-h-0">
				<div class="flex-1 min-h-[280px]">
					<CodeEditor
						v-model="sourceCode"
						:language="currentLangMeta?.monaco_id || 'python'"
						:filename="currentLangMeta?.filename || 'main.py'"
						:saved-indicator="draftStatusText"
						@save="saveDraft(false)"
						@run="runCode(false)"
					/>
				</div>
				<div class="h-56 shrink-0">
					<CodeOutput
						v-model:stdin="customInput"
						:execution-result="executionResult"
						:loading="running"
					/>
				</div>
			</div>

			<!-- RIGHT PANEL: Test Case Results & Submission Status -->
			<div class="lg:col-span-3 min-h-0">
				<TestCaseResults
					:results="displayedTestResults"
					:submission="latestSubmission"
				/>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Badge, Button, call, toast } from 'frappe-ui'
import DOMPurify from 'dompurify'
import CodeEditor from './CodeEditor.vue'
import LanguageSelector, { type LanguageOption } from './LanguageSelector.vue'
import CodeOutput from './CodeOutput.vue'
import TestCaseResults from './TestCaseResults.vue'

const props = defineProps<{
	experimentId: string
}>()

defineEmits<{
	(e: 'back'): void
}>()

const experiment = ref<Record<string, any>>({})
const languages = ref<LanguageOption[]>([])
const publicTestCases = ref<Record<string, any>[]>([])
const drafts = ref<Record<string, any>[]>([])
const assignments = ref<Record<string, any>[]>([])

const selectedLanguage = ref('Python')
const sourceCode = ref('')
const customInput = ref('')
const executionResult = ref<Record<string, any> | null>(null)
const sampleResults = ref<Record<string, any>[]>([])
const latestSubmission = ref<Record<string, any> | null>(null)
const submissionResults = ref<Record<string, any>[]>([])

const savingDraft = ref(false)
const running = ref(false)
const submitting = ref(false)
const draftStatusText = ref('')
let autosaveTimer: ReturnType<typeof setTimeout> | null = null

const currentLangMeta = computed(() =>
	languages.value.find((l) => l.language === selectedLanguage.value)
)

const activeAssignment = computed(() => assignments.value[0] || null)

const safeProblemHtml = computed(() =>
	DOMPurify.sanitize(experiment.value.problem_statement || '')
)
const safeInstructionsHtml = computed(() =>
	DOMPurify.sanitize(experiment.value.instructions || '')
)

const displayedTestResults = computed(() =>
	submissionResults.value.length ? submissionResults.value : sampleResults.value
)

const loadLanguageBuffer = (lang: string) => {
	const draft = drafts.value.find((d) => d.language === lang)
	if (draft) {
		sourceCode.value = draft.source_code || ''
		customInput.value = draft.custom_input || experiment.value.sample_input || ''
		draftStatusText.value = __('Draft loaded')
	} else {
		const spec = languages.value.find((l) => l.language === lang)
		sourceCode.value = spec?.starter_code || ''
		customInput.value = experiment.value.sample_input || ''
		draftStatusText.value = ''
	}
}

const loadDetails = async () => {
	const res = await call('lms.elab.api.get_experiment_details', {
		experiment: props.experimentId,
	})
	experiment.value = res.experiment || {}
	languages.value = res.languages || []
	publicTestCases.value = res.public_test_cases || []
	drafts.value = res.drafts || []
	assignments.value = res.assignments || []

	if (experiment.value.is_sql_exercise && languages.value.some((l) => l.language === 'SQL')) {
		selectedLanguage.value = 'SQL'
	} else if (drafts.value.length && languages.value.some((l) => l.language === drafts.value[0].language)) {
		selectedLanguage.value = drafts.value[0].language
	} else if (languages.value.length) {
		selectedLanguage.value = languages.value[0].language
	}
	loadLanguageBuffer(selectedLanguage.value)
}

const onLanguageChange = (lang: string) => {
	selectedLanguage.value = lang
	loadLanguageBuffer(lang)
}

const resetCode = () => {
	const spec = currentLangMeta.value
	sourceCode.value = spec?.starter_code || ''
	draftStatusText.value = __('Reset to starter template')
}

const saveDraft = async (silent = false) => {
	if (!props.experimentId) return
	savingDraft.value = true
	try {
		await call('lms.elab.api.save_lab_draft', {
			experiment: props.experimentId,
			language: selectedLanguage.value,
			source_code: sourceCode.value,
			custom_input: customInput.value,
		})
		draftStatusText.value = __('Saved')
		if (!silent) toast.success(__('Draft saved'))
	} catch (err: any) {
		if (!silent) toast.error(err?.message || __('Failed to save draft'))
	} finally {
		savingDraft.value = false
	}
}

watch(sourceCode, () => {
	draftStatusText.value = __('Unsaved changes')
	if (autosaveTimer) clearTimeout(autosaveTimer)
	autosaveTimer = setTimeout(() => {
		saveDraft(true)
	}, 4000)
})

const runCode = async (runSampleTests = false) => {
	running.value = true
	try {
		const res = await call('lms.elab.api.execute_lab_code', {
			experiment: props.experimentId,
			language: selectedLanguage.value,
			source_code: sourceCode.value,
			custom_input: customInput.value,
			run_sample_tests: runSampleTests ? 1 : 0,
		})
		executionResult.value = res
		if (runSampleTests && res.sample_test_results) {
			sampleResults.value = res.sample_test_results
			submissionResults.value = []
		}
	} catch (err: any) {
		toast.error(err?.message || __('Execution failed'))
	} finally {
		running.value = false
	}
}

const submitSolution = async () => {
	submitting.value = true
	try {
		const res = await call('lms.elab.api.submit_lab_solution', {
			experiment: props.experimentId,
			language: selectedLanguage.value,
			source_code: sourceCode.value,
			assignment: activeAssignment.value?.name || null,
		})
		latestSubmission.value = res.submission || null
		submissionResults.value = res.test_case_results || []
		toast.success(__('Solution submitted and evaluated'))
	} catch (err: any) {
		toast.error(err?.message || __('Submission failed'))
	} finally {
		submitting.value = false
	}
}

onMounted(() => {
	loadDetails()
})

onBeforeUnmount(() => {
	if (autosaveTimer) clearTimeout(autosaveTimer)
})
</script>
