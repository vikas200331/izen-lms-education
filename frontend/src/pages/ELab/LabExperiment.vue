<template>
	<LabWorkspace
		:experiment-id="experimentName"
		@back="router.back()"
	/>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import LabWorkspace from '@/components/ELab/LabWorkspace.vue'

defineProps<{
	experimentName: string
}>()

const router = useRouter()
</script>
