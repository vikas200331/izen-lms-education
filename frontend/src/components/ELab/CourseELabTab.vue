<template>
	<LabDashboard :course="course?.data?.name || course?.name" />
</template>

<script setup lang="ts">
import LabDashboard from '@/pages/ELab/LabDashboard.vue'

defineProps<{
	course?: Record<string, any>
}>()
</script>
