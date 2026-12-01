<template>
	<div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
		<!-- Teacher / Admin QR Studio -->
		<div
			v-if="context.is_admin || context.is_teacher"
			class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 sm:p-6 shadow-2xs space-y-5"
		>
			<div class="flex items-start justify-between gap-3">
				<div class="flex items-center gap-3">
					<div class="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200/80 dark:border-indigo-800 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
						<span class="lucide-qr-code size-5" />
					</div>
					<div>
						<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('QR Attendance Studio') }}</h2>
						<p class="text-xs text-slate-500">{{ __('Generate a time-limited cryptographic QR code for a saved session.') }}</p>
					</div>
				</div>
				<Badge v-if="qrData" :theme="remainingSeconds > 0 ? 'green' : 'red'" size="sm">
					{{ remainingSeconds > 0 ? __('Active') : __('Expired') }}
				</Badge>
			</div>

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

			<div v-if="!sessionOptions.length" class="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl px-3.5 py-2.5 flex items-center gap-2">
				<span class="lucide-alert-circle size-4 shrink-0" />
				<span>{{ __('No saved sessions found for this type. Please save a Batch or Course Attendance session first.') }}</span>
			</div>

			<div class="flex flex-wrap items-center gap-2">
				<Button variant="solid" :loading="genRes.loading" :disabled="!attendanceSession" @click="generateQR">
					<template #prefix><span class="lucide-sparkles size-4" /></template>
					{{ qrData ? __('Regenerate QR Code') : __('Generate QR Code') }}
				</Button>
				<Button
					v-if="qrData && remainingSeconds > 0"
					variant="outline"
					@click="showProjector = true"
				>
					<template #prefix><span class="lucide-maximize-2 size-4" /></template>
					{{ __('Projector View') }}
				</Button>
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

			<!-- Generated QR Display -->
			<div v-if="qrData" class="rounded-2xl border border-slate-200 dark:border-slate-700 bg-gradient-to-b from-slate-50 to-white dark:from-slate-800/60 dark:to-slate-900 p-5 space-y-4">
				<div class="flex flex-col sm:flex-row items-center gap-5">
					<div class="p-3 bg-white rounded-2xl border border-slate-200 shadow-sm shrink-0">
						<img :src="qrData.qr_svg" alt="Attendance QR Code" class="w-44 h-44" />
					</div>
					<div class="flex-1 w-full space-y-3">
						<div class="grid grid-cols-2 gap-2.5">
							<div class="rounded-xl bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 p-3">
								<div class="text-[11px] text-slate-500">{{ __('Time Remaining') }}</div>
								<div
									class="text-xl font-bold font-mono mt-0.5"
									:class="remainingSeconds <= 0 ? 'text-rose-600' : remainingSeconds <= 30 ? 'text-amber-600' : 'text-emerald-600'"
								>
									{{ formattedCountdown }}
								</div>
							</div>
							<div class="rounded-xl bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 p-3">
								<div class="text-[11px] text-slate-500">{{ __('Check-ins') }}</div>
								<div class="text-xl font-bold text-indigo-600 mt-0.5">
									{{ liveStatus?.scan_count ?? 0 }}
								</div>
							</div>
						</div>

						<!-- Progress bar -->
						<div class="w-full h-1.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
							<div
								class="h-full transition-all duration-1000"
								:class="remainingSeconds <= 30 ? 'bg-amber-500' : 'bg-emerald-500'"
								:style="{ width: `${countdownPercent}%` }"
							/>
						</div>

						<!-- Copyable Token -->
						<div class="space-y-1">
							<div class="text-[11px] font-medium text-slate-500">{{ __('Session Token (for manual check-in)') }}</div>
							<div class="flex items-center gap-1.5">
								<code class="flex-1 text-[11px] font-mono bg-white dark:bg-slate-800 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 truncate">
									{{ qrData.raw_token }}
								</code>
								<Button size="sm" variant="outline" @click="copyToken">
									{{ copied ? __('Copied!') : __('Copy') }}
								</Button>
							</div>
						</div>
					</div>
				</div>

				<!-- Recent Check-ins -->
				<div v-if="liveStatus?.recent_checkins?.length" class="pt-3 border-t border-slate-200 dark:border-slate-700 space-y-1.5">
					<div class="text-xs font-semibold text-slate-700 dark:text-slate-300">{{ __('Recent Check-ins') }}</div>
					<div class="max-h-28 overflow-y-auto space-y-1 text-xs">
						<div v-for="(c, i) in liveStatus.recent_checkins" :key="i" class="flex items-center justify-between text-slate-600 dark:text-slate-400">
							<span>{{ c.student }}</span>
							<span class="font-mono text-[11px]">{{ c.change_timestamp }}</span>
						</div>
					</div>
				</div>
			</div>
		</div>

		<!-- Student QR Check-in -->
		<div class="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-5 sm:p-6 shadow-2xs space-y-5">
			<div class="flex items-center gap-3">
				<div class="w-10 h-10 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200/80 dark:border-emerald-800 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
					<span class="lucide-scan-line size-5" />
				</div>
				<div>
					<h2 class="text-base font-semibold text-slate-900 dark:text-white">{{ __('Student QR Check-in') }}</h2>
					<p class="text-xs text-slate-500">{{ __('Scan the classroom QR code with your camera or enter the active session token.') }}</p>
				</div>
			</div>

			<!-- Camera Scanner -->
			<div class="space-y-3">
				<div class="flex items-center gap-2">
					<Button v-if="!cameraActive" size="sm" variant="outline" @click="startCamera">
						<template #prefix><span class="lucide-camera size-4" /></template>
						{{ __('Scan with Camera') }}
					</Button>
					<Button v-else size="sm" variant="outline" theme="red" @click="stopCamera">
						{{ __('Stop Camera') }}
					</Button>
				</div>
				<div v-if="cameraError" class="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
					{{ cameraError }}
				</div>
				<div v-if="cameraActive" class="relative rounded-xl overflow-hidden border border-slate-300 bg-black aspect-video max-h-64">
					<video ref="videoEl" autoplay playsinline muted class="w-full h-full object-cover" />
					<div class="absolute inset-0 border-2 border-emerald-400/60 m-8 rounded-xl pointer-events-none" />
				</div>
			</div>

			<div class="space-y-3 pt-2 border-t border-slate-100 dark:border-slate-800">
				<FormControl v-model="scanToken" type="text" :label="__('QR Token')" :placeholder="__('Paste or type active QR token...')" />
				<Button variant="solid" class="w-full sm:w-auto" :loading="scanRes.loading" @click="submitScan">
					<template #prefix><span class="lucide-check-circle-2 size-4" /></template>
					{{ __('Check In Now') }}
				</Button>
			</div>

			<div v-if="scanError" class="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
				<span class="lucide-x-circle size-4 shrink-0 mt-0.5" />
				<span>{{ scanError }}</span>
			</div>

			<div v-if="scanResult" class="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs space-y-1.5">
				<div class="font-semibold text-sm flex items-center gap-1.5">
					<span class="lucide-check-circle-2 size-4 text-emerald-600" />
					{{ scanResult.message }}
				</div>
				<div>{{ __('Session') }}: <strong>{{ scanResult.session }}</strong> ({{ scanResult.session_type }})</div>
				<div>{{ __('Batch') }}: <strong>{{ scanResult.batch }}</strong></div>
				<div>{{ __('Checked in at') }}: <span class="font-mono">{{ scanResult.checked_in_at }}</span></div>
			</div>
		</div>
	</div>

	<!-- Fullscreen Projector Modal -->
	<Dialog v-model="showProjector" :options="{ title: __('Classroom QR Projector'), size: 'xl' }">
		<template #body-content>
			<div v-if="qrData" class="flex flex-col items-center justify-center py-6 space-y-4 text-center">
				<div class="text-sm font-medium text-slate-600">
					{{ qrData.session_type }} · <strong>{{ qrData.attendance_session }}</strong>
				</div>
				<div class="p-4 bg-white rounded-2xl border-2 border-slate-200 shadow-md">
					<img :src="qrData.qr_svg" alt="Projector QR Code" class="w-72 h-72" />
				</div>
				<div class="flex items-center gap-6 text-sm">
					<span>{{ __('Expires in') }}: <strong class="font-mono text-indigo-600">{{ formattedCountdown }}</strong></span>
					<span>{{ __('Check-ins') }}: <strong class="text-emerald-600">{{ liveStatus?.scan_count ?? 0 }}</strong></span>
				</div>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Badge, Button, createResource, Dialog, FormControl, toast } from 'frappe-ui'

defineProps({ context: { type: Object, required: true } })

const route = useRoute()
const router = useRouter()

const sessionType = ref('Class Attendance')
const attendanceSession = ref('')
const qrData = ref(null)
const liveStatus = ref(null)
const remainingSeconds = ref(0)
const copied = ref(false)
const showProjector = ref(false)

const scanToken = ref('')
const scanResult = ref(null)
const scanError = ref('')

const cameraActive = ref(false)
const cameraError = ref('')
const videoEl = ref(null)
let mediaStream = null
let scanLoopId = null
let countdownTimer = null
let pollTimer = null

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

const statusRes = createResource({
	url: 'lms.attendance.qr.get_qr_session_status',
	onSuccess(data) {
		liveStatus.value = data
	},
})

const clearTimers = () => {
	if (countdownTimer) clearInterval(countdownTimer)
	if (pollTimer) clearInterval(pollTimer)
	countdownTimer = null
	pollTimer = null
}

const startTimers = (validitySeconds, tokenName) => {
	clearTimers()
	remainingSeconds.value = validitySeconds
	countdownTimer = setInterval(() => {
		if (remainingSeconds.value > 0) {
			remainingSeconds.value -= 1
		} else {
			clearTimers()
		}
	}, 1000)
	pollTimer = setInterval(() => {
		if (remainingSeconds.value > 0 && tokenName) {
			statusRes.fetch({ token_name: tokenName })
		}
	}, 5000)
}

const formattedCountdown = computed(() => {
	const s = Math.max(remainingSeconds.value, 0)
	const mins = String(Math.floor(s / 60)).padStart(2, '0')
	const secs = String(s % 60).padStart(2, '0')
	return `${mins}:${secs}`
})

const countdownPercent = computed(() => {
	const total = qrData.value?.validity_seconds || 120
	return Math.max(0, Math.min(100, Math.round((remainingSeconds.value / total) * 100)))
})

const genRes = createResource({
	url: 'lms.attendance.qr.generate_qr_token',
	onSuccess(data) {
		qrData.value = data
		liveStatus.value = { scan_count: 0, recent_checkins: [] }
		startTimers(data.validity_seconds || 120, data.token_name)
		toast.success(__('QR code generated.'))
	},
	onError(err) {
		toast.error(err.messages?.[0] || err)
	},
})

const generateQR = () => {
	if (!attendanceSession.value) {
		toast.error(__('Please select an Attendance Session.'))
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
		clearTimers()
		qrData.value = null
		liveStatus.value = null
		showProjector.value = false
		toast.success(__('QR token deactivated.'))
	},
})

const deactivateQR = () => {
	if (!qrData.value?.token_name) return
	deactRes.submit({ token_name: qrData.value.token_name })
}

const copyToken = async () => {
	if (!qrData.value?.raw_token) return
	try {
		await navigator.clipboard.writeText(qrData.value.raw_token)
		copied.value = true
		setTimeout(() => (copied.value = false), 2000)
	} catch {
		toast.error(__('Could not copy token to clipboard.'))
	}
}

const scanRes = createResource({
	url: 'lms.attendance.qr.scan_qr_attendance',
	onSuccess(data) {
		scanError.value = ''
		scanResult.value = data
		scanToken.value = ''
		stopCamera()
		toast.success(data.message || __('Checked in!'))
	},
	onError(err) {
		scanError.value = err.messages?.[0] || String(err)
		toast.error(scanError.value)
	},
})

const extractToken = (value) => {
	const raw = (value || '').trim()
	if (!raw) return ''
	if (raw.includes('qr_token=')) {
		try {
			const url = new URL(raw, window.location.origin)
			return (url.searchParams.get('qr_token') || raw).trim()
		} catch {
			return raw
		}
	}
	return raw
}

const submitScan = () => {
	const clean = extractToken(scanToken.value)
	if (!clean) {
		toast.error(__('Please enter a QR token.'))
		return
	}
	scanToken.value = clean
	scanResult.value = null
	scanError.value = ''
	scanRes.submit({ token: clean })
}

onMounted(() => {
	const urlToken = route.query?.qr_token
	if (typeof urlToken === 'string' && urlToken.trim()) {
		scanToken.value = urlToken.trim()
		submitScan()
		const nextQuery = { ...route.query }
		delete nextQuery.qr_token
		router.replace({ query: nextQuery })
	}
})

const stopCamera = () => {
	if (scanLoopId) cancelAnimationFrame(scanLoopId)
	scanLoopId = null
	if (mediaStream) {
		mediaStream.getTracks().forEach((t) => t.stop())
		mediaStream = null
	}
	cameraActive.value = false
}

const startCamera = async () => {
	cameraError.value = ''
	if (!navigator.mediaDevices?.getUserMedia) {
		cameraError.value = __('Camera access is not supported in this browser. Please paste the QR token below.')
		return
	}
	try {
		mediaStream = await navigator.mediaDevices.getUserMedia({
			video: { facingMode: 'environment' },
		})
		cameraActive.value = true
		if ('BarcodeDetector' in window) {
			const detector = new window.BarcodeDetector({ formats: ['qr_code'] })
			const detectFrame = async () => {
				if (!cameraActive.value || !videoEl.value) return
				try {
					const codes = await detector.detect(videoEl.value)
					if (codes.length && codes[0].rawValue) {
						scanToken.value = extractToken(codes[0].rawValue)
						submitScan()
						return
					}
				} catch {
					// ignore transient frame read errors
				}
				scanLoopId = requestAnimationFrame(detectFrame)
			}
			setTimeout(() => {
				if (videoEl.value) {
					videoEl.value.srcObject = mediaStream
					scanLoopId = requestAnimationFrame(detectFrame)
				}
			}, 100)
		} else {
			setTimeout(() => {
				if (videoEl.value) videoEl.value.srcObject = mediaStream
			}, 100)
			cameraError.value = __('Auto-QR detection is not supported in this browser; please paste the token below.')
		}
	} catch {
		cameraError.value = __('Camera permission denied or unavailable. Please paste the QR token below.')
	}
}

onBeforeUnmount(() => {
	clearTimers()
	stopCamera()
})
</script>
