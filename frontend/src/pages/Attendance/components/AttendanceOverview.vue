<template>
	<div class="space-y-6">
		<!-- Supervisor / Admin Dashboard -->
		<template v-if="context.is_supervisor || context.is_admin">
			<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-4">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<h2 class="text-base font-semibold text-slate-900 dark:text-white">
						{{ __('Supervisor Attendance Overview') }}
					</h2>
					<Button size="sm" variant="outline" @click="supervisorRes.reload()">
						{{ __('Refresh') }}
					</Button>
				</div>
				<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
					<FormControl v-model="supFilters.academic_year" type="text" :label="__('Academic Year')" placeholder="2026-27" />
					<FormControl v-model="supFilters.batch" type="select" :options="batchOptions" :label="__('Batch')" />
					<FormControl v-model="supFilters.course" type="select" :options="courseOptions" :label="__('Course')" />
					<FormControl v-model="supFilters.teacher" type="select" :options="teacherOptions" :label="__('Teacher')" />
					<FormControl v-model="supFilters.from_date" type="date" :label="__('From Date')" />
					<FormControl v-model="supFilters.to_date" type="date" :label="__('To Date')" />
				</div>
			</div>

			<div v-if="supervisorRes.data" class="space-y-5">
				<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Total Enrolled') }}</div>
						<div class="text-2xl font-bold text-slate-900 dark:text-white mt-1">{{ supervisorRes.data.total_enrolled_students }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Present Today') }}</div>
						<div class="text-2xl font-bold text-emerald-600 mt-1">{{ supervisorRes.data.present_today }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Absent Today') }}</div>
						<div class="text-2xl font-bold text-rose-600 mt-1">{{ supervisorRes.data.absent_today }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Late Today') }}</div>
						<div class="text-2xl font-bold text-amber-600 mt-1">{{ supervisorRes.data.late_today }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Excused Today') }}</div>
						<div class="text-2xl font-bold text-sky-600 mt-1">{{ supervisorRes.data.excused_today }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Daily Rate') }}</div>
						<div class="text-2xl font-bold text-indigo-600 mt-1">{{ supervisorRes.data.daily_attendance_percentage }}%</div>
					</div>
				</div>

				<div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
						<h3 class="text-sm font-semibold text-slate-900 dark:text-white mb-3">{{ __('Batch-wise Attendance') }}</h3>
						<div v-if="supervisorRes.data.batch_wise?.length" class="space-y-2 text-xs">
							<div v-for="b in supervisorRes.data.batch_wise" :key="b.batch" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<span class="font-medium text-slate-800 dark:text-slate-200">{{ b.batch }}</span>
								<span class="font-semibold text-indigo-600">{{ b.percentage }}% ({{ b.present }}/{{ b.eligible_sessions }})</span>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('No batch attendance data yet.') }}</div>
					</div>

					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4">
						<div class="flex items-center justify-between mb-3">
							<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Low Attendance Students') }}</h3>
							<Badge theme="amber" size="sm">{{ supervisorRes.data.pending_correction_requests }} {{ __('Pending Requests') }}</Badge>
						</div>
						<div v-if="supervisorRes.data.low_attendance_students?.length" class="space-y-2 text-xs">
							<div v-for="s in supervisorRes.data.low_attendance_students" :key="s.student" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<span>{{ s.student_name }}</span>
								<span class="text-rose-600 font-semibold">
									{{ __('Daily') }}: {{ s.daily_percentage ?? '-' }}% | {{ __('Class') }}: {{ s.class_percentage ?? '-' }}%
								</span>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('No students below threshold.') }}</div>
					</div>
				</div>
			</div>
		</template>

		<!-- Teacher Dashboard -->
		<template v-else-if="context.is_teacher">
			<div v-if="teacherRes.data" class="space-y-5">
				<div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Assigned Batches') }}</div>
						<div class="text-2xl font-bold text-slate-900 dark:text-white mt-1">{{ teacherRes.data.assigned_batches?.length || 0 }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Pending Sessions') }}</div>
						<div class="text-2xl font-bold text-amber-600 mt-1">{{ teacherRes.data.pending_sessions?.length || 0 }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Active QR Sessions') }}</div>
						<div class="text-2xl font-bold text-indigo-600 mt-1">{{ teacherRes.data.qr_sessions?.length || 0 }}</div>
					</div>
				</div>

				<div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
						<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Pending Attendance Sessions') }}</h3>
						<div v-if="teacherRes.data.pending_sessions?.length" class="space-y-2 text-xs">
							<div v-for="s in teacherRes.data.pending_sessions" :key="s.name" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<div>
									<div class="font-medium">{{ s.title }}</div>
									<div class="text-slate-500">{{ s.batch_name }} · {{ s.date }}</div>
								</div>
								<Button size="sm" variant="outline" @click="emit('navigate', 'class')">{{ __('Mark') }}</Button>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('All sessions marked.') }}</div>
					</div>

					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
						<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Low Attendance Students') }}</h3>
						<div v-if="teacherRes.data.low_attendance_students?.length" class="space-y-2 text-xs">
							<div v-for="s in teacherRes.data.low_attendance_students" :key="s.student" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<span>{{ s.student_name }}</span>
								<span class="text-rose-600 font-semibold">{{ s.daily_percentage ?? s.class_percentage }}%</span>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('No low-attendance alerts.') }}</div>
					</div>
				</div>
			</div>
		</template>

		<!-- Student Dashboard -->
		<template v-else>
			<div v-if="studentRes.data" class="space-y-5">
				<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Daily Attendance %') }}</div>
						<div class="text-2xl font-bold text-indigo-600 mt-1">{{ studentRes.data.daily_summary.percentage }}%</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Course Attendance %') }}</div>
						<div class="text-2xl font-bold text-emerald-600 mt-1">{{ studentRes.data.course_summary.percentage }}%</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Present') }}</div>
						<div class="text-2xl font-bold text-slate-900 dark:text-white mt-1">{{ studentRes.data.daily_summary.present + studentRes.data.course_summary.present }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Absent') }}</div>
						<div class="text-2xl font-bold text-rose-600 mt-1">{{ studentRes.data.daily_summary.absent + studentRes.data.course_summary.absent }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Late') }}</div>
						<div class="text-2xl font-bold text-amber-600 mt-1">{{ studentRes.data.daily_summary.late + studentRes.data.course_summary.late }}</div>
					</div>
					<div class="bg-white dark:bg-slate-900 p-4 rounded-xl border border-slate-200 dark:border-slate-800">
						<div class="text-xs text-slate-500">{{ __('Excused') }}</div>
						<div class="text-2xl font-bold text-sky-600 mt-1">{{ studentRes.data.daily_summary.excused + studentRes.data.course_summary.excused }}</div>
					</div>
				</div>

				<div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
						<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Upcoming Live Classes') }}</h3>
						<div v-if="studentRes.data.upcoming_classes?.length" class="space-y-2 text-xs">
							<div v-for="c in studentRes.data.upcoming_classes" :key="c.name" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<div>
									<div class="font-medium">{{ c.title }}</div>
									<div class="text-slate-500">{{ c.date }} · {{ c.time }} ({{ c.timezone }})</div>
								</div>
								<Badge theme="blue" size="sm">{{ c.batch_name }}</Badge>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('No upcoming classes.') }}</div>
					</div>

					<div class="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
						<h3 class="text-sm font-semibold text-slate-900 dark:text-white">{{ __('Recent Attendance History') }}</h3>
						<div v-if="studentRes.data.daily_history?.length" class="space-y-2 text-xs">
							<div v-for="h in studentRes.data.daily_history.slice(0, 10)" :key="h.attendance_name" class="flex items-center justify-between py-1.5 border-b border-slate-100 last:border-0">
								<span>{{ h.attendance_date }} · {{ h.batch }}</span>
								<Badge :theme="h.status === 'Present' ? 'green' : h.status === 'Absent' ? 'red' : 'amber'" size="sm">{{ h.status }}</Badge>
							</div>
						</div>
						<div v-else class="text-xs text-slate-500">{{ __('No attendance records yet.') }}</div>
					</div>
				</div>
			</div>
		</template>
	</div>
</template>

<script setup>
import { computed, reactive, watch } from 'vue'
import { Badge, Button, createResource, FormControl } from 'frappe-ui'

const props = defineProps({
	context: { type: Object, required: true },
})
const emit = defineEmits(['navigate'])

const supFilters = reactive({
	academic_year: '',
	batch: '',
	course: '',
	teacher: '',
	from_date: '',
	to_date: '',
})

const filterOpts = createResource({
	url: 'lms.attendance.api.get_attendance_filter_options',
	auto: props.context.is_supervisor || props.context.is_admin,
})

const batchOptions = computed(() => [
	{ label: __('All Batches'), value: '' },
	...(filterOpts.data?.batches || []).map((b) => ({ label: b.title || b.name, value: b.name })),
])
const courseOptions = computed(() => [
	{ label: __('All Courses'), value: '' },
	...(filterOpts.data?.courses || []).map((c) => ({ label: c.title || c.name, value: c.name })),
])
const teacherOptions = computed(() => [
	{ label: __('All Teachers'), value: '' },
	...(filterOpts.data?.teachers || []).map((t) => ({ label: t, value: t })),
])

const supervisorRes = createResource({
	url: 'lms.attendance.api.get_supervisor_dashboard',
	makeParams: () => ({ ...supFilters }),
	auto: props.context.is_supervisor || props.context.is_admin,
})

watch(supFilters, () => {
	if (props.context.is_supervisor || props.context.is_admin) {
		supervisorRes.reload()
	}
})

const teacherRes = createResource({
	url: 'lms.attendance.api.get_teacher_dashboard',
	auto: !props.context.is_supervisor && !props.context.is_admin && props.context.is_teacher,
})

const studentRes = createResource({
	url: 'lms.attendance.api.get_student_dashboard',
	auto: !props.context.is_supervisor && !props.context.is_admin && !props.context.is_teacher,
})
</script>
