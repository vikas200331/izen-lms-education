<template>
	<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-5">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Course & Live Class Attendance') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Select a batch and live class session (each recurring occurrence is tracked separately), or sync Zoom/Meet attendance.') }}</p>
			</div>
			<div class="flex items-center gap-2">
				<Button
					v-if="selectedLiveClass"
					size="sm"
					variant="outline"
					:loading="syncRes.loading"
					@click="syncLiveClass"
				>
					{{ __('Sync Provider Attendance') }}
				</Button>
				<Button
					v-if="sheetRes.data?.existing_name && sheetRes.data?.status !== 'Verified'"
					size="sm"
					variant="outline"
					:loading="verifyRes.loading"
					@click="verifyAttendance"
				>
					{{ __('Verify Attendance') }}
				</Button>
			</div>
		</div>

		<div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
			<FormControl v-model="selectedCourse" type="select" :options="courseOptions" :label="__('Course')" />
			<FormControl v-model="selectedBatch" type="select" :options="batchOptions" :label="__('Batch')" />
			<FormControl v-model="selectedLiveClass" type="select" :options="liveClassOptions" :label="__('Live Class Session')" />
		</div>

		<div v-if="sheetRes.data" class="space-y-4">
			<div class="flex items-center justify-between text-xs text-slate-600">
				<span>{{ __('Session Date') }}: <strong>{{ sheetRes.data.session_date }}</strong></span>
				<Badge :theme="sheetRes.data.status === 'Verified' ? 'green' : sheetRes.data.status === 'Pending Review' ? 'amber' : 'blue'">
					{{ sheetRes.data.status }}
				</Badge>
			</div>

			<div class="divide-y divide-slate-100 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
				<div
					v-for="stu in students"
					:key="stu.student"
					class="p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white dark:bg-slate-900"
				>
					<div>
						<div class="text-sm font-medium text-slate-900 dark:text-white">{{ stu.student_name }}</div>
						<div class="text-xs text-slate-500">
							{{ stu.student }}
							<span v-if="stu.total_attended_minutes"> · {{ stu.total_attended_minutes }} min ({{ stu.attendance_percentage }}%)</span>
						</div>
					</div>
					<div class="flex flex-wrap items-center gap-1.5">
						<button
							v-for="st in ['Present', 'Absent', 'Late', 'Excused', 'Partial']"
							:key="st"
							type="button"
							class="px-2.5 py-1 text-xs font-medium rounded-md border transition-colors"
							:class="
								stu.attendance_status === st
									? 'bg-indigo-600 text-white border-indigo-600'
									: 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'
							"
							@click="stu.attendance_status = st"
						>
							{{ __(st) }}
						</button>
					</div>
				</div>
			</div>

			<div class="flex justify-end">
				<Button variant="solid" :loading="saveRes.loading" @click="saveAttendance">{{ __('Save Class Attendance') }}</Button>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Badge, Button, createResource, FormControl, toast } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const selectedCourse = ref('')
const selectedBatch = ref('')
const selectedLiveClass = ref('')
const students = ref([])

const filterOpts = createResource({
	url: 'lms.attendance.api.get_attendance_filter_options',
	auto: true,
	onSuccess(data) {
		if (!selectedBatch.value && data?.batches?.length) {
			selectedBatch.value = data.batches[0].name
		}
	},
})

const courseOptions = computed(() => [
	{ label: __('All Courses'), value: '' },
	...(filterOpts.data?.courses || []).map((c) => ({ label: c.title || c.name, value: c.name })),
])
const batchOptions = computed(() =>
	(filterOpts.data?.batches || []).map((b) => ({ label: b.title || b.name, value: b.name }))
)

const sessionsRes = createResource({
	url: 'lms.attendance.api.get_class_attendance_sessions',
	makeParams: () => ({ batch: selectedBatch.value, course: selectedCourse.value }),
})

const liveClassOptions = computed(() => [
	{ label: __('Manual Session (Today)'), value: '' },
	...(sessionsRes.data?.live_classes || []).map((lc) => ({
		label: `${lc.title} (${lc.date} ${lc.time?.slice(0, 5) || ''})${lc.occurrence_index ? ` #${lc.occurrence_index}` : ''}`,
		value: lc.name,
	})),
])

const sheetRes = createResource({
	url: 'lms.attendance.api.get_class_attendance_sheet',
	makeParams: () => ({
		batch: selectedBatch.value,
		course: selectedCourse.value,
		live_class: selectedLiveClass.value || undefined,
	}),
	onSuccess(data) {
		students.value = (data?.students || []).map((s) => ({ ...s }))
	},
})

watch([selectedBatch, selectedCourse], () => {
	if (selectedBatch.value) {
		sessionsRes.fetch()
		sheetRes.fetch()
	}
})

watch(selectedLiveClass, () => {
	if (selectedBatch.value) {
		sheetRes.fetch()
	}
})

const saveRes = createResource({
	url: 'lms.attendance.api.save_class_attendance',
	onSuccess() {
		toast.success(__('Class attendance saved.'))
		sheetRes.fetch()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const saveAttendance = () => {
	saveRes.submit({
		batch: selectedBatch.value,
		course: selectedCourse.value || undefined,
		live_class_reference: selectedLiveClass.value || undefined,
		class_attendance: sheetRes.data?.existing_name || undefined,
		session_date: sheetRes.data?.session_date || new Date().toISOString().slice(0, 10),
		records: JSON.stringify(students.value),
	})
}

const syncRes = createResource({
	url: 'lms.attendance.live_class_sync.sync_live_class_attendance',
	onSuccess(res) {
		toast.success(__('Synced: {0}', [res.sync_source]))
		sheetRes.fetch()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const syncLiveClass = () => {
	if (!selectedLiveClass.value) return
	syncRes.submit({ live_class_name: selectedLiveClass.value })
}

const verifyRes = createResource({
	url: 'lms.attendance.live_class_sync.verify_class_attendance',
	onSuccess() {
		toast.success(__('Class attendance verified.'))
		sheetRes.fetch()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const verifyAttendance = () => {
	if (!sheetRes.data?.existing_name) return
	verifyRes.submit({ class_attendance_name: sheetRes.data.existing_name })
}
</script>
