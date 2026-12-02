<template>
	<div class="space-y-6">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h2 class="text-lg font-semibold text-slate-900">{{ __('e-Lab Monitoring & Analytics') }}</h2>
				<p class="text-xs text-slate-500">{{ __('Institution-wide programming lab activity, execution health, and performance metrics.') }}</p>
			</div>
			<div class="flex flex-wrap gap-2 text-xs">
				<input v-model="filters.course" type="text" :placeholder="__('Filter Course')" class="border rounded-md px-2.5 py-1.5" />
				<select v-model="filters.language" class="border rounded-md px-2.5 py-1.5">
					<option value="">{{ __('All Languages') }}</option>
					<option v-for="l in ['Python','Java','C','C++','JavaScript','SQL','PHP']" :key="l" :value="l">{{ l }}</option>
				</select>
				<Button variant="outline" size="sm" @click="loadAnalytics">{{ __('Apply') }}</Button>
			</div>
		</div>

		<!-- KPI Cards -->
		<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
			<div class="bg-white border rounded-xl p-4">
				<div class="text-xs text-slate-500">{{ __('Total Labs') }}</div>
				<div class="text-2xl font-bold text-slate-900 mt-1">{{ summary.total_labs ?? 0 }}</div>
			</div>
			<div class="bg-white border rounded-xl p-4">
				<div class="text-xs text-slate-500">{{ __('Published Experiments') }}</div>
				<div class="text-2xl font-bold text-slate-900 mt-1">{{ summary.published_experiments ?? 0 }} / {{ summary.total_experiments ?? 0 }}</div>
			</div>
			<div class="bg-white border rounded-xl p-4">
				<div class="text-xs text-slate-500">{{ __('Active Students') }}</div>
				<div class="text-2xl font-bold text-slate-900 mt-1">{{ summary.active_students ?? 0 }}</div>
			</div>
			<div class="bg-white border rounded-xl p-4">
				<div class="text-xs text-slate-500">{{ __('Total Submissions') }}</div>
				<div class="text-2xl font-bold text-slate-900 mt-1">{{ summary.total_submissions ?? 0 }}</div>
			</div>
			<div class="bg-white border rounded-xl p-4">
				<div class="text-xs text-slate-500">{{ __('Avg Practical Marks') }}</div>
				<div class="text-2xl font-bold text-emerald-700 mt-1">{{ summary.average_marks ?? 0 }}</div>
			</div>
		</div>

		<!-- Breakdown Tables -->
		<div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
			<div class="bg-white border rounded-xl p-4">
				<h3 class="text-sm font-semibold text-slate-900 mb-3">{{ __('Course-wise Performance') }}</h3>
				<table class="w-full text-xs text-left">
					<thead class="text-slate-500 border-b">
						<tr>
							<th class="py-2">{{ __('Course') }}</th>
							<th class="py-2">{{ __('Submissions') }}</th>
							<th class="py-2">{{ __('Avg Marks') }}</th>
						</tr>
					</thead>
					<tbody class="divide-y">
						<tr v-for="row in data.by_course || []" :key="row.course">
							<td class="py-2 font-medium">{{ row.course }}</td>
							<td class="py-2">{{ row.submissions }}</td>
							<td class="py-2">{{ Number(row.avg_marks || 0).toFixed(2) }}</td>
						</tr>
					</tbody>
				</table>
			</div>

			<div class="bg-white border rounded-xl p-4">
				<h3 class="text-sm font-semibold text-slate-900 mb-3">{{ __('Language-wise Usage') }}</h3>
				<table class="w-full text-xs text-left">
					<thead class="text-slate-500 border-b">
						<tr>
							<th class="py-2">{{ __('Language') }}</th>
							<th class="py-2">{{ __('Submissions') }}</th>
							<th class="py-2">{{ __('Avg Marks') }}</th>
						</tr>
					</thead>
					<tbody class="divide-y">
						<tr v-for="row in data.by_language || []" :key="row.language">
							<td class="py-2 font-medium">{{ row.language }}</td>
							<td class="py-2">{{ row.submissions }}</td>
							<td class="py-2">{{ Number(row.avg_marks || 0).toFixed(2) }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button, call } from 'frappe-ui'

const data = ref<Record<string, any>>({})
const filters = ref({ course: '', language: '' })

const summary = computed(() => data.value.summary || {})

const loadAnalytics = async () => {
	data.value = await call('lms.elab.api.get_lab_analytics', {
		course: filters.value.course || null,
		language: filters.value.language || null,
	})
}

onMounted(loadAnalytics)
</script>
