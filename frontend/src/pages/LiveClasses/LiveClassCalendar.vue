<template>
	<div class="p-5 sm:p-6 max-w-7xl mx-auto space-y-5">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h1 class="text-xl font-bold" style="color: var(--iz-text-primary)">{{ __('Live Class Schedule & Calendar') }}</h1>
				<p class="text-xs mt-0.5" style="color: var(--iz-text-secondary)">{{ __('Daily, weekly, and monthly view of upcoming, completed, and rescheduled sessions.') }}</p>
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<div
					class="flex rounded-full border p-0.5 text-xs"
					style="background-color: var(--iz-surface-secondary); border-color: var(--iz-border)"
				>
					<button
						v-for="v in ['day', 'week', 'month']"
						:key="v"
						type="button"
						@click="viewMode = v; loadCalendar()"
						class="px-3 py-1 rounded-full font-medium capitalize transition-colors"
						:style="
							viewMode === v
								? { backgroundColor: 'var(--iz-primary)', color: 'var(--iz-primary-text)' }
								: { color: 'var(--iz-text-secondary)' }
						"
					>
						{{ __(v) }}
					</button>
				</div>
				<select
					v-model="statusFilter"
					@change="loadCalendar()"
					class="iz-input !w-auto !rounded-full !px-3 !py-1.5 !text-xs font-medium"
				>
					<option value="">{{ __('All Sessions') }}</option>
					<option value="Upcoming">{{ __('Upcoming') }}</option>
					<option value="Completed">{{ __('Completed') }}</option>
					<option value="Cancelled">{{ __('Cancelled') }}</option>
					<option value="Rescheduled">{{ __('Rescheduled') }}</option>
				</select>
			</div>
		</div>

		<div v-if="loading" class="text-sm py-8 text-center" style="color: var(--iz-text-secondary)">{{ __('Loading schedule...') }}</div>

		<div v-else-if="!sessions.length" class="iz-card p-10 text-center text-sm" style="color: var(--iz-text-secondary)">
			{{ __('No live classes found for the selected view.') }}
		</div>

		<div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
			<div
				v-for="s in sessions"
				:key="s.name"
				class="iz-card p-4 flex flex-col justify-between gap-3"
			>
				<div class="space-y-1.5">
					<div class="flex items-center justify-between gap-2">
						<span class="text-sm font-semibold truncate" style="color: var(--iz-text-primary)">{{ s.title }}</span>
						<span
							class="iz-badge shrink-0"
							:class="statusClass(s.status)"
						>
							{{ s.status || 'Scheduled' }}
						</span>
					</div>
					<div class="text-xs space-y-1" style="color: var(--iz-text-secondary)">
						<div v-if="s.course">{{ __('Course:') }} {{ s.course }}</div>
						<div>{{ __('Batch:') }} {{ s.batch_name }}</div>
						<div>{{ __('Instructor:') }} {{ s.host }}</div>
						<div>{{ s.date }} · {{ s.time }} ({{ s.duration }}m {{ s.timezone }})</div>
					</div>
					<div
						v-if="s.recurrence_group"
						class="iz-badge iz-badge-neutral !text-[11px]"
					>
						{{ __('Recurring') }} #{{ s.occurrence_index || 1 }}
					</div>
				</div>

				<div class="flex flex-wrap items-center gap-2 pt-2 border-t" style="border-color: var(--iz-border)">
					<a
						v-if="s.start_url && s.status !== 'Cancelled'"
						:href="s.start_url"
						target="_blank"
						rel="noopener noreferrer"
						class="iz-btn-primary !px-3 !py-1 !rounded-full !text-xs"
					>
						{{ __('Start') }}
					</a>
					<a
						v-if="s.join_url && s.status !== 'Cancelled'"
						:href="s.join_url"
						target="_blank"
						rel="noopener noreferrer"
						class="iz-btn-secondary !px-3 !py-1 !rounded-full !text-xs"
					>
						{{ __('Join') }}
					</a>
					<button
						v-if="canManage && s.status !== 'Completed' && s.status !== 'Cancelled'"
						type="button"
						@click="cancelOne(s)"
						class="iz-badge iz-badge-danger !px-3 !py-1 cursor-pointer ml-auto"
					>
						{{ __('Cancel') }}
					</button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, onMounted, ref, inject } from 'vue'
import { call } from 'frappe-ui'

const user = inject('$user')
const viewMode = ref('month')
const statusFilter = ref('')
const sessions = ref([])
const loading = ref(false)

const canManage = computed(() =>
	Boolean(user?.data?.is_moderator || user?.data?.is_instructor || user?.data?.is_evaluator)
)

function statusClass(st) {
	if (st === 'Cancelled') return 'iz-badge-danger'
	if (st === 'Completed') return 'iz-badge-success'
	if (st === 'Rescheduled') return 'iz-badge-warning'
	return 'iz-badge-primary'
}

async function loadCalendar() {
	loading.value = true
	try {
		const res = await call(
			'lms.lms.doctype.lms_recurring_live_class_schedule.lms_recurring_live_class_schedule.get_live_class_calendar',
			{
				view: viewMode.value,
				status_filter: statusFilter.value || undefined,
			}
		)
		sessions.value = res?.sessions || []
	} finally {
		loading.value = false
	}
}

async function cancelOne(session) {
	await call(
		'lms.lms.doctype.lms_recurring_live_class_schedule.lms_recurring_live_class_schedule.cancel_recurring_session',
		{ live_class: session.name, scope: 'one', reason: 'Cancelled from calendar' }
	)
	await loadCalendar()
}

onMounted(loadCalendar)
</script>
