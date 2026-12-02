<template>
	<div class="space-y-4">
		<div v-if="publishedResults.length === 0" class="text-sm text-slate-500 py-8 text-center border rounded-xl bg-white">
			{{ __('No published practical results yet.') }}
		</div>
		<div v-else class="grid grid-cols-1 md:grid-cols-2 gap-4">
			<div
				v-for="res in publishedResults"
				:key="res.name"
				class="bg-white border rounded-xl p-4 space-y-2"
			>
				<div class="flex items-start justify-between gap-2">
					<div>
						<h3 class="font-semibold text-slate-900">{{ res.experiment_title || res.experiment }}</h3>
						<p class="text-xs text-slate-500">{{ res.language }} • {{ res.submitted_at }}</p>
					</div>
					<Badge theme="green">{{ res.final_marks }} / {{ res.max_marks }}</Badge>
				</div>
				<div class="text-xs text-slate-600 flex gap-4">
					<span>{{ __('Auto:') }} {{ res.automatic_marks }}</span>
					<span>{{ __('Manual:') }} {{ res.manual_marks ?? 0 }}</span>
					<span>{{ __('Tests:') }} {{ res.passed_test_cases }}/{{ res.total_test_cases }}</span>
				</div>
				<div v-if="res.teacher_comments" class="text-xs bg-slate-50 border rounded p-2 text-slate-700">
					<span class="font-medium">{{ __('Teacher Feedback:') }}</span> {{ res.teacher_comments }}
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Badge, call } from 'frappe-ui'

const props = defineProps<{
	course?: string
}>()

const rows = ref<Record<string, any>[]>([])
const publishedResults = computed(() => rows.value.filter((r) => r.published))

onMounted(async () => {
	rows.value = await call('lms.elab.api.get_my_submissions', {
		course: props.course || null,
	})
})
</script>
