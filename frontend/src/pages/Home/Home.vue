<template>
	<PageHeader :breadcrumbs="[{ label: __('Home') }]">
		<template #actions>
			<a
				href="/"
				class="iz-btn-outline !py-1.5 !px-3 !text-xs"
			>
				<span class="lucide-globe size-3.5" style="color: var(--iz-text-secondary)" />
				{{ __('Public Website') }}
			</a>
			<router-link
				to="/courses"
				class="iz-btn-primary !py-1.5 !px-3 !text-xs"
			>
				<span class="lucide-book-open size-3.5" />
				{{ __('All Courses') }}
			</router-link>
		</template>
	</PageHeader>

	<div class="w-full p-5 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
		<!-- Clean Academic Welcome Banner -->
		<div class="iz-card iz-banner-pastel p-6 flex flex-col md:flex-row md:items-center justify-between gap-5">
			<div class="flex items-start sm:items-center gap-4">
				<div
					class="w-12 h-12 rounded-xl overflow-hidden border flex items-center justify-center shrink-0 p-1"
					style="border-color: var(--iz-border); background-color: var(--iz-surface-secondary)"
				>
					<img :src="'/assets/lms/images/izensphere-logo.png'" alt="Izensphere Logo" class="w-full h-full object-cover rounded-lg" />
				</div>
				<div class="space-y-1">
					<div class="flex flex-wrap items-center gap-2">
						<h1
							class="text-xl sm:text-2xl font-bold tracking-tight"
							style="color: var(--iz-text-primary)"
						>
							{{ __('Welcome back') }}, {{ user.data?.full_name }}
						</h1>
						<span class="iz-badge iz-badge-primary">
							Izensphere LMS
						</span>
					</div>
					<p class="text-sm" style="color: var(--iz-text-secondary)">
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
					class="inline-flex items-center gap-2 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/40 px-3.5 py-2 rounded-lg cursor-pointer hover:bg-amber-100 transition-colors"
				>
					<span>🔥</span>
					<span class="text-xs font-semibold text-amber-900 dark:text-amber-300">
						{{ streakInfo.data?.current_streak || 0 }} {{ __('Day Streak') }}
					</span>
				</button>

				<router-link
					v-if="isAdmin"
					to="/ai-assessment/quiz-generator"
					class="iz-btn-secondary !py-2 !px-3.5 !text-xs"
				>
					<span class="lucide-sparkles size-3.5 text-brand-gold" />
					{{ __('AI Quiz Generator') }}
				</router-link>

				<router-link
					v-if="isAdmin"
					to="/batches"
					class="iz-btn-primary !py-2 !px-3.5 !text-xs"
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
