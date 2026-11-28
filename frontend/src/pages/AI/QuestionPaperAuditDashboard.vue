<template>
	<div class="flex-1 flex flex-col min-h-0 bg-surface-base overflow-y-auto">
		<PageHeader :breadcrumbs="[{ label: __('Administration') }, { label: __('Question Paper Audit Dashboard') }]">
			<template #actions>
				<Button variant="outline" size="sm" :loading="loading" @click="loadAuditData">
					<template #prefix><span class="lucide-refresh-cw size-3.5"></span></template>
					{{ __('Refresh') }}
				</Button>
			</template>
		</PageHeader>

		<div v-if="accessDenied" class="max-w-xl mx-auto p-8 mt-10 rounded-xl border border-rose-200 bg-rose-50 text-center space-y-2">
			<span class="lucide-shield-alert size-8 text-rose-600 mx-auto block"></span>
			<h2 class="text-base font-bold text-rose-900">{{ __('Administrator / Principal Access Required') }}</h2>
			<p class="text-xs text-rose-700">
				{{ __('Only Principals or System Managers can inspect Question Paper security audit logs.') }}
			</p>
		</div>

		<div v-else class="max-w-7xl mx-auto w-full p-4 md:p-6 space-y-6">
			<!-- KPI Summary Cards -->
			<div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs">
					<div class="text-xs text-ink-gray-6">{{ __('Papers Generated') }}</div>
					<div class="text-2xl font-bold text-violet-700 mt-1">{{ summary.total_generated || 0 }}</div>
				</div>
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs">
					<div class="text-xs text-ink-gray-6">{{ __('Total Downloads') }}</div>
					<div class="text-2xl font-bold text-emerald-700 mt-1">{{ summary.total_downloads || 0 }}</div>
				</div>
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs">
					<div class="text-xs text-ink-gray-6">{{ __('Previews') }}</div>
					<div class="text-2xl font-bold text-blue-700 mt-1">{{ summary.total_previews || 0 }}</div>
				</div>
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs">
					<div class="text-xs text-ink-gray-6">{{ __('Modified / Regen') }}</div>
					<div class="text-2xl font-bold text-amber-700 mt-1">{{ (summary.total_modified || 0) + (summary.total_regenerated || 0) }}</div>
				</div>
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs">
					<div class="text-xs text-ink-gray-6">{{ __('Deleted / Archived') }}</div>
					<div class="text-2xl font-bold text-slate-700 mt-1">{{ summary.total_deleted_archived || 0 }}</div>
				</div>
				<div class="rounded-xl border bg-rose-50/70 border-rose-200 p-4 shadow-xs">
					<div class="text-xs text-rose-800 font-medium">{{ __('Unauthorized Attempts') }}</div>
					<div class="text-2xl font-bold text-rose-700 mt-1">{{ summary.unauthorized_attempts || 0 }}</div>
				</div>
			</div>

			<!-- Filters -->
			<div class="rounded-xl border bg-surface-white p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 md:grid-cols-6 gap-3">
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('From Date') }}</label>
					<input type="date" v-model="filters.from_date" class="w-full rounded-md border px-2.5 py-1.5 text-xs" />
				</div>
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('To Date') }}</label>
					<input type="date" v-model="filters.to_date" class="w-full rounded-md border px-2.5 py-1.5 text-xs" />
				</div>
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('User') }}</label>
					<input type="text" v-model="filters.user" placeholder="email or user..." class="w-full rounded-md border px-2.5 py-1.5 text-xs" />
				</div>
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Course') }}</label>
					<input type="text" v-model="filters.course" placeholder="Course ID..." class="w-full rounded-md border px-2.5 py-1.5 text-xs" />
				</div>
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Examination') }}</label>
					<input type="text" v-model="filters.examination" placeholder="Midterm, Final..." class="w-full rounded-md border px-2.5 py-1.5 text-xs" />
				</div>
				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Activity Type') }}</label>
					<select v-model="filters.action" class="w-full rounded-md border bg-white px-2.5 py-1.5 text-xs">
						<option value="All">{{ __('All Activities') }}</option>
						<option value="Generated">{{ __('Generated') }}</option>
						<option value="Previewed">{{ __('Previewed') }}</option>
						<option value="Downloaded">{{ __('Downloaded') }}</option>
						<option value="Regenerated">{{ __('Regenerated') }}</option>
						<option value="Modified">{{ __('Modified') }}</option>
						<option value="Deleted">{{ __('Deleted') }}</option>
						<option value="Archived">{{ __('Archived') }}</option>
						<option value="Unauthorized Access Attempted">{{ __('Unauthorized Access Attempted') }}</option>
					</select>
				</div>
				<div class="sm:col-span-2 md:col-span-6 flex justify-end gap-2">
					<Button variant="ghost" size="sm" @click="resetFilters">{{ __('Reset') }}</Button>
					<Button variant="solid" theme="violet" size="sm" @click="loadAuditData">{{ __('Apply Filters') }}</Button>
				</div>
			</div>

			<!-- Analytics Breakdown: User Downloads + Date Activity + Paper Access -->
			<div class="grid grid-cols-1 lg:grid-cols-3 gap-4">
				<!-- User-wise Download History -->
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs space-y-3">
					<h3 class="text-sm font-bold text-ink-gray-9">{{ __('User-wise Download History') }}</h3>
					<div v-if="!userDownloadHistory.length" class="text-xs text-ink-gray-5 py-4 text-center">{{ __('No downloads recorded.') }}</div>
					<div v-else class="space-y-2 max-h-60 overflow-y-auto text-xs">
						<div v-for="u in userDownloadHistory" :key="u.user" class="flex items-center justify-between border-b pb-1.5">
							<div class="min-w-0">
								<div class="font-semibold text-ink-gray-8 truncate">{{ u.user }}</div>
								<div class="text-[11px] text-ink-gray-5">{{ u.user_role }} &bull; {{ u.last_download }}</div>
							</div>
							<Badge theme="green" variant="subtle">{{ u.downloads }} {{ __('DL') }}</Badge>
						</div>
					</div>
				</div>

				<!-- Date-wise Activity -->
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs space-y-3">
					<h3 class="text-sm font-bold text-ink-gray-9">{{ __('Date-wise Activity') }}</h3>
					<div v-if="!dateActivity.length" class="text-xs text-ink-gray-5 py-4 text-center">{{ __('No activity recorded.') }}</div>
					<div v-else class="space-y-2 max-h-60 overflow-y-auto text-xs">
						<div v-for="d in dateActivity" :key="d.date" class="flex items-center justify-between border-b pb-1.5">
							<span class="font-semibold text-ink-gray-8">{{ d.date }}</span>
							<div class="flex items-center gap-1.5">
								<Badge theme="blue" variant="subtle">{{ d.downloads }} DL</Badge>
								<Badge theme="gray" variant="subtle">{{ d.previews }} Views</Badge>
								<Badge v-if="d.unauthorized" theme="red" variant="subtle">{{ d.unauthorized }} Blocked</Badge>
							</div>
						</div>
					</div>
				</div>

				<!-- Question Paper-wise Access History -->
				<div class="rounded-xl border bg-surface-white p-4 shadow-xs space-y-3">
					<h3 class="text-sm font-bold text-ink-gray-9">{{ __('Question Paper-wise Access') }}</h3>
					<div v-if="!paperAccessHistory.length" class="text-xs text-ink-gray-5 py-4 text-center">{{ __('No paper access recorded.') }}</div>
					<div v-else class="space-y-2 max-h-60 overflow-y-auto text-xs">
						<div v-for="p in paperAccessHistory" :key="p.question_paper" class="flex items-center justify-between border-b pb-1.5 gap-2">
							<div class="min-w-0">
								<div class="font-semibold text-ink-gray-8 truncate">{{ p.question_paper_title || p.question_paper }}</div>
								<div class="text-[11px] text-ink-gray-5">{{ p.question_paper }} &bull; v{{ p.latest_version }}</div>
							</div>
							<div class="flex items-center gap-1 shrink-0">
								<Badge theme="green" variant="subtle">{{ p.downloads }} DL</Badge>
								<Badge v-if="p.unauthorized" theme="red" variant="subtle">{{ p.unauthorized }} !</Badge>
							</div>
						</div>
					</div>
				</div>
			</div>

			<!-- Unauthorized / Suspicious Attempts Alert Panel -->
			<div v-if="unauthorizedLogs.length" class="rounded-xl border border-rose-200 bg-rose-50/50 p-4 space-y-2">
				<h3 class="text-sm font-bold text-rose-900 flex items-center gap-2">
					<span class="lucide-alert-triangle size-4 text-rose-600"></span>
					{{ __('Suspicious / Unauthorized Access Attempts') }} ({{ unauthorizedLogs.length }})
				</h3>
				<div class="space-y-1.5 max-h-48 overflow-y-auto text-xs">
					<div v-for="u in unauthorizedLogs" :key="u.name" class="bg-white rounded border border-rose-100 p-2 flex flex-wrap items-center justify-between gap-2">
						<div>
							<span class="font-bold text-rose-800">{{ u.user }}</span>
							<span class="text-ink-gray-5 mx-1">({{ u.user_role }})</span>
							<span>&rarr; {{ u.question_paper || 'N/A' }} ({{ u.document_type }})</span>
							<div class="text-[11px] text-rose-700">{{ u.details }}</div>
						</div>
						<div class="text-[11px] text-ink-gray-5 text-right">
							<div>{{ u.timestamp }}</div>
							<div v-if="u.ip_address">IP: {{ u.ip_address }}</div>
						</div>
					</div>
				</div>
			</div>

			<!-- Full Immutable Audit Log Table -->
			<div class="rounded-xl border bg-surface-white shadow-xs overflow-hidden">
				<div class="px-4 py-3 border-b flex items-center justify-between">
					<h3 class="text-sm font-bold text-ink-gray-9">{{ __('Immutable Audit Trail Logs') }}</h3>
					<span class="text-xs text-ink-gray-5">{{ totalCount }} {{ __('records') }}</span>
				</div>
				<div class="overflow-x-auto">
					<table class="w-full text-xs text-left">
						<thead class="bg-surface-gray-2 text-ink-gray-7 uppercase text-[11px]">
							<tr>
								<th class="px-3 py-2">{{ __('Timestamp') }}</th>
								<th class="px-3 py-2">{{ __('User') }}</th>
								<th class="px-3 py-2">{{ __('Role') }}</th>
								<th class="px-3 py-2">{{ __('Action') }}</th>
								<th class="px-3 py-2">{{ __('Paper / Doc') }}</th>
								<th class="px-3 py-2">{{ __('Exam / Course') }}</th>
								<th class="px-3 py-2">{{ __('Ver') }}</th>
								<th class="px-3 py-2">{{ __('IP') }}</th>
								<th class="px-3 py-2">{{ __('Status') }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-if="!logs.length">
								<td colspan="9" class="px-4 py-8 text-center text-ink-gray-5">{{ __('No audit logs match the selected filters.') }}</td>
							</tr>
							<tr v-for="log in logs" :key="log.name" class="border-t hover:bg-gray-50">
								<td class="px-3 py-2 whitespace-nowrap text-ink-gray-6">{{ log.timestamp }}</td>
								<td class="px-3 py-2 font-medium text-ink-gray-9">{{ log.user }}</td>
								<td class="px-3 py-2 text-ink-gray-6">{{ log.user_role }}</td>
								<td class="px-3 py-2">
									<Badge :theme="log.action === 'Unauthorized Access Attempted' ? 'red' : (log.action === 'Downloaded' ? 'green' : 'blue')" variant="subtle" size="sm">
										{{ log.action }}
									</Badge>
								</td>
								<td class="px-3 py-2">
									<div class="font-medium">{{ log.question_paper || '-' }}</div>
									<div class="text-[10px] text-ink-gray-5">{{ log.document_type }}</div>
								</td>
								<td class="px-3 py-2">
									<div>{{ log.examination_reference || '-' }}</div>
									<div class="text-[10px] text-ink-gray-5">{{ log.course || log.subject }}</div>
								</td>
								<td class="px-3 py-2">v{{ log.document_version || 1 }}</td>
								<td class="px-3 py-2 text-ink-gray-5">{{ log.ip_address || '-' }}</td>
								<td class="px-3 py-2">
									<Badge :theme="log.status === 'Success' ? 'green' : 'red'" variant="subtle" size="sm">
										{{ log.status }}
									</Badge>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import { Button, Badge, call, toast } from 'frappe-ui'

const loading = ref(false)
const accessDenied = ref(false)
const summary = ref({})
const userDownloadHistory = ref([])
const dateActivity = ref([])
const paperAccessHistory = ref([])
const unauthorizedLogs = ref([])
const logs = ref([])
const totalCount = ref(0)

const filters = reactive({
	from_date: '',
	to_date: '',
	user: '',
	course: '',
	examination: '',
	action: 'All',
})

onMounted(() => {
	loadAuditData()
})

function resetFilters() {
	filters.from_date = ''
	filters.to_date = ''
	filters.user = ''
	filters.course = ''
	filters.examination = ''
	filters.action = 'All'
	loadAuditData()
}

async function loadAuditData() {
	loading.value = true
	accessDenied.value = false
	try {
		const res = await call('lms.lms.ai.ai_assessment_api.api_get_paper_audit_dashboard', {
			from_date: filters.from_date || undefined,
			to_date: filters.to_date || undefined,
			user: filters.user || undefined,
			course: filters.course || undefined,
			examination: filters.examination || undefined,
			action: filters.action !== 'All' ? filters.action : undefined,
		})
		if (res) {
			summary.value = res.summary || {}
			userDownloadHistory.value = res.user_download_history || []
			dateActivity.value = res.date_activity || []
			paperAccessHistory.value = res.paper_access_history || []
			unauthorizedLogs.value = res.unauthorized_logs || []
			logs.value = res.logs || []
			totalCount.value = res.total_count || 0
		}
	} catch (e) {
		if (String(e?.exc_type || e?.message || '').includes('Permission')) {
			accessDenied.value = true
		} else {
			toast.error(e.message || __('Failed to load Question Paper Audit Dashboard.'))
		}
	} finally {
		loading.value = false
	}
}
</script>
