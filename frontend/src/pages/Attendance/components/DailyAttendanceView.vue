<template>
	<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-5">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Daily Student Attendance') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Select Academic Year, Batch, and Date to mark or update daily attendance.') }}</p>
			</div>
			<Badge v-if="sheetRes.data" :theme="sheetRes.data.existing_name ? 'green' : 'amber'">
				{{ sheetRes.data.existing_name ? __('Saved') + ` (${sheetRes.data.existing_name})` : __('Not Marked Yet') }}
			</Badge>
		</div>

		<div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
			<FormControl v-model="academicYear" type="text" :label="__('Academic Year')" placeholder="2026-27" />
			<FormControl v-model="selectedBatch" type="select" :options="batchOptions" :label="__('Batch')" />
			<FormControl v-model="attendanceDate" type="date" :label="__('Attendance Date')" />
		</div>

		<div v-if="sheetRes.data" class="space-y-4">
			<div class="flex flex-wrap items-center justify-between gap-3 bg-slate-50 dark:bg-slate-800/60 p-3 rounded-lg border border-slate-200 dark:border-slate-700">
				<div class="flex flex-wrap items-center gap-2">
					<Button size="sm" variant="outline" @click="markAll('Present')">{{ __('Mark All Present') }}</Button>
					<Button size="sm" variant="outline" @click="markAll('Absent')">{{ __('Mark All Absent') }}</Button>
				</div>
				<div class="w-full sm:w-64">
					<FormControl v-model="searchQuery" type="text" :placeholder="__('Search student...')" />
				</div>
			</div>

			<div class="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
				<div class="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800 text-center">
					<div class="text-slate-500">{{ __('Total') }}</div>
					<div class="font-bold text-base">{{ students.length }}</div>
				</div>
				<div class="p-2.5 rounded-lg bg-emerald-50 text-center text-emerald-700">
					<div>{{ __('Present') }}</div>
					<div class="font-bold text-base">{{ counts.Present }}</div>
				</div>
				<div class="p-2.5 rounded-lg bg-rose-50 text-center text-rose-700">
					<div>{{ __('Absent') }}</div>
					<div class="font-bold text-base">{{ counts.Absent }}</div>
				</div>
				<div class="p-2.5 rounded-lg bg-amber-50 text-center text-amber-700">
					<div>{{ __('Late') }}</div>
					<div class="font-bold text-base">{{ counts.Late }}</div>
				</div>
				<div class="p-2.5 rounded-lg bg-sky-50 text-center text-sky-700">
					<div>{{ __('Excused') }}</div>
					<div class="font-bold text-base">{{ counts.Excused }}</div>
				</div>
			</div>

			<div class="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
				<div
					v-for="stu in filteredStudents"
					:key="stu.student"
					class="p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white dark:bg-slate-900"
				>
					<div>
						<div class="text-sm font-medium text-slate-900 dark:text-white">{{ stu.student_name }}</div>
						<div class="text-xs text-slate-500">{{ stu.student }}</div>
					</div>
					<div class="flex flex-wrap items-center gap-1.5">
						<button
							v-for="st in ['Present', 'Absent', 'Late', 'Excused']"
							:key="st"
							type="button"
							class="px-2.5 py-1 text-xs font-medium rounded-md border transition-colors"
							:class="
								stu.status === st
									? statusActiveClass(st)
									: 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'
							"
							@click="stu.status = st"
						>
							{{ __(st) }}
						</button>
					</div>
				</div>
			</div>

			<div class="flex justify-end gap-2">
				<Button variant="outline" @click="showPreview = true">{{ __('Preview') }}</Button>
				<Button variant="solid" :loading="saveRes.loading" @click="saveAttendance">{{ __('Save Attendance') }}</Button>
			</div>
		</div>

		<Dialog v-model="showPreview" :options="{ title: __('Attendance Preview') }">
			<template #body-content>
				<div class="text-sm space-y-2">
					<p><strong>{{ __('Batch') }}:</strong> {{ selectedBatch }}</p>
					<p><strong>{{ __('Date') }}:</strong> {{ attendanceDate }}</p>
					<p>
						{{ __('Present') }}: {{ counts.Present }}, {{ __('Absent') }}: {{ counts.Absent }},
						{{ __('Late') }}: {{ counts.Late }}, {{ __('Excused') }}: {{ counts.Excused }}
					</p>
				</div>
			</template>
			<template #actions>
				<div class="flex justify-end gap-2">
					<Button variant="ghost" @click="showPreview = false">{{ __('Close') }}</Button>
					<Button variant="solid" :loading="saveRes.loading" @click="saveAttendance">{{ __('Confirm & Save') }}</Button>
				</div>
			</template>
		</Dialog>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Badge, Button, createResource, Dialog, FormControl, toast } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const academicYear = ref('2026-27')
const selectedBatch = ref('')
const attendanceDate = ref(new Date().toISOString().slice(0, 10))
const searchQuery = ref('')
const students = ref([])
const showPreview = ref(false)

const filterOpts = createResource({
	url: 'lms.attendance.api.get_attendance_filter_options',
	auto: true,
	onSuccess(data) {
		if (!selectedBatch.value && data?.batches?.length) {
			selectedBatch.value = data.batches[0].name
		}
	},
})

const batchOptions = computed(() =>
	(filterOpts.data?.batches || []).map((b) => ({ label: b.title || b.name, value: b.name }))
)

const sheetRes = createResource({
	url: 'lms.attendance.api.get_daily_attendance_sheet',
	makeParams: () => ({
		batch: selectedBatch.value,
		attendance_date: attendanceDate.value,
		academic_year: academicYear.value,
	}),
	onSuccess(data) {
		students.value = (data?.students || []).map((s) => ({ ...s }))
		if (data?.academic_year) academicYear.value = data.academic_year
	},
})

watch([selectedBatch, attendanceDate], () => {
	if (selectedBatch.value && attendanceDate.value) {
		sheetRes.fetch()
	}
})

const filteredStudents = computed(() => {
	const q = searchQuery.value.trim().toLowerCase()
	if (!q) return students.value
	return students.value.filter(
		(s) =>
			(s.student_name && s.student_name.toLowerCase().includes(q)) ||
			s.student.toLowerCase().includes(q)
	)
})

const counts = computed(() => {
	const c = { Present: 0, Absent: 0, Late: 0, Excused: 0 }
	for (const s of students.value) {
		if (c[s.status] !== undefined) c[s.status]++
	}
	return c
})

const markAll = (status) => {
	students.value.forEach((s) => {
		s.status = status
	})
}

const statusActiveClass = (st) => {
	if (st === 'Present') return 'bg-emerald-600 text-white border-emerald-600'
	if (st === 'Absent') return 'bg-rose-600 text-white border-rose-600'
	if (st === 'Late') return 'bg-amber-600 text-white border-amber-600'
	return 'bg-sky-600 text-white border-sky-600'
}

const saveRes = createResource({
	url: 'lms.attendance.api.save_daily_attendance',
	onSuccess() {
		toast.success(__('Daily attendance saved.'))
		showPreview.value = false
		sheetRes.fetch()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const saveAttendance = () => {
	saveRes.submit({
		batch: selectedBatch.value,
		attendance_date: attendanceDate.value,
		academic_year: academicYear.value,
		records: JSON.stringify(students.value),
	})
}
</script>
