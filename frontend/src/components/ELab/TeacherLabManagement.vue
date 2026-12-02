<template>
	<div class="space-y-6">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h2 class="text-lg font-semibold text-slate-900">{{ __('Teacher Lab Management') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Create labs, experiments, test cases, assignments, and export practical records.') }}</p>
			</div>
			<div class="flex flex-wrap gap-2">
				<Button variant="outline" size="sm" @click="exportCsv('submission_history')">
					{{ __('Export CSV') }}
				</Button>
				<Button variant="solid" size="sm" @click="showCreateLab = !showCreateLab">
					{{ showCreateLab ? __('Close Form') : __('New Programming Lab') }}
				</Button>
			</div>
		</div>

		<!-- Create Lab Form -->
		<div v-if="showCreateLab" class="bg-white border rounded-xl p-4 space-y-3">
			<h3 class="font-medium text-sm text-slate-900">{{ __('Create Programming Lab') }}</h3>
			<div class="grid grid-cols-1 md:grid-cols-4 gap-3">
				<input v-model="newLab.title" type="text" :placeholder="__('Lab Title')" class="border rounded-md px-3 py-2 text-sm" />
				<input v-model="newLab.course" type="text" :placeholder="__('LMS Course ID (optional)')" class="border rounded-md px-3 py-2 text-sm" />
				<input v-model="newLab.batch" type="text" :placeholder="__('LMS Batch ID (optional)')" class="border rounded-md px-3 py-2 text-sm" />
				<input v-model="newLab.academic_period" type="text" :placeholder="__('Academic Period (e.g. 2026-Sem1)')" class="border rounded-md px-3 py-2 text-sm" />
			</div>
			<textarea v-model="newLab.description" rows="2" :placeholder="__('Description')" class="w-full border rounded-md px-3 py-2 text-sm" />
			<div class="flex items-center gap-4 text-xs">
				<label class="flex items-center gap-1.5">
					<input v-model="newLab.is_standalone" type="checkbox" />
					<span>{{ __('Standalone Lab') }}</span>
				</label>
				<label class="flex items-center gap-1.5">
					<input v-model="newLab.published" type="checkbox" />
					<span>{{ __('Published') }}</span>
				</label>
				<Button variant="solid" size="sm" :loading="savingLab" @click="createLab">
					{{ __('Create Lab') }}
				</Button>
			</div>
		</div>

		<!-- Create Experiment Form -->
		<div class="bg-white border rounded-xl p-4 space-y-3">
			<div class="flex items-center justify-between">
				<h3 class="font-medium text-sm text-slate-900">{{ __('Add Experiment to Lab') }}</h3>
				<Button variant="ghost" size="sm" @click="showCreateExp = !showCreateExp">
					{{ showCreateExp ? __('Hide') : __('Add Experiment') }}
				</Button>
			</div>
			<div v-if="showCreateExp" class="space-y-3">
				<div class="grid grid-cols-1 md:grid-cols-3 gap-3">
					<select v-model="newExp.programming_lab" class="border rounded-md px-3 py-2 text-sm">
						<option value="">{{ __('Select Lab') }}</option>
						<option v-for="l in managedLabs" :key="l.name" :value="l.name">{{ l.title }}</option>
					</select>
					<input v-model="newExp.title" type="text" :placeholder="__('Experiment Title')" class="border rounded-md px-3 py-2 text-sm" />
					<select v-model="newExp.difficulty" class="border rounded-md px-3 py-2 text-sm">
						<option value="Beginner">Beginner</option>
						<option value="Intermediate">Intermediate</option>
						<option value="Advanced">Advanced</option>
					</select>
				</div>
				<textarea v-model="newExp.problem_statement" rows="3" :placeholder="__('Problem Statement')" class="w-full border rounded-md px-3 py-2 text-sm" />
				<div class="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
					<select v-model="newExp.evaluation_mode" class="border rounded-md px-2.5 py-2">
						<option value="Combined">Combined</option>
						<option value="Automatic">Automatic</option>
						<option value="Manual">Manual</option>
					</select>
					<input v-model.number="newExp.total_marks" type="number" :placeholder="__('Total Marks')" class="border rounded-md px-2.5 py-2" />
					<input v-model.number="newExp.automatic_marks" type="number" :placeholder="__('Auto Marks')" class="border rounded-md px-2.5 py-2" />
					<input v-model.number="newExp.manual_marks" type="number" :placeholder="__('Manual Marks')" class="border rounded-md px-2.5 py-2" />
				</div>
				<div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
					<textarea v-model="newExp.sample_input" rows="2" :placeholder="__('Sample Input')" class="border rounded-md px-2.5 py-2 font-mono" />
					<textarea v-model="newExp.expected_output" rows="2" :placeholder="__('Expected Output')" class="border rounded-md px-2.5 py-2 font-mono" />
				</div>
				<div class="flex items-center gap-4 text-xs">
					<label class="flex items-center gap-1.5">
						<input v-model="newExp.is_sql_exercise" type="checkbox" />
						<span>{{ __('SQL Exercise (Isolated SQLite)') }}</span>
					</label>
					<Button variant="solid" size="sm" :loading="savingExp" @click="createExperiment">
						{{ __('Save Experiment') }}
					</Button>
				</div>
				<textarea
					v-if="newExp.is_sql_exercise"
					v-model="newExp.sql_setup_script"
					rows="3"
					:placeholder="__('SQL Setup Script (CREATE TABLE / INSERT INTO ...)')"
					class="w-full border rounded-md px-2.5 py-2 font-mono text-xs"
				/>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button, call, toast } from 'frappe-ui'

const props = defineProps<{
	labs: Record<string, any>[]
	defaultCourse?: string
	defaultBatch?: string
}>()

const emit = defineEmits<{
	(e: 'refresh'): void
}>()

const managedLabs = computed(() => props.labs.filter((l) => l.can_manage))
const showCreateLab = ref(false)
const showCreateExp = ref(false)
const savingLab = ref(false)
const savingExp = ref(false)

const newLab = ref({
	title: '',
	course: props.defaultCourse || '',
	batch: props.defaultBatch || '',
	academic_period: '',
	description: '',
	is_standalone: false,
	published: true,
})

const newExp = ref({
	programming_lab: '',
	title: '',
	difficulty: 'Beginner',
	problem_statement: '',
	evaluation_mode: 'Combined',
	total_marks: 20,
	automatic_marks: 10,
	manual_marks: 10,
	sample_input: '',
	expected_output: '',
	is_sql_exercise: false,
	sql_setup_script: '',
})

const createLab = async () => {
	if (!newLab.value.title) return toast.error(__('Lab title is required'))
	savingLab.value = true
	try {
		await call('lms.elab.api.create_lab', { ...newLab.value })
		toast.success(__('Programming Lab created'))
		showCreateLab.value = false
		newLab.value.title = ''
		emit('refresh')
	} catch (err: any) {
		toast.error(err?.message || __('Failed to create lab'))
	} finally {
		savingLab.value = false
	}
}

const createExperiment = async () => {
	if (!newExp.value.programming_lab || !newExp.value.title || !newExp.value.problem_statement) {
		return toast.error(__('Lab, title, and problem statement are required'))
	}
	savingExp.value = true
	try {
		const testCases = newExp.value.expected_output
			? [
					{
						title: 'Sample Test Case',
						input_data: newExp.value.sample_input,
						expected_output: newExp.value.expected_output,
						marks: newExp.value.automatic_marks || newExp.value.total_marks,
						is_hidden: 0,
					},
				]
			: []
		await call('lms.elab.api.create_experiment', {
			...newExp.value,
			test_cases: testCases,
		})
		toast.success(__('Experiment created'))
		showCreateExp.value = false
		newExp.value.title = ''
		emit('refresh')
	} catch (err: any) {
		toast.error(err?.message || __('Failed to create experiment'))
	} finally {
		savingExp.value = false
	}
}

const exportCsv = async (reportType: string) => {
	try {
		const res = await call('lms.elab.reports.export_elab_report_csv', {
			report_type: reportType,
			course: props.defaultCourse || null,
		})
		const blob = new Blob([res.csv], { type: 'text/csv;charset=utf-8;' })
		const url = URL.createObjectURL(blob)
		const a = document.createElement('a')
		a.href = url
		a.download = res.filename || 'elab_report.csv'
		a.click()
		URL.revokeObjectURL(url)
	} catch (err: any) {
		toast.error(err?.message || __('Export failed'))
	}
}
</script>
