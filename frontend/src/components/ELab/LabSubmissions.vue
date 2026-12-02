<template>
	<div class="space-y-4">
		<div v-if="loading" class="text-sm text-slate-500 py-8 text-center">
			{{ __('Loading submissions...') }}
		</div>
		<div v-else-if="submissions.length === 0" class="text-sm text-slate-500 py-8 text-center border rounded-xl bg-white">
			{{ __('No submissions found yet.') }}
		</div>
		<div v-else class="bg-white border rounded-xl overflow-hidden">
			<div class="overflow-x-auto">
				<table class="w-full text-left text-xs sm:text-sm">
					<thead class="bg-slate-50 border-b text-slate-600">
						<tr>
							<th class="px-4 py-2.5 font-medium">{{ __('Experiment') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Language') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Attempt') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Execution') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Evaluation') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Marks') }}</th>
							<th class="px-4 py-2.5 font-medium">{{ __('Submitted') }}</th>
						</tr>
					</thead>
					<tbody class="divide-y">
						<tr v-for="sub in submissions" :key="sub.name" class="hover:bg-slate-50">
							<td class="px-4 py-2.5 font-medium text-slate-900">
								{{ sub.experiment_title || sub.experiment }}
							</td>
							<td class="px-4 py-2.5">{{ sub.language }}</td>
							<td class="px-4 py-2.5">#{{ sub.attempt_number }}</td>
							<td class="px-4 py-2.5">
								<Badge :theme="sub.execution_status === 'Completed' ? 'green' : 'red'" size="sm">
									{{ sub.execution_status }}
								</Badge>
							</td>
							<td class="px-4 py-2.5">
								<Badge :theme="sub.published ? 'green' : 'blue'" size="sm">
									{{ sub.evaluation_status }}
								</Badge>
							</td>
							<td class="px-4 py-2.5 font-semibold">
								{{ sub.final_marks }} / {{ sub.max_marks }}
							</td>
							<td class="px-4 py-2.5 text-slate-500">{{ sub.submitted_at }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Badge, call } from 'frappe-ui'

const props = defineProps<{
	course?: string
	lab?: string
}>()

const submissions = ref<Record<string, any>[]>([])
const loading = ref(false)

const load = async () => {
	loading.value = true
	try {
		submissions.value = await call('lms.elab.api.get_my_submissions', {
			course: props.course || null,
			lab: props.lab || null,
		})
	} finally {
		loading.value = false
	}
}

onMounted(load)
</script>
