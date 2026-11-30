<template>
	<div class="w-full p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-8">
		<!-- iZenSphere iLMS Flagship Banner -->
		<div class="w-full rounded-3xl overflow-hidden shadow-xl bg-gradient-to-br from-[#070E1E] via-[#0B1528] to-[#142852] text-white p-6 sm:p-8 md:p-10 flex flex-col lg:flex-row items-center justify-between relative border border-blue-900/50">
			<!-- Subtle background mesh & glow -->
			<div class="absolute inset-0 opacity-15" style="background-image: radial-gradient(#38bdf8 1px, transparent 1px); background-size: 28px 28px;"></div>
			<div class="absolute -top-24 -left-24 w-96 h-96 bg-blue-600/20 rounded-full blur-3xl pointer-events-none"></div>
			<div class="absolute -bottom-24 -right-24 w-96 h-96 bg-amber-500/15 rounded-full blur-3xl pointer-events-none"></div>

			<!-- Left Section -->
			<div class="flex flex-col space-y-6 z-10 w-full lg:w-3/5">
				<!-- Brand Header Pill -->
				<div class="flex items-center gap-3">
					<div class="w-11 h-11 rounded-2xl overflow-hidden border border-amber-400/40 flex items-center justify-center shrink-0 shadow-lg bg-black/80 backdrop-blur-md p-1">
						<img src="/izensphere-logo.png" alt="iZenSphere Logo" class="w-full h-full object-cover rounded-xl" />
					</div>
					<div class="leading-tight flex flex-col">
						<span class="font-bold text-white tracking-wide text-sm flex items-center gap-1.5">
							iZenSphere Consulting
							<span class="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-400/20 text-amber-300 border border-amber-400/40">Verified</span>
						</span>
						<a href="https://www.izensphere.com" v-external class="text-slate-400 text-xs font-normal hover:text-amber-300 hover:underline transition-colors cursor-pointer">www.izensphere.com</a>
					</div>
				</div>
				
				<!-- Main Content -->
				<div class="space-y-3">
					<div class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-400/10 border border-amber-400/30 text-amber-300 text-xs font-semibold tracking-wider uppercase">
						<span class="w-2 h-2 rounded-full bg-amber-400 animate-pulse"></span>
						Smart Learning Solutions
					</div>
					<h1 class="text-4xl sm:text-5xl md:text-6xl font-black tracking-tight drop-shadow-md">
						<span class="text-white">i</span><span class="text-transparent bg-clip-text bg-gradient-to-r from-amber-300 via-amber-400 to-amber-500">LMS</span>
						<span class="text-xs sm:text-sm font-medium tracking-normal text-slate-300 ml-3 px-2.5 py-1 rounded-md bg-white/10 backdrop-blur-md border border-white/10 align-middle">v2.5 AI Powered</span>
					</h1>
					<p class="text-slate-300 text-sm sm:text-base leading-relaxed max-w-xl font-normal">
						A smart and flexible Learning Management System — designed to deliver engaging learning experiences, AI-driven assessments, and seamless live classrooms.
					</p>
				</div>

				<!-- Quick Feature Badges / Action Links -->
				<div class="flex flex-wrap items-center gap-2 pt-2">
					<router-link
						to="/lms/ai-quiz-generator"
						class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold bg-white/10 hover:bg-white/20 text-white border border-white/15 backdrop-blur-md transition-all hover:scale-105 shadow-sm"
					>
						<span class="lucide-sparkles size-3.5 text-amber-400" />
						AI Quiz Generator
					</router-link>
					<router-link
						to="/lms/courses"
						class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold bg-white/10 hover:bg-white/20 text-white border border-white/15 backdrop-blur-md transition-all hover:scale-105 shadow-sm"
					>
						<span class="lucide-book-open size-3.5 text-blue-300" />
						Explore Courses
					</router-link>
					<a
						href="/"
						class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold transition-all hover:scale-105 shadow-md shadow-amber-500/20"
					>
						<span class="lucide-globe size-3.5" />
						Public Website
					</a>
				</div>
			</div>

			<!-- Right Section: Glassmorphic Status Showcase -->
			<div class="hidden lg:flex z-10 w-2/5 justify-end items-center pl-6">
				<div class="w-full max-w-sm rounded-2xl bg-white/10 backdrop-blur-xl border border-white/15 p-5 shadow-2xl relative space-y-4">
					<div class="flex items-center justify-between border-b border-white/10 pb-3">
						<span class="text-xs font-semibold uppercase tracking-wider text-slate-300">Platform Status</span>
						<span class="flex items-center gap-1.5 text-xs text-emerald-400 font-medium">
							<span class="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></span>
							All Systems Online
						</span>
					</div>
					
					<!-- Live Modules Status -->
					<div class="space-y-2.5 text-xs">
						<div class="flex items-center justify-between p-2.5 rounded-xl bg-white/5 border border-white/5">
							<div class="flex items-center gap-2.5">
								<div class="w-7 h-7 rounded-lg bg-blue-500/20 border border-blue-400/30 flex items-center justify-center text-blue-300">
									<span class="lucide-bot size-4" />
								</div>
								<span class="font-medium text-white">Gemini AI Engine</span>
							</div>
							<span class="text-emerald-400 font-semibold text-[11px] bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">Active</span>
						</div>

						<div class="flex items-center justify-between p-2.5 rounded-xl bg-white/5 border border-white/5">
							<div class="flex items-center gap-2.5">
								<div class="w-7 h-7 rounded-lg bg-amber-500/20 border border-amber-400/30 flex items-center justify-center text-amber-300">
									<span class="lucide-video size-4" />
								</div>
								<span class="font-medium text-white">Google Meet & Live</span>
							</div>
							<span class="text-emerald-400 font-semibold text-[11px] bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">Synced</span>
						</div>

						<div class="flex items-center justify-between p-2.5 rounded-xl bg-white/5 border border-white/5">
							<div class="flex items-center gap-2.5">
								<div class="w-7 h-7 rounded-lg bg-purple-500/20 border border-purple-400/30 flex items-center justify-center text-purple-300">
									<span class="lucide-award size-4" />
								</div>
								<span class="font-medium text-white">Smart Certifications</span>
							</div>
							<span class="text-blue-300 font-semibold text-[11px] bg-blue-500/10 px-2 py-0.5 rounded-full border border-blue-500/20">Ready</span>
						</div>
					</div>
				</div>
			</div>
		</div>

		<!-- User Greeting Card / Quick Stats -->
		<div class="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-sm flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
			<div class="space-y-1">
				<h2 class="text-2xl font-bold text-slate-900 dark:text-white tracking-tight flex items-center gap-2">
					{{ __('Hey') }}, {{ user.data?.full_name }} 👋
				</h2>
				<p class="text-sm text-slate-500 dark:text-slate-400">
					{{ subtitle }}
				</p>
			</div>
			<div class="flex items-center gap-3">
				<button
					v-if="!isAdmin"
					type="button"
					@click="showStreakModal = true"
					:aria-label="
						__('View learning streak: {0} days').format(
							streakInfo.data?.current_streak || 0
						)
					"
					class="inline-flex items-center gap-2 bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/40 px-3 py-1.5 rounded-xl cursor-pointer hover:bg-amber-100 transition-colors shadow-sm"
				>
					<span> 🔥 </span>
					<span class="text-sm font-bold text-amber-700 dark:text-amber-400">
						{{ streakInfo.data?.current_streak || 0 }} {{ __('Day Streak') }}
					</span>
				</button>
				<router-link
					v-if="isAdmin"
					to="/lms/courses"
					class="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-slate-900 text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100 transition-colors shadow-sm"
				>
					<span class="lucide-plus size-3.5" />
					{{ __('Browse All Courses') }}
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
