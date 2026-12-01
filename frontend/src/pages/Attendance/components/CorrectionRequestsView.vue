<template>
	<div class="space-y-6">
		<!-- Submit Request -->
		<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
			<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Submit Attendance Correction Request') }}</h2>
			<div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
				<FormControl
					v-model="form.attendance_type"
					type="select"
					:options="[
						{ label: 'Daily Attendance', value: 'Daily Attendance' },
						{ label: 'Class Attendance', value: 'Class Attendance' },
					]"
					:label="__('Attendance Type')"
				/>
				<FormControl
					v-model="form.attendance_reference"
					type="text"
					:label="__('Attendance Reference ID')"
					placeholder="DA-2026-12-01-00001"
				/>
				<FormControl
					v-model="form.requested_status"
					type="select"
					:options="[
						{ label: 'Present', value: 'Present' },
						{ label: 'Late', value: 'Late' },
						{ label: 'Excused', value: 'Excused' },
						{ label: 'Absent', value: 'Absent' },
					]"
					:label="__('Requested Status')"
				/>
			</div>
			<FormControl v-model="form.correction_reason" type="textarea" :label="__('Correction Reason')" />
			<div class="flex justify-end">
				<Button variant="solid" :loading="submitRes.loading" @click="submitRequest">{{ __('Submit Request') }}</Button>
			</div>
		</div>

		<!-- Requests List -->
		<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
			<div class="flex items-center justify-between">
				<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Correction Requests') }}</h3>
				<FormControl
					v-model="statusFilter"
					type="select"
					:options="[
						{ label: 'All', value: '' },
						{ label: 'Pending', value: 'Pending' },
						{ label: 'Approved', value: 'Approved' },
						{ label: 'Rejected', value: 'Rejected' },
					]"
				/>
			</div>

			<div v-if="listRes.data?.rows?.length" class="divide-y divide-slate-100 dark:divide-slate-800">
				<div v-for="req in listRes.data.rows" :key="req.name" class="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
					<div class="space-y-1">
						<div class="text-sm font-medium text-slate-900 dark:text-white">
							{{ req.student_name || req.student }} · {{ req.attendance_type }} ({{ req.attendance_reference }})
						</div>
						<div class="text-xs text-slate-500">
							{{ req.original_status }} → <strong>{{ req.requested_status }}</strong> · {{ req.correction_reason }}
						</div>
					</div>
					<div class="flex items-center gap-2 shrink-0">
						<Badge :theme="req.approval_status === 'Approved' ? 'green' : req.approval_status === 'Rejected' ? 'red' : 'amber'">
							{{ req.approval_status }}
						</Badge>
						<template v-if="(context.is_supervisor || context.is_admin) && req.approval_status === 'Pending'">
							<Button size="sm" variant="solid" theme="green" :loading="reviewRes.loading" @click="review(req.name, 'Approved')">
								{{ __('Approve') }}
							</Button>
							<Button size="sm" variant="outline" theme="red" :loading="reviewRes.loading" @click="review(req.name, 'Rejected')">
								{{ __('Reject') }}
							</Button>
						</template>
					</div>
				</div>
			</div>
			<div v-else class="text-xs text-slate-500">{{ __('No correction requests found.') }}</div>
		</div>
	</div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { Badge, Button, createResource, FormControl, toast } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const statusFilter = ref('')
const form = reactive({
	attendance_type: 'Daily Attendance',
	attendance_reference: '',
	requested_status: 'Present',
	correction_reason: '',
})

const listRes = createResource({
	url: 'lms.attendance.api.get_correction_requests',
	makeParams: () => ({ status: statusFilter.value || undefined }),
	auto: true,
})

watch(statusFilter, () => listRes.reload())

const submitRes = createResource({
	url: 'lms.attendance.api.submit_correction_request',
	onSuccess() {
		toast.success(__('Correction request submitted.'))
		form.attendance_reference = ''
		form.correction_reason = ''
		listRes.reload()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const submitRequest = () => {
	submitRes.submit({ ...form })
}

const reviewRes = createResource({
	url: 'lms.attendance.api.review_correction_request',
	onSuccess() {
		toast.success(__('Correction request updated.'))
		listRes.reload()
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const review = (requestName, decision) => {
	reviewRes.submit({ request_name: requestName, decision })
}
</script>
