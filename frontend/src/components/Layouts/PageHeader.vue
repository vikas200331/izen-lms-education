<template>
	<SkeletonLoader v-if="loading" variant="header" />
	<header v-else class="header-frame sticky top-0 z-10 justify-between">
		<div class="flex min-w-0 flex-1 items-center gap-2">
			<template v-if="isMobile">
				<router-link
					v-if="backTo"
					:to="backTo"
					:aria-label="__('Back')"
					class="-ms-3 shrink-0 rounded p-1.5 text-ink-gray-9 transition-colors hover:bg-surface-gray-2"
				>
					<span class="lucide-chevron-left size-4 block" />
				</router-link>
				<span class="min-w-0 truncate text-lg-medium text-ink-gray-9">
					{{ currentLabel }}
				</span>
			</template>
			<template v-else>
				<Breadcrumbs class="h-7 min-w-0" :items="breadcrumbs" />
				<Badge v-if="published" theme="green">{{ __('Published') }}</Badge>
			</template>
		</div>
		<div class="flex shrink-0 items-center gap-2.5">
			<span
				v-if="roleLabel"
				class="hidden sm:inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide"
				:class="roleBadgeClass"
			>
				<span class="h-1.5 w-1.5 rounded-full" :class="roleDotClass"></span>
				{{ roleLabel }}
			</span>
			<BackgroundStyleSwitcher class="hidden sm:inline-block" />
			<ThemeSwitcher compact icon-only class="hidden sm:inline-flex" />
			<slot name="actions" />
		</div>
	</header>
</template>

<script setup lang="ts">
import { computed, inject } from 'vue'
import type { RouteLocationRaw } from 'vue-router'
import { Badge, Breadcrumbs } from 'frappe-ui'
import SkeletonLoader from '@/components/SkeletonLoader.vue'
import BackgroundStyleSwitcher from '@/components/BackgroundStyleSwitcher.vue'
import ThemeSwitcher from '@/components/ThemeSwitcher.vue'
import { useScreenSize } from '@/utils/composables'
import type { Breadcrumb } from '@/types'

const user = inject<any>('$user', null)

const props = withDefaults(
	defineProps<{
		breadcrumbs: Breadcrumb[]
		published?: boolean
		loading?: boolean
	}>(),
	{ published: false, loading: false }
)

const { isMobile } = useScreenSize()

const currentLabel = computed<string>(
	() => props.breadcrumbs[props.breadcrumbs.length - 1]?.label ?? ''
)

const backTo = computed<RouteLocationRaw | null>(
	() => props.breadcrumbs[props.breadcrumbs.length - 2]?.route ?? null
)

const roleInfo = computed(() => {
	const u = user?.data
	if (!u || !u.name || u.name === 'Guest') return null
	const roles: string[] = u.roles || []
	if (roles.includes('Principal')) {
		return {
			label: 'Supervisor Portal',
			badge: 'border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-800 dark:bg-indigo-950/50 dark:text-indigo-300',
			dot: 'bg-indigo-600',
		}
	}
	if (u.is_moderator || roles.includes('System Manager')) {
		return {
			label: 'Administrator',
			badge: 'border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300',
			dot: 'bg-amber-500',
		}
	}
	if (u.is_instructor || u.is_evaluator) {
		return {
			label: 'Instructor',
			badge: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300',
			dot: 'bg-emerald-500',
		}
	}
	return {
		label: 'Student',
		badge: 'border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-800 dark:bg-blue-950/50 dark:text-blue-300',
		dot: 'bg-blue-500',
	}
})

const roleLabel = computed(() => roleInfo.value?.label || '')
const roleBadgeClass = computed(() => roleInfo.value?.badge || '')
const roleDotClass = computed(() => roleInfo.value?.dot || '')
</script>
