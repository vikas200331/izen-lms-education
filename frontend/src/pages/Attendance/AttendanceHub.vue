<template>
	<PageHeader :breadcrumbs="breadcrumbs" />

	<div class="min-h-full bg-slate-50/80 dark:bg-slate-950">
		<div class="p-4 md:p-6 space-y-5 max-w-7xl mx-auto w-full">
			<!-- Header Banner -->
			<div class="rounded-2xl bg-gradient-to-r from-slate-900 via-slate-800 to-indigo-950 border border-slate-800 p-5 sm:p-6 shadow-md text-white flex flex-col sm:flex-row sm:items-center justify-between gap-4">
				<div class="flex items-start sm:items-center gap-4">
					<div class="w-11 h-11 rounded-xl bg-white/10 border border-white/15 flex items-center justify-center shrink-0 text-indigo-300">
						<span class="lucide-clipboard-check size-6" />
					</div>
					<div>
						<h1 class="text-xl sm:text-2xl font-bold tracking-tight">
							{{ __('Attendance Management') }}
						</h1>
						<p class="text-xs sm:text-sm text-slate-300 mt-0.5">
							{{ __('Daily attendance, course & live-class tracking, QR check-ins, correction approvals, and analytics.') }}
						</p>
					</div>
				</div>
				<div v-if="ctx.data" class="flex items-center gap-2 text-xs">
					<span class="px-2.5 py-1 rounded-full bg-white/10 border border-white/15 font-medium">
						{{ roleLabel }}
					</span>
				</div>
			</div>

			<!-- Navigation Tabs -->
			<div class="flex items-center gap-1.5 border-b border-slate-200 dark:border-slate-800 overflow-x-auto pb-px">
				<button
					v-for="tab in visibleTabs"
					:key="tab.id"
					type="button"
					class="inline-flex items-center gap-2 px-3.5 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap transition-colors"
					:class="
						activeTab === tab.id
							? 'border-indigo-600 text-indigo-700 bg-indigo-50/60 rounded-t-lg dark:text-indigo-300 dark:bg-indigo-950/40'
							: 'border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400'
					"
					@click="activeTab = tab.id"
				>
					<span :class="tab.icon" class="size-4" />
					<span>{{ __(tab.label) }}</span>
				</button>
			</div>

			<div v-if="ctx.loading && !ctx.data" class="flex items-center justify-center py-16 text-slate-500">
				<LoadingIndicator class="size-6" />
				<span class="ml-2 text-sm">{{ __('Loading attendance workspace...') }}</span>
			</div>

			<template v-else-if="ctx.data">
				<AttendanceOverview
					v-if="activeTab === 'overview'"
					:context="ctx.data"
					@navigate="(tab) => (activeTab = tab)"
				/>
				<DailyAttendanceView
					v-else-if="activeTab === 'daily'"
					:context="ctx.data"
				/>
				<ClassAttendanceView
					v-else-if="activeTab === 'course'"
					:context="ctx.data"
					mode="course"
				/>
				<ClassAttendanceView
					v-else-if="activeTab === 'class'"
					:context="ctx.data"
					mode="batch"
				/>
				<QRAttendanceView
					v-else-if="activeTab === 'qr'"
					:context="ctx.data"
				/>
				<CorrectionRequestsView
					v-else-if="activeTab === 'corrections'"
					:context="ctx.data"
				/>
				<AttendanceReportsView
					v-else-if="activeTab === 'reports'"
					:context="ctx.data"
				/>
				<AttendanceSettingsView
					v-else-if="activeTab === 'settings'"
					:context="ctx.data"
					@updated="ctx.reload()"
				/>
			</template>
		</div>
	</div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { createResource, LoadingIndicator } from 'frappe-ui'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import AttendanceOverview from './components/AttendanceOverview.vue'
import DailyAttendanceView from './components/DailyAttendanceView.vue'
import ClassAttendanceView from './components/ClassAttendanceView.vue'
import QRAttendanceView from './components/QRAttendanceView.vue'
import CorrectionRequestsView from './components/CorrectionRequestsView.vue'
import AttendanceReportsView from './components/AttendanceReportsView.vue'
import AttendanceSettingsView from './components/AttendanceSettingsView.vue'

const route = useRoute()
const activeTab = ref(route.query?.qr_token ? 'qr' : 'overview')

const breadcrumbs = computed(() => [
	{
		label: __('Attendance'),
		route: { name: 'Attendance' },
	},
])

const ctx = createResource({
	url: 'lms.attendance.api.get_attendance_context',
	auto: true,
})

const isStaff = computed(() =>
	Boolean(ctx.data?.is_admin || ctx.data?.is_teacher)
)

const roleLabel = computed(() => {
	if (ctx.data?.is_admin) return __('Administrator')
	if (ctx.data?.is_supervisor) return __('Supervisor')
	if (ctx.data?.is_teacher) return __('Teacher')
	return __('Student')
})

const visibleTabs = computed(() => {
	const tabs = [
		{ id: 'overview', label: 'Attendance Overview', icon: 'lucide-layout-dashboard' },
	]
	if (isStaff.value) {
		tabs.push(
			{ id: 'daily', label: 'Batch Attendance', icon: 'lucide-calendar-check' },
			{ id: 'course', label: 'Course Attendance', icon: 'lucide-book-open' },
			{ id: 'class', label: 'Live Class Attendance', icon: 'lucide-video' }
		)
	}
	tabs.push(
		{ id: 'qr', label: 'QR Attendance', icon: 'lucide-qr-code' },
		{ id: 'corrections', label: 'Correction Requests', icon: 'lucide-file-edit' },
		{ id: 'reports', label: 'Attendance Reports', icon: 'lucide-bar-chart-3' }
	)
	if (ctx.data?.is_admin) {
		tabs.push({ id: 'settings', label: 'Attendance Settings', icon: 'lucide-settings' })
	}
	return tabs
})
</script>
