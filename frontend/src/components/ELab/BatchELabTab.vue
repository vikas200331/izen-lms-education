<template>
	<LabDashboard :batch="batch?.data?.name || batch?.name" />
</template>

<script setup lang="ts">
import LabDashboard from '@/pages/ELab/LabDashboard.vue'

defineProps<{
	batch?: Record<string, any>
}>()
</script>
