<template>
	<PageHeader :breadcrumbs="[{ label: __('Home') }]">
		<template #actions>
			<a
				href="/"
				class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 transition-colors dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
			>
				<span class="lucide-globe size-3.5 text-slate-500" />
				{{ __('Public Website') }}
			</a>
			<router-link
				to="/lms/courses"
				class="inline-flex items-center gap-1.5 rounded-lg bg-[#0B1528] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#142544] transition-colors shadow-2xs"
			>
				<span class="lucide-book-open size-3.5" />
				{{ __('All Courses') }}
			</router-link>
		</template>
	</PageHeader>

	<div class="w-full p-5 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
		<!-- Clean Executive Welcome Card -->
		<div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-5">
			<div class="flex items-start sm:items-center gap-4">
				<div class="w-12 h-12 rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 bg-[#0B1528] flex items-center justify-center shrink-0 p-1 shadow-2xs">
					<img src="/izensphere-logo.png" alt="iZenSphere Logo" class="w-full h-full object-cover rounded-lg" />
				</div>
				<div class="space-y-1">
					<div class="flex flex-wrap items-center gap-2">
						<h1 class="text-xl sm:text-2xl font-bold text-slate-900 dark:text-white tracking-tight">
							{{ __('Welcome back') }}, {{ user.data?.full_name }}
						</h1>
						<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-blue-50 text-blue-700 border border-blue-200/80 dark:bg-blue-950/50 dark:text-blue-300 dark:border-blue-800">
							iZenSphere iLMS
						</span>
					</div>
					<p class="text-sm text-slate-500 dark:text-slate-400">
						{{ subtitle }}
					</p>
				</div>
			</div>

			<div class="flex flex-wrap items-center gap-2.5 shrink-0">
				<button
					v-if="!isAdmin"
					type="button"
					@click="showStreakModal = true"
					:aria-label="
						__('View learning streak: {0} days').format(
							streakInfo.data?.current_streak || 0
						)
					"
					class="inline-flex items-center gap-2 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/40 px-3.5 py-2 rounded-xl cursor-pointer hover:bg-amber-100 transition-colors"
				>
					<span>🔥</span>
					<span class="text-xs font-semibold text-amber-800 dark:text-amber-300">
						{{ streakInfo.data?.current_streak || 0 }} {{ __('Day Streak') }}
					</span>
				</button>

				<router-link
					to="/lms/ai-quiz-generator"
					class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-slate-50 hover:bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 transition-colors"
				>
					<span class="lucide-sparkles size-3.5 text-amber-500" />
					{{ __('AI Quiz Generator') }}
				</router-link>

				<router-link
					v-if="isAdmin"
					to="/lms/batches"
					class="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-[#0B1528] hover:bg-[#142544] text-white transition-colors shadow-2xs"
				>
					<span class="lucide-users size-3.5" />
					{{ __('Manage Batches') }}
				</router-link>
			</div>
		</div>

		<div
			v-if="isHomeLoading"
			class="flex flex-1 items-center justify-center py-20"
		>
			<LoadingIndicator class="size-6 text-slate-500" />
		</div>
		<AdminHome
			v-else-if="isAdmin && currentTab === 'instructor'"
			:liveClasses="adminLiveClasses"
			:evals="adminEvals"
		/>
		<StudentHome
			v-else-if="currentTab === 'student'"
			:myLiveClasses="myLiveClasses"
		/>
	</div>
	<Streak v-model="showStreakModal" :streakInfo="streakInfo" />
</template>
<script setup lang="ts">
import { computed, inject, onMounted, ref } from 'vue'
import { call, createResource, LoadingIndicator, usePageMeta } from 'frappe-ui'
import { sessionStore } from '@/stores/session'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import StudentHome from '@/pages/Home/StudentHome.vue'
import AdminHome from '@/pages/Home/AdminHome.vue'
import Streak from '@/pages/Home/Streak.vue'

const user = inject<any>('$user')
const { brand } = sessionStore()
const evalCount = ref(0)
const currentTab = ref<'student' | 'instructor'>('student')
const showStreakModal = ref(false)

const fetchEvalCount = () => {
	call('frappe.client.get_count', {
		doctype: 'LMS Certificate Request',
		filters: {
			member: user?.data?.name,
			status: 'Upcoming',
			date: ['>=', inject<any>('$dayjs')().format('YYYY-MM-DD')],
		},
	}).then((data: any) => {
		evalCount.value = data
	})
}

const isAdmin = computed(() => {
	return (
		user.data?.is_moderator ||
		user.data?.is_instructor ||
		user.data?.is_evaluator
	)
})

const isHomeLoading = computed(() => {
	if (isAdmin.value) {
		return (
			(adminLiveClasses.loading && !adminLiveClasses.data) ||
			(adminEvals.loading && !adminEvals.data)
		)
	}
	return myLiveClasses.loading && !myLiveClasses.data
})

onMounted(() => {
	if (isAdmin.value) {
		currentTab.value = 'instructor'
	} else {
		currentTab.value = 'student'
		fetchEvalCount()
	}
})

const myLiveClasses = createResource({
	url: 'lms.lms.api.get_my_live_classes',
	auto: !isAdmin.value ? true : false,
})

const adminLiveClasses = createResource({
	url: 'lms.lms.api.get_admin_live_classes',
	auto: isAdmin.value ? true : false,
})

const adminEvals = createResource({
	url: 'lms.lms.api.get_admin_evals',
	auto: isAdmin.value ? true : false,
})

const streakInfo = createResource({
	url: 'lms.lms.api.get_streak_info',
	auto: true,
})

const subtitle = computed(() => {
	if (isAdmin.value) {
		let liveClassSuffix =
			adminLiveClasses.data?.length > 1 ? __('live classes') : __('live class')
		let evalSuffix =
			adminEvals.data?.length > 1 ? __('evaluations') : __('evaluation')
		if (adminLiveClasses.data?.length > 0 && adminEvals.data?.length > 0) {
			return __('You have {0} upcoming {1} and {2} {3} scheduled.').format(
				adminLiveClasses.data.length,
				liveClassSuffix,
				adminEvals.data.length,
				evalSuffix
			)
		} else if (adminLiveClasses.data?.length > 0) {
			return __('You have {0} upcoming {1}.').format(
				adminLiveClasses.data.length,
				liveClassSuffix
			)
		} else if (adminEvals.data?.length > 0) {
			return __('You have {0} {1} scheduled.').format(
				adminEvals.data.length,
				evalSuffix
			)
		}
		return __('Manage your courses and batches at a glance')
	} else {
		let liveClassSuffix =
			myLiveClasses.data?.length > 1 ? __('live classes') : __('live class')
		let evalSuffix = evalCount.value > 1 ? __('evaluations') : __('evaluation')
		if (myLiveClasses.data?.length > 0 && evalCount.value > 0) {
			return __('You have {0} upcoming {1} and {2} {3} scheduled.').format(
				myLiveClasses.data.length,
				liveClassSuffix,
				evalCount.value,
				evalSuffix
			)
		} else if (myLiveClasses.data?.length > 0) {
			return __('You have {0} upcoming {1}.').format(
				myLiveClasses.data.length,
				liveClassSuffix
			)
		} else if (evalCount.value > 0) {
			return __('You have {0} {1} scheduled.').format(
				evalCount.value,
				evalSuffix
			)
		}
		return __('Resume where you left off')
	}
})

usePageMeta(() => {
	return {
		title: __('Home'),
		icon: brand.favicon,
	}
})
</script>
