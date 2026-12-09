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
				<Button variant="solid" size="sm" @click="toggleCreateForm">
					{{ showCreateLab ? __('Close Form') : __('New Programming Lab') }}
				</Button>
			</div>
		</div>

		<!-- Create / Edit Lab Form -->
		<div v-if="showCreateLab" class="iz-card p-4 space-y-3">
			<div class="flex items-center justify-between">
				<h3 class="font-medium text-sm" style="color: var(--iz-text-primary)">
					{{ editingLabName ? __('Edit Programming Lab') : __('Create Programming Lab') }}
				</h3>
				<button
					v-if="editingLabName"
					type="button"
					class="text-xs font-medium hover:underline"
					style="color: var(--iz-text-secondary)"
					@click="cancelEditLab"
				>
					{{ __('Cancel Edit') }}
				</button>
			</div>
			<div class="grid grid-cols-1 md:grid-cols-4 gap-3">
				<input v-model="newLab.title" type="text" :placeholder="__('Lab Title')" class="iz-input" />
				<input v-model="newLab.course" type="text" :placeholder="__('LMS Course ID (optional)')" class="iz-input" />
				<input v-model="newLab.batch" type="text" :placeholder="__('LMS Batch ID (optional)')" class="iz-input" />
				<input v-model="newLab.academic_period" type="text" :placeholder="__('Academic Period (e.g. 2026-Sem1)')" class="iz-input" />
			</div>
			<textarea v-model="newLab.description" rows="2" :placeholder="__('Description')" class="iz-input w-full" />
			<div class="flex flex-wrap items-center gap-4 text-xs">
				<label class="flex items-center gap-1.5">
					<input v-model="newLab.is_standalone" type="checkbox" />
					<span>{{ __('Standalone Lab') }}</span>
				</label>
				<label class="flex items-center gap-1.5">
					<input v-model="newLab.published" type="checkbox" />
					<span>{{ __('Published') }}</span>
				</label>
				<Button variant="solid" size="sm" :loading="savingLab" @click="saveLab">
					{{ editingLabName ? __('Save Changes') : __('Create Lab') }}
				</Button>
			</div>
		</div>

		<!-- Managed Programming Labs List (Edit / Delete for Authorized Roles) -->
		<div v-if="managedLabs.length" class="iz-card p-4 space-y-3">
			<h3 class="font-medium text-sm" style="color: var(--iz-text-primary)">
				{{ __('Manage Programming Labs') }}
			</h3>
			<div class="divide-y" style="border-color: var(--iz-border-subtle)">
				<div
					v-for="lab in managedLabs"
					:key="lab.name"
					class="py-3 first:pt-0 last:pb-0 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
				>
					<div class="min-w-0">
						<div class="flex items-center gap-2">
							<span class="font-semibold text-sm truncate" style="color: var(--iz-text-primary)">
								{{ lab.title }}
							</span>
							<span class="iz-badge" :class="lab.published ? 'iz-badge-success' : 'iz-badge-warning'">
								{{ lab.published ? __('Published') : __('Draft') }}
							</span>
						</div>
						<div class="text-xs mt-0.5" style="color: var(--iz-text-secondary)">
							<span v-if="lab.course_title">{{ lab.course_title }}</span>
							<span v-else-if="lab.course">{{ lab.course }}</span>
							<span v-else-if="lab.is_standalone">{{ __('Standalone Lab') }}</span>
							<span v-if="lab.academic_period"> • {{ lab.academic_period }}</span>
							• {{ lab.experiment_count || 0 }} {{ __('Experiments') }}
						</div>
					</div>
					<div class="flex items-center gap-2 shrink-0">
						<Button variant="outline" size="sm" @click="startEditLab(lab)">
							{{ __('Edit') }}
						</Button>
						<Button
							variant="outline"
							size="sm"
							theme="red"
							:loading="deletingLab === lab.name"
							@click="confirmDeleteLab(lab)"
						>
							{{ __('Delete') }}
						</Button>
					</div>
				</div>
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
import { computed, ref, watch } from 'vue'
import { Button, call, toast } from 'frappe-ui'

const props = defineProps<{
	labs: Record<string, any>[]
	defaultCourse?: string
	defaultBatch?: string
	initialEditLab?: Record<string, any> | null
}>()

const emit = defineEmits<{
	(e: 'refresh'): void
	(e: 'clear-edit'): void
}>()

const managedLabs = computed(() => props.labs.filter((l) => l.can_manage))
const showCreateLab = ref(false)
const showCreateExp = ref(false)
const savingLab = ref(false)
const savingExp = ref(false)
const deletingLab = ref<string | null>(null)
const editingLabName = ref<string | null>(null)

const blankLabForm = () => ({
	title: '',
	course: props.defaultCourse || '',
	batch: props.defaultBatch || '',
	academic_period: '',
	description: '',
	is_standalone: false,
	published: true,
})

const newLab = ref(blankLabForm())

function startEditLab(lab: Record<string, any>) {
	editingLabName.value = lab.name
	newLab.value = {
		title: lab.title || '',
		course: lab.course || '',
		batch: lab.batch || '',
		academic_period: lab.academic_period || '',
		description: lab.description || '',
		is_standalone: Boolean(lab.is_standalone),
		published: Boolean(lab.published),
	}
	showCreateLab.value = true
}

function cancelEditLab() {
	editingLabName.value = null
	newLab.value = blankLabForm()
	showCreateLab.value = false
	emit('clear-edit')
}

function toggleCreateForm() {
	if (showCreateLab.value) {
		cancelEditLab()
	} else {
		editingLabName.value = null
		newLab.value = blankLabForm()
		showCreateLab.value = true
	}
}

watch(
	() => props.initialEditLab,
	(lab) => {
		if (lab) startEditLab(lab)
	},
	{ immediate: true }
)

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

const saveLab = async () => {
	if (!newLab.value.title) return toast.error(__('Lab title is required'))
	savingLab.value = true
	try {
		if (editingLabName.value) {
			await call('lms.elab.api.update_lab', {
				lab: editingLabName.value,
				...newLab.value,
			})
			toast.success(__('Programming Lab updated'))
		} else {
			await call('lms.elab.api.create_lab', { ...newLab.value })
			toast.success(__('Programming Lab created'))
		}
		cancelEditLab()
		emit('refresh')
	} catch (err: any) {
		toast.error(err?.message || __('Failed to save lab'))
	} finally {
		savingLab.value = false
	}
}

const confirmDeleteLab = async (lab: Record<string, any>) => {
	if (!window.confirm(__('Delete Programming Lab "{0}"?').format(lab.title || lab.name))) return
	deletingLab.value = lab.name
	try {
		await call('lms.elab.api.delete_lab', { lab: lab.name })
		toast.success(__('Programming Lab deleted'))
		if (editingLabName.value === lab.name) {
			cancelEditLab()
		}
		emit('refresh')
	} catch (err: any) {
		toast.error(err?.message || __('Failed to delete lab'))
	} finally {
		deletingLab.value = null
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
