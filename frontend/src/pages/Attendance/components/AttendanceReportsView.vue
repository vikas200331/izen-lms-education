<template>
	<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-5">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Attendance Reports & Analytics') }}</h2>
			<div class="flex items-center gap-2">
				<Button size="sm" variant="outline" @click="exportReport('xlsx')">{{ __('Export Excel') }}</Button>
				<Button size="sm" variant="outline" @click="exportReport('pdf')">{{ __('Export PDF') }}</Button>
			</div>
		</div>

		<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
			<FormControl v-model="reportType" type="select" :options="reportOptions" :label="__('Report Type')" />
			<FormControl v-model="filters.academic_year" type="text" :label="__('Academic Year')" placeholder="2026-27" />
			<FormControl v-model="filters.batch" type="select" :options="batchOptions" :label="__('Batch')" />
			<FormControl v-model="filters.from_date" type="date" :label="__('From Date')" />
			<FormControl v-model="filters.to_date" type="date" :label="__('To Date')" />
		</div>

		<div v-if="reportRes.data" class="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
			<table class="min-w-full divide-y divide-slate-200 dark:divide-slate-800 text-xs">
				<thead class="bg-slate-50 dark:bg-slate-800">
					<tr>
						<th v-for="col in reportRes.data.columns" :key="col.fieldname" class="px-3 py-2.5 text-left font-semibold text-slate-700 dark:text-slate-200">
							{{ __(col.label) }}
						</th>
					</tr>
				</thead>
				<tbody class="divide-y divide-slate-100 dark:divide-slate-800 bg-white dark:bg-slate-900">
					<tr v-for="(row, idx) in reportRes.data.rows" :key="idx">
						<td v-for="col in reportRes.data.columns" :key="col.fieldname" class="px-3 py-2 text-slate-700 dark:text-slate-300">
							{{ row[col.fieldname] ?? '-' }}
						</td>
					</tr>
					<tr v-if="!reportRes.data.rows?.length">
						<td :colspan="reportRes.data.columns?.length || 1" class="px-3 py-6 text-center text-slate-500">
							{{ __('No records found for selected filters.') }}
						</td>
					</tr>
				</tbody>
			</table>
		</div>
	</div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Button, createResource, FormControl } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const reportType = ref('daily_attendance')
const filters = reactive({
	academic_year: '',
	batch: '',
	from_date: '',
	to_date: '',
})

const reportOptions = [
	{ label: 'Daily Attendance Report', value: 'daily_attendance' },
	{ label: 'Monthly Attendance Report', value: 'monthly_attendance' },
	{ label: 'Student Attendance History', value: 'student_history' },
	{ label: 'Course-wise Attendance Report', value: 'course_wise' },
	{ label: 'Batch-wise Attendance Report', value: 'batch_wise' },
	{ label: 'Low Attendance Report', value: 'low_attendance' },
	{ label: 'Teacher Attendance Report', value: 'teacher_attendance' },
	{ label: 'QR Attendance Report', value: 'qr_attendance' },
	{ label: 'Live Class Participation Report', value: 'live_class_participation' },
	{ label: 'Attendance Correction Audit Report', value: 'correction_audit' },
]

const filterOpts = createResource({
	url: 'lms.attendance.api.get_attendance_filter_options',
	auto: true,
})

const batchOptions = computed(() => [
	{ label: __('All Batches'), value: '' },
	...(filterOpts.data?.batches || []).map((b) => ({ label: b.title || b.name, value: b.name })),
])

const reportRes = createResource({
	url: 'lms.attendance.reports.get_attendance_report',
	makeParams: () => ({
		report_type: reportType.value,
		filters: JSON.stringify(filters),
		page: 1,
		page_length: 100,
	}),
	auto: true,
})

watch([reportType, filters], () => reportRes.reload())

const exportReport = (fileFormat) => {
	const params = new URLSearchParams({
		report_type: reportType.value,
		filters: JSON.stringify(filters),
		file_format: fileFormat,
	})
	window.open(`/api/method/lms.attendance.reports.export_attendance_report?${params.toString()}`, '_blank')
}
</script>
