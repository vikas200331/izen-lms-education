<template>
	<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-5">
		<div class="flex items-center justify-between">
			<div>
				<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Attendance Settings') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Configure thresholds, QR token validity, correction policies, and notifications.') }}</p>
			</div>
			<Button variant="solid" :loading="saveRes.loading" @click="saveSettings">{{ __('Save Settings') }}</Button>
		</div>

		<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
			<FormControl v-model="form.minimum_attendance_percentage" type="number" :label="__('Minimum Attendance Percentage (%)')" />
			<FormControl v-model="form.minimum_live_class_attendance_percentage" type="number" :label="__('Minimum Live Class Attendance (%)')" />
			<FormControl v-model="form.qr_token_validity" type="number" :label="__('QR Token Validity (seconds)')" />
			<FormControl v-model="form.qr_attendance_window" type="number" :label="__('QR Attendance Window (minutes)')" />
			<FormControl v-model="form.late_weight_percentage" type="number" :label="__('Late Weight Percentage (%)')" />
			<FormControl v-model="form.time_zone" type="text" :label="__('Time Zone')" />
		</div>

		<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-sm pt-2 border-t border-slate-100 dark:border-slate-800">
			<label v-for="toggle in toggles" :key="toggle.key" class="flex items-center gap-2 cursor-pointer">
				<input v-model="form[toggle.key]" type="checkbox" :true-value="1" :false-value="0" class="rounded border-slate-300" />
				<span>{{ __(toggle.label) }}</span>
			</label>
		</div>
	</div>
</template>

<script setup>
import { reactive } from 'vue'
import { Button, createResource, FormControl, toast } from 'frappe-ui'

const props = defineProps({ context: { type: Object, required: true } })
const emit = defineEmits(['updated'])

const form = reactive({ ...(props.context.settings || {}) })

const toggles = [
	{ key: 'enable_daily_attendance', label: 'Enable Daily Attendance' },
	{ key: 'enable_course_attendance', label: 'Enable Course Attendance' },
	{ key: 'enable_qr_attendance', label: 'Enable QR Attendance' },
	{ key: 'enable_live_class_attendance', label: 'Enable Live Class Attendance' },
	{ key: 'allow_teacher_corrections', label: 'Allow Teacher Corrections' },
	{ key: 'require_supervisor_approval', label: 'Require Supervisor Approval' },
	{ key: 'allow_student_correction_requests', label: 'Allow Student Correction Requests' },
	{ key: 'count_late_as_present', label: 'Count Late as Present' },
	{ key: 'count_excused_as_present', label: 'Count Excused as Present' },
	{ key: 'count_partial_as_present', label: 'Count Partial as Present' },
	{ key: 'exclude_cancelled_classes', label: 'Exclude Cancelled Classes' },
	{ key: 'send_email_notifications', label: 'Send Email Notifications' },
	{ key: 'send_in_app_notifications', label: 'Send In-App Notifications' },
]

const saveRes = createResource({
	url: 'lms.attendance.api.save_attendance_settings',
	onSuccess() {
		toast.success(__('Attendance settings saved.'))
		emit('updated')
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const saveSettings = () => {
	saveRes.submit({ settings: JSON.stringify(form) })
}
</script>
