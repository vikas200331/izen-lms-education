<template>
	<div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
		<!-- Teacher / Admin QR Generator -->
		<div
			v-if="context.is_admin || context.is_teacher"
			class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4"
		>
			<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Generate Session QR Code') }}</h2>
			<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
				<FormControl
					v-model="sessionType"
					type="select"
					:options="[
						{ label: 'Class Attendance', value: 'Class Attendance' },
						{ label: 'Daily Attendance', value: 'Daily Attendance' },
					]"
					:label="__('Session Type')"
				/>
				<FormControl
					v-model="attendanceSession"
					type="select"
					:options="sessionOptions"
					:label="__('Attendance Session')"
				/>
			</div>
			<div v-if="!sessionOptions.length" class="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
				{{ __('No saved sessions found for this type. Please save a Daily or Class Attendance session first.') }}
			</div>
			<div class="flex items-center gap-2">
				<Button variant="solid" :loading="genRes.loading" @click="generateQR">{{ __('Generate QR Code') }}</Button>
				<Button
					v-if="qrData"
					variant="outline"
					theme="red"
					:loading="deactRes.loading"
					@click="deactivateQR"
				>
					{{ __('Deactivate') }}
				</Button>
			</div>

			<div v-if="qrData" class="p-4 rounded-xl border border-slate-200 bg-slate-50 flex flex-col items-center gap-3 text-center">
				<img :src="qrData.qr_svg" alt="Attendance QR Code" class="w-48 h-48 rounded-lg bg-white p-2 border" />
				<div class="text-xs text-slate-600">
					{{ __('Expires at') }}: <strong>{{ qrData.expires_at }}</strong> ({{ qrData.validity_seconds }}s)
				</div>
				<div class="text-[11px] font-mono bg-white px-2.5 py-1 rounded border text-slate-700 break-all">
					{{ qrData.raw_token }}
				</div>
			</div>
		</div>

		<!-- Student QR Check-in -->
		<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
			<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('QR Attendance Check-in') }}</h2>
			<p class="text-xs text-slate-500">
				{{ __('Enter or scan the active session QR token shown by your teacher to record your attendance.') }}
			</p>
			<FormControl v-model="scanToken" type="text" :label="__('QR Token')" :placeholder="__('Paste scanned QR token...')" />
			<Button variant="solid" :loading="scanRes.loading" @click="submitScan">{{ __('Check In Now') }}</Button>

			<div v-if="scanResult" class="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs space-y-1">
				<div class="font-semibold">{{ scanResult.message }}</div>
				<div>{{ __('Session') }}: {{ scanResult.session }} ({{ scanResult.session_type }})</div>
				<div>{{ __('Checked in at') }}: {{ scanResult.checked_in_at }}</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Button, createResource, FormControl, toast } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const sessionType = ref('Class Attendance')
const attendanceSession = ref('')
const qrData = ref(null)
const scanToken = ref('')
const scanResult = ref(null)

const sessionsRes = createResource({
	url: 'lms.attendance.qr.get_qr_eligible_sessions',
	makeParams: () => ({ session_type: sessionType.value }),
	auto: true,
	onSuccess(data) {
		attendanceSession.value = data?.[0]?.value || ''
	},
})

const sessionOptions = computed(() => sessionsRes.data || [])

watch(sessionType, () => {
	attendanceSession.value = ''
	sessionsRes.fetch()
})

const genRes = createResource({
	url: 'lms.attendance.qr.generate_qr_token',
	onSuccess(data) {
		qrData.value = data
		toast.success(__('QR code generated.'))
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const generateQR = () => {
	if (!attendanceSession.value) {
		toast.error(__('Please enter a Session ID.'))
		return
	}
	genRes.submit({
		session_type: sessionType.value,
		attendance_session: attendanceSession.value,
	})
}

const deactRes = createResource({
	url: 'lms.attendance.qr.deactivate_qr_token',
	onSuccess() {
		qrData.value = null
		toast.success(__('QR token deactivated.'))
	},
})

const deactivateQR = () => {
	if (!qrData.value?.token_name) return
	deactRes.submit({ token_name: qrData.value.token_name })
}

const scanRes = createResource({
	url: 'lms.attendance.qr.scan_qr_attendance',
	onSuccess(data) {
		scanResult.value = data
		scanToken.value = ''
		toast.success(data.message || __('Checked in!'))
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const submitScan = () => {
	if (!scanToken.value) {
		toast.error(__('Please enter a QR token.'))
		return
	}
	scanResult.value = null
	scanRes.submit({ token: scanToken.value })
}
</script>
