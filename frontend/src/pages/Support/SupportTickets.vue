<template>
	<div class="flex-1 flex flex-col min-h-0 bg-surface-base overflow-y-auto">
		<PageHeader :breadcrumbs="[{ label: __('Support & Helpdesk') }]">
			<template #actions>
				<Button variant="solid" theme="violet" size="sm" @click="showContactModal = true">
					<template #prefix><span class="lucide-plus size-4"></span></template>
					{{ __('New Support Ticket') }}
				</Button>
			</template>
		</PageHeader>

		<div class="max-w-7xl mx-auto w-full p-4 md:p-6 space-y-5">
			<!-- Scope & Status Filters -->
			<div class="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
				<div class="flex items-center gap-2 flex-wrap">
					<button
						v-for="tab in availableTabs"
						:key="tab.id"
						type="button"
						class="px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors"
						:class="scope === tab.id ? 'bg-violet-600 text-white' : 'bg-surface-gray-2 text-ink-gray-7 hover:bg-surface-gray-3'"
						@click="scope = tab.id; loadTickets()"
					>
						{{ __(tab.label) }}
					</button>
				</div>

				<div class="flex items-center gap-2">
					<select v-model="statusFilter" @change="loadTickets" class="rounded-md border px-2.5 py-1.5 text-xs bg-surface-base">
						<option value="All">{{ __('All Statuses') }}</option>
						<option value="Open">{{ __('Open') }}</option>
						<option value="In Progress">{{ __('In Progress') }}</option>
						<option value="Resolved">{{ __('Resolved') }}</option>
						<option value="Closed">{{ __('Closed') }}</option>
					</select>
					<input
						v-model="searchQuery"
						@keyup.enter="loadTickets"
						type="text"
						:placeholder="__('Search ticket # or subject...')"
						class="rounded-md border px-2.5 py-1.5 text-xs w-48"
					/>
				</div>
			</div>

			<!-- Tickets List -->
			<div v-if="loading" class="text-center py-12 text-xs text-ink-gray-5">
				{{ __('Loading support tickets...') }}
			</div>
			<div v-else-if="!tickets.length" class="rounded-xl border p-12 text-center text-sm text-ink-gray-5 bg-surface-base">
				{{ __('No support tickets found in this queue.') }}
			</div>
			<div v-else class="grid grid-cols-1 lg:grid-cols-3 gap-5">
				<!-- Ticket List Column -->
				<div class="space-y-2.5 lg:col-span-1 max-h-[70vh] overflow-y-auto">
					<button
						v-for="t in tickets"
						:key="t.name"
						type="button"
						class="w-full text-left rounded-xl border p-3.5 transition-all space-y-1.5"
						:class="selectedTicket?.name === t.name ? 'border-violet-600 bg-violet-50/40' : 'bg-surface-base hover:border-outline-gray-3'"
						@click="openTicket(t.name)"
					>
						<div class="flex items-center justify-between gap-2">
							<span class="font-mono text-[11px] font-bold text-violet-700">{{ t.ticket_number }}</span>
							<Badge :theme="statusTheme(t.status)" variant="subtle" size="sm">{{ t.status }}</Badge>
						</div>
						<div class="text-sm font-semibold text-ink-gray-9 line-clamp-1">{{ t.subject }}</div>
						<div class="flex items-center justify-between text-[11px] text-ink-gray-5">
							<span>{{ t.support_category }}</span>
							<span>{{ t.priority }}</span>
						</div>
					</button>
				</div>

				<!-- Selected Ticket Detail Column -->
				<div class="lg:col-span-2 rounded-xl border bg-surface-base p-5 shadow-xs space-y-4">
					<div v-if="!selectedTicket" class="py-16 text-center text-xs text-ink-gray-5">
						{{ __('Select a ticket on the left to view details, comments, and status history.') }}
					</div>

					<template v-else>
						<div class="flex flex-wrap items-start justify-between gap-3 border-b pb-3">
							<div>
								<div class="flex items-center gap-2 flex-wrap">
									<span class="font-mono text-xs font-bold text-violet-700 bg-violet-50 px-2 py-0.5 rounded">{{ selectedTicket.ticket_number }}</span>
									<Badge :theme="selectedTicket.support_category === 'Institution Support' ? 'blue' : 'orange'" variant="subtle">{{ selectedTicket.support_category }}</Badge>
									<Badge :theme="statusTheme(selectedTicket.status)" variant="subtle">{{ selectedTicket.status }}</Badge>
									<Badge v-if="selectedTicket.is_escalated" theme="red" variant="subtle">{{ __('Escalated') }}</Badge>
								</div>
								<h2 class="text-lg font-bold text-ink-gray-9 mt-1.5">{{ selectedTicket.subject }}</h2>
								<div class="text-xs text-ink-gray-5 mt-0.5">
									{{ __('Raised by:') }} <strong>{{ selectedTicket.raised_by }}</strong> &bull;
									{{ __('Issue Type:') }} {{ selectedTicket.issue_type }} &bull;
									{{ __('Assigned:') }} {{ selectedTicket.assigned_to || selectedTicket.assigned_team }}
								</div>
							</div>

							<!-- Status & Escalation Controls (Staff Only) -->
							<div v-if="!roleFlags.is_student_only" class="flex items-center gap-2 flex-wrap">
								<select
									:value="selectedTicket.status"
									@change="updateTicket({ status: $event.target.value })"
									class="rounded-md border px-2 py-1 text-xs bg-surface-base"
								>
									<option value="Open">{{ __('Open') }}</option>
									<option value="In Progress">{{ __('In Progress') }}</option>
									<option value="Resolved">{{ __('Resolved') }}</option>
									<option value="Closed">{{ __('Closed') }}</option>
								</select>

								<Button
									v-if="selectedTicket.support_category === 'Institution Support' && !selectedTicket.is_escalated && (roleFlags.is_institution_admin || roleFlags.is_system_manager)"
									size="sm"
									variant="outline"
									theme="red"
									@click="updateTicket({ escalate_to_technical: true })"
								>
									{{ __('Escalate to Tech Support') }}
								</Button>
							</div>
						</div>

						<!-- Description -->
						<div class="rounded-lg bg-surface-gray-2 p-3 text-sm text-ink-gray-8 prose-sm max-w-none" v-safe-html:basic="selectedTicket.description"></div>
						<div v-if="safeUrl(selectedTicket.attachment)" class="text-xs">
							<a v-external :href="safeUrl(selectedTicket.attachment)" class="text-violet-600 hover:underline font-medium">
								{{ __('View Initial Attachment') }}
							</a>
						</div>

						<!-- Comments Thread -->
						<div class="space-y-3 border-t pt-3">
							<h3 class="text-xs font-bold uppercase tracking-wider text-ink-gray-6">{{ __('Comments & Updates') }}</h3>
							<div v-if="!selectedTicket.comments?.length" class="text-xs text-ink-gray-5">{{ __('No comments yet.') }}</div>
							<div v-else class="space-y-2 max-h-64 overflow-y-auto">
								<div
									v-for="c in selectedTicket.comments"
									:key="c.name"
									class="rounded-lg border p-3 text-xs space-y-1"
									:class="c.is_internal ? 'border-amber-300 bg-amber-50/70' : 'bg-surface-base'"
								>
									<div class="flex items-center justify-between">
										<div class="font-semibold text-ink-gray-9">
											{{ c.comment_by_name || c.comment_by }}
											<Badge v-if="c.is_internal" theme="orange" variant="subtle" size="sm" class="ms-1">{{ __('Internal Note') }}</Badge>
										</div>
										<span class="text-[11px] text-ink-gray-5">{{ c.comment_timestamp }}</span>
									</div>
									<div class="text-ink-gray-8 whitespace-pre-line">{{ c.comment_text }}</div>
								</div>
							</div>

							<!-- Add Comment -->
							<div class="space-y-2 pt-2">
								<textarea
									v-model="newComment"
									rows="2"
									class="w-full rounded-md border p-2 text-xs"
									:placeholder="__('Write a reply or update...')"
								></textarea>
								<div class="flex items-center justify-between">
									<label v-if="selectedTicket.can_view_internal" class="flex items-center gap-1.5 text-xs text-amber-800 cursor-pointer">
										<input type="checkbox" v-model="isInternalNote" class="rounded text-amber-600" />
										<span>{{ __('Internal Technical Note (hidden from students & unauthorized users)') }}</span>
									</label>
									<div v-else></div>
									<Button size="sm" variant="solid" theme="violet" @click="postComment">{{ __('Send Comment') }}</Button>
								</div>
							</div>
						</div>

						<!-- Assignment History -->
						<div v-if="selectedTicket.assignment_history?.length" class="border-t pt-3 space-y-2">
							<h3 class="text-xs font-bold uppercase tracking-wider text-ink-gray-6">{{ __('Assignment & Escalation History') }}</h3>
							<div class="space-y-1 text-[11px] text-ink-gray-6">
								<div v-for="h in selectedTicket.assignment_history" :key="h.name" class="flex items-center justify-between">
									<span>{{ h.assigned_team }} ({{ h.assigned_to || '-' }}) — {{ h.remarks }}</span>
									<span>{{ h.assigned_on }}</span>
								</div>
							</div>
						</div>
					</template>
				</div>
			</div>
		</div>

		<ContactUsEmail v-model="showContactModal" />
	</div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import ContactUsEmail from '@/components/ContactUsEmail.vue'
import { Button, Badge, call, toast } from 'frappe-ui'
import { safeUrl } from '@/utils/safeUrl'

const loading = ref(false)
const tickets = ref([])
const selectedTicket = ref(null)
const scope = ref('all')
const statusFilter = ref('All')
const searchQuery = ref('')
const roleFlags = ref({ is_student_only: true })
const newComment = ref('')
const isInternalNote = ref(false)
const showContactModal = ref(false)

const availableTabs = computed(() => {
	const tabs = [
		{ id: 'all', label: 'All Accessible' },
		{ id: 'mine', label: 'My Tickets' },
	]
	if (roleFlags.value.is_institution_admin || roleFlags.value.is_teacher || roleFlags.value.is_system_manager) {
		tabs.push({ id: 'institution', label: 'Institution Support' })
	}
	if (roleFlags.value.is_tech_support || roleFlags.value.is_system_manager) {
		tabs.push({ id: 'technical', label: 'iZensphere Technical Support' })
	}
	return tabs
})

onMounted(() => {
	loadTickets()
})

watch(showContactModal, (val) => {
	if (!val) loadTickets()
})

function statusTheme(status) {
	if (status === 'Open') return 'blue'
	if (status === 'In Progress') return 'orange'
	if (status === 'Resolved') return 'green'
	return 'gray'
}

async function loadTickets() {
	loading.value = true
	try {
		const res = await call('lms.lms.support.api_list_support_tickets', {
			scope: scope.value,
			status: statusFilter.value !== 'All' ? statusFilter.value : undefined,
			search_query: searchQuery.value || undefined,
		})
		if (res) {
			tickets.value = res.tickets || []
			roleFlags.value = res.role_flags || { is_student_only: true }
		}
	} catch (e) {
		toast.error(e.message || __('Failed to load support tickets'))
	} finally {
		loading.value = false
	}
}

async function openTicket(ticketName) {
	try {
		selectedTicket.value = await call('lms.lms.support.api_get_support_ticket', {
			ticket_name: ticketName,
		})
	} catch (e) {
		toast.error(e.message || __('Failed to load ticket details'))
	}
}

async function postComment() {
	if (!selectedTicket.value || !newComment.value.trim()) return
	try {
		selectedTicket.value = await call('lms.lms.support.api_add_ticket_comment', {
			ticket_name: selectedTicket.value.name,
			comment_text: newComment.value,
			is_internal: isInternalNote.value ? 1 : 0,
		})
		newComment.value = ''
		isInternalNote.value = false
		toast.success(__('Comment added'))
	} catch (e) {
		toast.error(e.message || __('Failed to post comment'))
	}
}

async function updateTicket(updates) {
	if (!selectedTicket.value) return
	try {
		selectedTicket.value = await call('lms.lms.support.api_update_support_ticket', {
			ticket_name: selectedTicket.value.name,
			...updates,
		})
		toast.success(__('Ticket updated'))
		await loadTickets()
	} catch (e) {
		toast.error(e.message || __('Failed to update ticket'))
	}
}
</script>
