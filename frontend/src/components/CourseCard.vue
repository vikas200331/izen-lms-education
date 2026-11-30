<template>
	<div
		v-if="course.title"
		class="flex flex-col h-full rounded-2xl overflow-hidden text-slate-900 dark:text-white bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm hover:shadow-xl hover:-translate-y-1 transition-all duration-300 group"
		style="min-height: 340px"
	>
		<div
			class="w-full h-[170px] bg-cover bg-center bg-no-repeat relative overflow-hidden"
			:style="
				course.image
					? { backgroundImage: `url('${encodeURI(course.image)}')` }
					: {
							backgroundImage: gradientColor,
							backgroundBlendMode: 'screen',
					  }
			"
		>
			<div class="absolute inset-0 bg-gradient-to-t from-black/50 via-transparent to-transparent opacity-60 group-hover:opacity-40 transition-opacity"></div>
			<!-- Top floating badge -->
			<div class="absolute top-3 left-3 z-10 flex items-center gap-1.5">
				<span
					v-if="course.membership"
					class="px-2.5 py-1 rounded-md text-[11px] font-bold bg-blue-600/90 text-white backdrop-blur-md shadow-sm"
				>
					{{ Math.ceil(course.membership.progress || 0) }}% {{ __('Done') }}
				</span>
				<span
					v-else-if="course.featured"
					class="px-2.5 py-1 rounded-md text-[11px] font-bold bg-amber-500/90 text-slate-950 backdrop-blur-md shadow-sm"
				>
					★ {{ __('Featured') }}
				</span>
			</div>

			<div
				v-if="!course.image"
				class="flex items-center justify-center text-white flex-1 font-extrabold my-auto px-5 text-center leading-6 h-full relative z-10 drop-shadow-md"
				:class="
					course.title.length > 32
						? 'text-lg'
						: course.title.length > 20
						? 'text-2xl'
						: 'text-3xl'
				"
			>
				{{ course.title }}
			</div>
		</div>

		<div class="flex flex-col flex-auto p-5">
			<!-- Metadata bar -->
			<div class="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 mb-2.5">
				<div v-if="course.lessons" class="flex items-center gap-1.5 font-medium">
					<span class="lucide-book-open size-3.5 text-blue-500" />
					<span>{{ course.lessons }} {{ __('Lessons') }}</span>
				</div>
				<div v-if="course.enrollments" class="flex items-center gap-1 text-[11px]">
					<span class="lucide-users size-3 text-slate-400" />
					<span>{{ formatAmount(course.enrollments) }}</span>
				</div>
				<div v-if="course.rating" class="flex items-center gap-1 font-semibold text-amber-500">
					<LucideStar class="size-3.5 fill-amber-400 text-amber-400" />
					<span>{{ formatRating(course.rating) }}</span>
				</div>
			</div>

			<!-- Course Title -->
			<h3
				v-if="course.image"
				class="font-bold text-slate-900 dark:text-white text-base leading-snug line-clamp-2 mb-1.5 group-hover:text-blue-600 transition-colors"
			>
				{{ course.title }}
			</h3>

			<!-- Short Intro -->
			<p class="short-introduction text-xs text-slate-500 dark:text-slate-400 line-clamp-2 mb-3 leading-relaxed">
				{{ course.short_introduction }}
			</p>

			<!-- Progress bar if enrolled -->
			<div v-if="user && course.membership" class="mb-4 space-y-1">
				<ProgressBar :progress="course.membership.progress" />
				<div class="text-[11px] font-semibold text-blue-600 dark:text-blue-400">
					{{ Math.ceil(course.membership.progress) }}% {{ __('completed') }}
				</div>
			</div>

			<!-- Footer with Instructor & Pricing -->
			<div class="flex items-center justify-between mt-auto pt-3 border-t border-slate-100 dark:border-slate-800">
				<div class="flex items-center gap-2">
					<div class="h-6">
						<UserAvatar
							v-if="course.instructors?.[0]"
							:user="course.instructors[0]"
						/>
					</div>
					<CourseInstructors :instructors="course.instructors" class="text-xs text-slate-700 dark:text-slate-300 font-medium truncate max-w-[130px]" />
				</div>

				<div class="flex items-center gap-2">
					<div v-if="course.paid_course" class="font-bold text-sm text-slate-900 dark:text-white">
						{{ course.price }}
					</div>
					<div v-else class="text-xs font-semibold text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40 px-2 py-0.5 rounded">
						{{ __('Free') }}
					</div>

					<Tooltip
						v-if="course.paid_certificate || course.enable_certification"
						:text="__('Get Certified')"
					>
						<span class="lucide-graduation-cap size-4 text-slate-400 hover:text-amber-500 transition-colors" />
					</Tooltip>
				</div>
			</div>
		</div>
	</div>
</template>
<script setup>
import { sessionStore } from '@/stores/session'
import { Tooltip } from 'frappe-ui'
import { formatAmount, formatRating } from '@/utils'
import { theme } from '@/utils/theme'
import { computed, watch } from 'vue'
import CourseInstructors from '@/components/CourseInstructors.vue'
import UserAvatar from '@/components/UserAvatar.vue'
import ProgressBar from '@/components/ProgressBar.vue'

const { user } = sessionStore()

const props = defineProps({
	course: {
		type: Object,
		default: null,
	},
})

const gradientColor = computed(() => {
	let color = props.course.card_gradient?.toLowerCase() || 'amber'
	return `linear-gradient(to top right, black, var(--${color}-400))`
})
</script>
<style>
.course-card-pills {
	background: #ffffff;
	margin-left: 0;
	margin-right: 0.5rem;
	padding: 3.5px 8px;
	font-size: 11px;
	text-align: center;
	letter-spacing: 0.011em;
	text-transform: uppercase;
	font-weight: 600;
	width: fit-content;
}

.avatar-group {
	display: inline-flex;
	align-items: center;
}

.avatar-group .avatar {
	transition: margin 0.1s ease-in-out;
}

.avatar-group.overlap .avatar + .avatar {
	margin-inline-start: calc(-8px);
}

.short-introduction {
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	text-overflow: ellipsis;
	width: 100%;
	overflow: hidden;
	margin: 0.25rem 0 1.25rem;
	line-height: 1.5;
}
</style>
