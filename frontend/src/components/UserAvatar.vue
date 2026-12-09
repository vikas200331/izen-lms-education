<template>
	<Avatar
		class="avatar border border-outline-gray-2 cursor-auto"
		v-if="user"
		:label="user.full_name"
		:image="user.user_image"
		:size="size"
		v-bind="$attrs"
	/>
</template>
<script setup lang="ts">
import { Avatar, Tooltip } from 'frappe-ui'
import { computed } from 'vue'
import type { UserInfo } from '@/types'

const props = defineProps<{
	user?: UserInfo | null
	size?: string
}>()

const checkSize = computed<string>(() => {
	const sizeMap: Record<string, string> = {
		sm: 'size-1',
		md: 'size-2',
		lg: 'size-3',
		xl: 'size-3',
		'2xl': 'size-3',
	}
	return (props.size && sizeMap[props.size]) || 'size-3'
})
</script>
