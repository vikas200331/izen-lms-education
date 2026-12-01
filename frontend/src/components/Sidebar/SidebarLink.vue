<template>
	<button
		v-if="link && !link.onlyMobile"
		:data-notifications-trigger="link.panel === 'notifications' ? '' : null"
		class="flex w-full h-8 cursor-pointer items-center rounded-lg duration-200 ease-in-out focus:outline-none focus:transition-none focus-visible:rounded-lg focus-visible:ring-2 focus-visible:ring-blue-500/40"
		:class="
			isActive
				? 'bg-blue-50 text-blue-700 font-semibold shadow-2xs ring-1 ring-blue-200/70 dark:bg-blue-950/60 dark:text-blue-300 dark:ring-blue-800/60'
				: 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800/70'
		"
		@click="handleClick"
	>
		<div
			class="flex items-center w-full duration-200 ease-in-out group"
			:class="isCollapsed ? 'p-1.5 relative justify-center' : 'px-2.5 py-1.5'"
		>
			<Tooltip
				:text="__(link.label)"
				placement="right"
				:disabled="!isCollapsed"
			>
				<slot name="icon">
					<span class="grid h-5 w-6 flex-shrink-0 place-items-center">
						<component
							:is="typeof link.icon === 'string' ? icons[link.icon] : link.icon"
							class="h-4 w-4 stroke-1.5 transition-colors"
							:class="isActive ? 'text-blue-600 dark:text-blue-400' : 'text-slate-500 group-hover:text-slate-800 dark:text-slate-400'"
						/>
					</span>
				</slot>
			</Tooltip>
			<Tooltip
				:text="__(link.label)"
				placement="right"
				:disabled="isCollapsed"
				:hoverDelay="1.5"
			>
				<span
					class="min-w-0 truncate text-p-sm duration-300 ease-in-out"
					:class="
						isCollapsed
							? 'ms-0 w-0 overflow-hidden opacity-0'
							: 'ms-2 w-auto opacity-100'
					"
				>
					{{ __(link.label) }}
				</span>
			</Tooltip>
			<KeyboardShortcut
				v-if="link.shortcut && !isCollapsed"
				bg
				:combo="link.shortcut"
				class="!ms-auto"
			/>
			<span
				v-if="link.count && !isCollapsed"
				class="!ms-auto block text-p-xs text-ink-gray-5"
				:class="
					isCollapsed && link.count > 9
						? 'absolute top-[2px] end-0 bg-surface-base'
						: ''
				"
			>
				{{ link.count }}
			</span>
			<div
				v-if="showControls && !isCollapsed"
				class="flex items-center gap-x-2 !ms-auto block text-p-xs text-ink-gray-5 group-hover:visible invisible"
			>
				<component
					:is="icons['Edit']"
					class="h-3 w-3 stroke-1.5 text-ink-gray-7"
					@click.stop="openModal(link)"
				/>
				<component
					:is="icons['X']"
					class="h-3 w-3 stroke-1.5 text-ink-gray-7"
					@click.stop="deletePage(link)"
				/>
			</div>
		</div>
	</button>
	<ContactUsEmail v-model="showContactForm" />
</template>
<script setup lang="ts">
import { KeyboardShortcut, Tooltip } from 'frappe-ui'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import ContactUsEmail from '@/components/ContactUsEmail.vue'
import * as icons from 'lucide-vue-next'
import { toggleNotifications } from '@/stores/notifications'
import { useSettings } from '@/stores/settings'
import type { SidebarLink } from '@/types'
import { openExternal } from '@/utils/openExternal'

const router = useRouter()
const settingsStore = useSettings()
const emit = defineEmits<{
	openModal: [link: SidebarLink]
	deletePage: [link: SidebarLink]
}>()
const showContactForm = ref<boolean>(false)

const props = withDefaults(
	defineProps<{
		link: SidebarLink
		isCollapsed?: boolean
		showControls?: boolean
		activeTab?: string
	}>(),
	{
		isCollapsed: false,
		showControls: false,
		activeTab: '',
	}
)

function handleClick(): void {
	if (props.link.action === 'commandPalette') {
		settingsStore.isCommandPaletteOpen = true
		return
	}
	if (props.link.panel === 'notifications') {
		toggleNotifications()
		return
	}
	if (props.link.action === 'contactUs') {
		showContactForm.value = true
		return
	}
	if (props.link.to && router.hasRoute(props.link.to)) {
		router.push({ name: props.link.to })
	} else if (props.link.to?.includes('@')) {
		showContactForm.value = true
	} else if (props.link.to) {
		if (props.link.to.startsWith('http')) {
			openExternal(props.link.to)
			return
		}
		window.location.href = `/${props.link.to}`
	}
}

const isActive = computed<boolean>(() => {
	return Boolean(
		props.link?.activeFor?.includes(router.currentRoute.value.name as string) ||
			(props.activeTab && props.link?.label?.includes(props.activeTab))
	)
})

function openModal(link: SidebarLink): void {
	emit('openModal', link)
}

function deletePage(link: SidebarLink): void {
	emit('deletePage', link)
}
</script>
