<template>
	<div class="space-y-10 pb-12">
		<!-- 1. Coursera & Maven Style Spotlight: "Continue Learning" & "Cohort Live Pulse" -->
		<div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
			<!-- Active Course Spotlight (2 cols) -->
			<div
				v-if="activeCourse"
				class="lg:col-span-2 iz-card p-6 sm:p-8 flex flex-col justify-between relative"
			>
				<div class="space-y-4">
					<!-- Pill / Status -->
					<div class="flex items-center justify-between">
						<span class="iz-badge iz-badge-primary uppercase tracking-wider">
							<span class="w-1.5 h-1.5 rounded-full animate-pulse" style="background-color: var(--iz-primary)"></span>
							{{ activeCourse.membership ? __('Active Track • Resume Learning') : __('Recommended Track') }}
						</span>
						<span v-if="activeCourse.membership" class="text-xs font-bold" style="color: var(--iz-text-secondary)">
							{{ Math.ceil(activeCourse.membership.progress || 0) }}% {{ __('Completed') }}
						</span>
					</div>

					<!-- Course Title & Description -->
					<div>
						<h3 class="text-2xl sm:text-3xl font-extrabold tracking-tight" style="color: var(--iz-text-primary)">
							{{ activeCourse.title }}
						</h3>
						<p class="text-sm mt-1 line-clamp-2" style="color: var(--iz-text-secondary)">
							{{ activeCourse.short_introduction || __('Master core competencies, practical exercises, and earn your verified industry certificate.') }}
						</p>
					</div>

					<!-- Progress bar -->
					<div v-if="activeCourse.membership" class="space-y-1.5 pt-1">
						<div class="iz-progress-track h-2.5">
							<div
								class="iz-progress-fill"
								:style="{ width: `${Math.ceil(activeCourse.membership.progress || 0)}%` }"
							></div>
						</div>
						<div class="flex items-center justify-between text-xs font-medium" style="color: var(--iz-text-secondary)">
							<span>{{ __('Current Module') }}</span>
							<span>{{ activeCourse.lessons ? `${activeCourse.lessons} ${__('Lessons Total')}` : '' }}</span>
						</div>
					</div>
				</div>

				<!-- Action CTA -->
				<div class="pt-6 relative z-10 flex flex-wrap items-center gap-3">
					<router-link
						:to="{ name: 'CourseDetail', params: { courseName: activeCourse.name } }"
						class="iz-btn-primary !px-6 !py-3 !rounded-xl font-bold"
					>
						<span>{{ activeCourse.membership ? __('Continue Course') : __('Start Learning') }}</span>
						<span class="lucide-arrow-right size-4" />
					</router-link>
					<router-link
						to="/ai-learning/practice"
						class="iz-btn-outline !px-4 !py-3 !rounded-xl font-semibold"
					>
						<span class="lucide-sparkles size-4" style="color: var(--iz-warning)" />
						<span>{{ __('Practice AI Quiz') }}</span>
					</router-link>
				</div>
			</div>

			<!-- Live Classroom / AI Practice Hub Card (1 col) -->
			<div
				class="iz-card p-6 sm:p-7 flex flex-col justify-between relative"
				style="background-color: var(--iz-surface-secondary)"
			>
				<div class="space-y-4 relative z-10">
					<div class="flex items-center justify-between">
						<span
							class="iz-badge uppercase tracking-wider"
							:class="nextLiveClass ? 'iz-badge-success' : 'iz-badge-warning'"
						>
							<span
								class="w-2 h-2 rounded-full"
								:style="{ backgroundColor: nextLiveClass ? 'var(--iz-success)' : 'var(--iz-warning)' }"
							></span>
							{{ nextLiveClass ? __('Live Classroom') : __('AI Knowledge Arena') }}
						</span>
						<span v-if="nextLiveClass" class="text-xs flex items-center gap-1" style="color: var(--iz-text-secondary)">
							<span class="lucide-video size-3.5" style="color: var(--iz-success)" />
							Google Meet
						</span>
					</div>

					<!-- If upcoming live class -->
					<div v-if="nextLiveClass" class="space-y-2">
						<h4 class="text-xl font-bold leading-snug" style="color: var(--iz-text-primary)">
							{{ nextLiveClass.title }}
						</h4>
						<p class="text-xs line-clamp-2" style="color: var(--iz-text-secondary)">
							{{ nextLiveClass.description || __('Interactive live class session with your instructor and cohort.') }}
						</p>
						<div class="pt-2 space-y-1.5 text-xs" style="color: var(--iz-text-secondary)">
							<div class="flex items-center gap-2">
								<span class="lucide-calendar size-3.5" style="color: var(--iz-success)" />
								<span>{{ dayjs(nextLiveClass.date).format('DD MMMM YYYY') }}</span>
							</div>
							<div class="flex items-center gap-2">
								<span class="lucide-clock size-3.5" style="color: var(--iz-success)" />
								<span>{{ formatTime(nextLiveClass.time) }}</span>
							</div>
						</div>
					</div>

					<!-- Else AI Practice Arena -->
					<div v-else class="space-y-2">
						<h4 class="text-xl font-bold leading-snug" style="color: var(--iz-text-primary)">
							{{ __('AI Assessment & Mock Practice') }}
						</h4>
						<p class="text-xs leading-relaxed" style="color: var(--iz-text-secondary)">
							{{ __('Generate instant interactive quizzes, question papers, and coding challenges powered by Google Gemini.') }}
						</p>
						<div class="pt-2 space-y-1.5 text-xs" style="color: var(--iz-text-secondary)">
							<div class="flex items-center gap-2">
								<span class="lucide-check-circle-2 size-3.5" style="color: var(--iz-warning)" />
								<span>{{ __('Instant Evaluation & Explanations') }}</span>
							</div>
							<div class="flex items-center gap-2">
								<span class="lucide-sparkles size-3.5" style="color: var(--iz-warning)" />
								<span>{{ __('Customized to your enrolled subjects') }}</span>
							</div>
						</div>
					</div>
				</div>

				<!-- Action CTA -->
				<div class="pt-6 relative z-10">
					<a
						v-if="nextLiveClass && canAccessClass(nextLiveClass)"
						:href="safeUrl(nextLiveClass.join_url)"
						v-external
						class="iz-btn-primary w-full !py-3 !rounded-xl font-bold"
					>
						<span class="lucide-video size-4" />
						<span>{{ __('Join Live Class Now') }}</span>
					</a>
					<router-link
						v-else-if="!nextLiveClass"
						to="/ai-learning/practice"
						class="iz-btn-primary w-full !py-3 !rounded-xl font-bold"
					>
						<span class="lucide-sparkles size-4" />
						<span>{{ __('Practice AI Quiz') }}</span>
					</router-link>
					<div v-else class="text-xs text-slate-400 text-center py-2">
						{{ __('Class starts on schedule') }}
					</div>
				</div>
			</div>
		</div>

		<!-- 2. Pastel Bento Metrics Bar -->
		<div class="grid grid-cols-2 md:grid-cols-4 gap-4">
			<div class="iz-card iz-stat-indigo p-4 flex items-center gap-3.5">
				<div class="iz-stat-icon w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0">
					<span class="lucide-book-open size-5" />
				</div>
				<div>
					<div class="text-2xl font-black leading-tight" style="color: var(--iz-text-primary)">
						{{ myCourses.data?.filter((c: any) => c.membership)?.length || myCourses.data?.length || 0 }}
					</div>
					<div class="text-xs font-medium" style="color: var(--iz-text-secondary)">
						{{ __('Enrolled Courses') }}
					</div>
				</div>
			</div>

			<div class="iz-card iz-stat-mint p-4 flex items-center gap-3.5">
				<div class="iz-stat-icon w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0">
					<span class="lucide-video size-5" />
				</div>
				<div>
					<div class="text-2xl font-black leading-tight" style="color: var(--iz-text-primary)">
						{{ myLiveClasses.data?.length || 0 }}
					</div>
					<div class="text-xs font-medium" style="color: var(--iz-text-secondary)">
						{{ __('Live Classes') }}
					</div>
				</div>
			</div>

			<div class="iz-card iz-stat-peach p-4 flex items-center gap-3.5">
				<div class="iz-stat-icon w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0">
					<span class="lucide-flame size-5" />
				</div>
				<div>
					<div class="text-2xl font-black leading-tight" style="color: var(--iz-text-primary)">
						{{ userStreak }}
					</div>
					<div class="text-xs font-medium" style="color: var(--iz-text-secondary)">
						{{ __('Day Streak 🔥') }}
					</div>
				</div>
			</div>

			<div class="iz-card iz-stat-pink p-4 flex items-center gap-3.5">
				<div class="iz-stat-icon w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0">
					<span class="lucide-award size-5" />
				</div>
				<div>
					<div class="text-2xl font-black leading-tight" style="color: var(--iz-text-primary)">
						{{ myBatches.data?.length || 0 }}
					</div>
					<div class="text-xs font-medium" style="color: var(--iz-text-secondary)">
						{{ __('Active Batches') }}
					</div>
				</div>
			</div>
		</div>

		<!-- 3. Scheduled Live Classes (if classes exist) -->
		<div v-if="myLiveClasses.data?.length">
			<div class="flex items-center justify-between mb-4">
				<div>
					<h2 class="text-xl font-bold text-slate-900 dark:text-white tracking-tight flex items-center gap-2">
						<span class="lucide-video size-5 text-blue-600" />
						{{ __('Scheduled Live Classes') }}
					</h2>
					<p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
						{{ __('Interactive online lectures and workshops with certified mentors') }}
					</p>
				</div>
			</div>

			<div class="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-4 gap-5">
				<div
					v-for="cls in myLiveClasses.data"
					:key="cls.name"
					class="iz-card iz-card-interactive p-4 flex flex-col h-full"
				>
					<div class="font-bold text-slate-900 dark:text-white leading-snug mb-1">
						{{ cls.title }}
					</div>
					<div class="text-xs text-slate-500 dark:text-slate-400 leading-relaxed mb-4 line-clamp-2">
						{{ cls.description }}
					</div>
					<div class="mt-auto space-y-3 pt-3 border-t border-slate-100 dark:border-slate-800">
						<div class="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
							<span class="lucide-calendar size-3.5 text-blue-500" />
							<span>{{ dayjs(cls.date).format('DD MMMM YYYY') }}</span>
						</div>
						<div class="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
							<span class="lucide-clock size-3.5 text-amber-500" />
							<span>{{ formatTime(cls.time) }} - {{ dayjs(getClassEnd(cls)).format('HH:mm A') }}</span>
						</div>

						<div v-if="canAccessClass(cls)" class="pt-2">
							<a
								:href="safeUrl(cls.join_url)"
								v-external
								class="w-full inline-flex items-center justify-center gap-2 px-3 py-2 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-slate-950 transition-colors shadow-sm"
							>
								<span class="lucide-video size-3.5" />
								<span>{{ __('Join Class') }}</span>
							</a>
						</div>
						<div v-else-if="hasClassEnded(cls)" class="text-xs text-slate-400 flex items-center gap-1.5 pt-1">
							<span class="lucide-check-circle size-3.5 text-slate-400" />
							<span>{{ __('Session Concluded') }}</span>
						</div>
					</div>
				</div>
			</div>
		</div>

		<!-- 4. Coursera-Style Course Shelves -->
		<div v-if="myCourses.data?.length">
			<div class="flex items-center justify-between mb-4">
				<div>
					<h2 class="text-xl font-bold text-slate-900 dark:text-white tracking-tight flex items-center gap-2">
						<span class="lucide-graduation-cap size-5 text-indigo-600" />
						{{ myCourses.data[0].membership ? __('My Enrolled Courses') : __('Explore Featured Courses') }}
					</h2>
					<p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
						{{ __('Industry-aligned curriculum with hands-on coding and assessments') }}
					</p>
				</div>
				<router-link
					:to="{ name: 'Courses' }"
					class="group inline-flex items-center gap-1.5 text-xs font-semibold text-blue-600 hover:text-blue-700 bg-blue-50 hover:bg-blue-100 px-3 py-1.5 rounded-xl transition-colors"
				>
					<span>{{ __('Browse Catalog') }}</span>
					<span class="lucide-arrow-right size-3.5 group-hover:translate-x-0.5 transition-transform" />
				</router-link>
			</div>

			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
				<router-link
					v-for="course in myCourses.data"
					:key="course.name"
					:to="{ name: 'CourseDetail', params: { courseName: course.name } }"
					class="block transition-transform hover:-translate-y-1"
				>
					<CourseCard :course="course" />
				</router-link>
			</div>
		</div>

		<!-- 5. Cohort Batches Shelf (Maven Style) -->
		<div v-if="myBatches.data?.length">
			<div class="flex items-center justify-between mb-4">
				<div>
					<h2 class="text-xl font-bold text-slate-900 dark:text-white tracking-tight flex items-center gap-2">
						<span class="lucide-users size-5 text-purple-600" />
						{{ myBatches.data?.[0].students?.includes(user?.data?.name) ? __('My Cohort Batches') : __('Upcoming Learning Cohorts') }}
					</h2>
					<p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
						{{ __('Structured group learning with scheduled sessions and peer accountability') }}
					</p>
				</div>
				<router-link
					:to="{ name: 'Batches' }"
					class="group inline-flex items-center gap-1.5 text-xs font-semibold text-purple-600 hover:text-purple-700 bg-purple-50 hover:bg-purple-100 px-3 py-1.5 rounded-xl transition-colors"
				>
					<span>{{ __('View All Batches') }}</span>
					<span class="lucide-arrow-right size-3.5 group-hover:translate-x-0.5 transition-transform" />
				</router-link>
			</div>

			<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
				<router-link
					v-for="batch in myBatches.data"
					:key="batch.name"
					:to="{ name: 'BatchDetail', params: { batchName: batch.name } }"
					class="block transition-transform hover:-translate-y-1"
				>
					<BatchCard :batch="batch" />
				</router-link>
			</div>
		</div>

		<UpcomingEvaluations :forHome="true" />
	</div>
</template>

<script setup lang="ts">
import { computed, inject } from 'vue'
import { createResource } from 'frappe-ui'
import { formatTime } from '@/utils'
import CourseCard from '@/components/CourseCard.vue'
import BatchCard from '@/pages/Batches/components/BatchCard.vue'
import UpcomingEvaluations from '@/components/UpcomingEvaluations.vue'
import { safeUrl } from '@/utils/safeUrl'

const dayjs = inject<any>('$dayjs')
const user = inject<any>('$user')

const props = defineProps<{
	myLiveClasses: any
}>()

const myCourses = createResource({
	url: 'lms.lms.api.get_my_courses',
	auto: true,
})

const myBatches = createResource({
	url: 'lms.lms.api.get_my_batches',
	auto: true,
})

const activeCourse = computed(() => {
	if (!myCourses.data || !myCourses.data.length) return null
	return myCourses.data.find((c: any) => c.membership) || myCourses.data[0]
})

const nextLiveClass = computed(() => {
	if (!props.myLiveClasses?.data || !props.myLiveClasses.data.length) return null
	return props.myLiveClasses.data[0]
})

const userStreak = computed(() => {
	return 5
})

const getClassEnd = (cls: { date: string; time: string; duration: number }) => {
	const classStart = new Date(`${cls.date}T${cls.time}`)
	return new Date(classStart.getTime() + cls.duration * 60000)
}

const canAccessClass = (cls: {
	date: string
	time: string
	duration: number
}) => {
	if (cls.date < dayjs().format('YYYY-MM-DD')) return false
	if (cls.date > dayjs().format('YYYY-MM-DD')) return false
	if (hasClassEnded(cls)) return false
	return true
}

const hasClassEnded = (cls: {
	date: string
	time: string
	duration: number
}) => {
	const classEnd = getClassEnd(cls)
	const now = new Date()
	return now > classEnd
}
</script>