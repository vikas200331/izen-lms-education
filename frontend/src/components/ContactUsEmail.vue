<template>
	<Dialog v-model:open="show" :title="__('Contact & Support')" size="lg">
		<template #default>
			<div v-if="createdTicket" class="space-y-4 py-2">
				<div class="rounded-xl border border-emerald-200 bg-emerald-50 p-4 space-y-2 text-xs text-emerald-950">
					<div class="flex items-center gap-2 font-bold text-sm text-emerald-800">
						<span class="lucide-check-circle size-5 text-emerald-600"></span>
						{{ __('Support Ticket Created') }}
					</div>
					<div>
						{{ __('Ticket Number:') }}
						<span class="font-mono font-bold text-emerald-900 bg-white px-2 py-0.5 rounded border border-emerald-200">{{ createdTicket.ticket_number }}</span>
					</div>
					<div>{{ __('Support Channel:') }} <strong>{{ createdTicket.support_category }}</strong></div>
					<div>{{ __('Routed To:') }} <strong>{{ createdTicket.assigned_team }}</strong></div>
				</div>
				<div class="flex justify-end gap-2">
					<Button variant="outline" @click="resetAndClose">{{ __('Close') }}</Button>
					<Button variant="solid" theme="violet" @click="goToTickets">{{ __('View My Tickets') }}</Button>
				</div>
			</div>

			<div v-else class="flex flex-col gap-4">
				<!-- Support Category Selection -->
				<div class="space-y-1.5">
					<label class="block text-xs font-semibold text-ink-gray-8">
						{{ __('Support Category') }} *
					</label>
					<div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
						<button
							type="button"
							class="text-left rounded-lg border-2 p-3 transition-all"
							:class="supportCategory === 'Institution Support' ? 'border-violet-600 bg-violet-50/50' : 'border-outline-gray-2 hover:border-outline-gray-3'"
							@click="selectCategory('Institution Support')"
						>
							<div class="font-bold text-ink-gray-9">{{ __('Institution Support') }}</div>
							<div class="text-ink-gray-6 mt-0.5">
								{{ __('Student/teacher queries, courses, exams, enrollments, and academic administration.') }}
							</div>
						</button>
						<button
							type="button"
							class="text-left rounded-lg border-2 p-3 transition-all"
							:class="supportCategory === 'iZensphere Technical Support' ? 'border-amber-600 bg-amber-50/50' : 'border-outline-gray-2 hover:border-outline-gray-3'"
							@click="selectCategory('iZensphere Technical Support')"
						>
							<div class="font-bold text-ink-gray-9">{{ __('iZensphere Technical Support') }}</div>
							<div class="text-ink-gray-6 mt-0.5">
								{{ __('Technical errors, AI provider issues, application bugs, login, server, or integration issues.') }}
							</div>
						</button>
					</div>
				</div>

				<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Issue Type') }} *</label>
						<select v-model="issueType" class="w-full rounded-md border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-sm">
							<option v-for="opt in availableIssueTypes" :key="opt" :value="opt">{{ __(opt) }}</option>
						</select>
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Priority') }}</label>
						<select v-model="priority" class="w-full rounded-md border border-outline-gray-2 bg-surface-white px-3 py-1.5 text-sm">
							<option value="Low">{{ __('Low') }}</option>
							<option value="Medium">{{ __('Medium') }}</option>
							<option value="High">{{ __('High') }}</option>
							<option value="Urgent">{{ __('Urgent') }}</option>
						</select>
					</div>
				</div>

				<FormControl
					v-model="subject"
					:label="__('Subject')"
					type="text"
					:required="true"
				/>

				<div class="space-y-1.5">
					<InputLabel
						:id="messageLabelId"
						:label="__('Message')"
						:required="true"
					/>
					<RichTextEditor
						:fixedMenu="true"
						@change="(val) => (message = val)"
						editorClass="prose-sm py-2 px-2 min-h-[160px] border-outline-gray-2 hover:border-outline-gray-3 rounded-b-md bg-surface-gray-3"
					/>
				</div>

				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Attachment (Optional)') }}</label>
					<input type="file" @change="onFileSelect" class="text-xs text-ink-gray-7" />
					<div v-if="attachmentUrl" class="text-[11px] text-emerald-700 mt-1">{{ __('Attached:') }} {{ attachmentUrl }}</div>
				</div>
			</div>
		</template>
		<template v-if="!createdTicket" #actions="{ close }">
			<div class="pb-5 flex items-center justify-end gap-2">
				<Button variant="ghost" @click="goToTickets">{{ __('My Tickets') }}</Button>
				<Button variant="solid" :loading="submitting" @click="submitSupport(close)">
					{{ __('Submit Support Ticket') }}
				</Button>
			</div>
		</template>
	</Dialog>
</template>
<script setup lang="ts">
import { Button, call, Dialog, FormControl, toast } from 'frappe-ui'
import { computed, ref, useId } from 'vue'
import { useRouter } from 'vue-router'
import { InputLabel } from '@/components/Form/labeling'
import RichTextEditor from '@/components/RichTextEditor.vue'

const messageLabelId = useId()
const router = useRouter()

const show = defineModel<boolean>({ required: true, default: false })
const supportCategory = ref<'Institution Support' | 'iZensphere Technical Support'>('Institution Support')
const issueType = ref('Student Query')
const priority = ref('Medium')
const subject = ref('')
const message = ref('')
const attachmentUrl = ref('')
const submitting = ref(false)
const createdTicket = ref<{ ticket_number: string; support_category: string; assigned_team: string } | null>(null)

const institutionTypes = [
	'Student Query',
	'Teacher Query',
	'Course Issue',
	'Examination Issue',
	'Institution Admin Query',
]
const technicalTypes = [
	'Technical Error',
	'AI Provider Issue',
	'Application Bug',
	'Login & Authentication',
	'Server & Deployment',
	'Integration Issue',
]

const availableIssueTypes = computed(() =>
	supportCategory.value === 'Institution Support' ? institutionTypes : technicalTypes
)

function selectCategory(cat: 'Institution Support' | 'iZensphere Technical Support') {
	supportCategory.value = cat
	issueType.value = cat === 'Institution Support' ? 'Student Query' : 'Technical Error'
}

async function onFileSelect(e: Event) {
	const target = e.target as HTMLInputElement
	const file = target.files?.[0]
	if (!file) return
	const formData = new FormData()
	formData.append('file', file)
	formData.append('is_private', '1')
	try {
		const resp = await fetch('/api/method/upload_file', { method: 'POST', body: formData })
		const data = await resp.json()
		if (data?.message?.file_url) {
			attachmentUrl.value = data.message.file_url
		}
	} catch {
		toast.error(__('Failed to upload attachment'))
	}
}

async function submitSupport(close: Function) {
	if (!subject.value.trim() || !message.value.trim()) {
		toast.error(__('Please enter both Subject and Message.'))
		return
	}
	submitting.value = true
	try {
		const res = await call('lms.lms.support.api_create_support_ticket', {
			subject: subject.value,
			description: message.value,
			support_category: supportCategory.value,
			issue_type: issueType.value,
			priority: priority.value,
			attachment: attachmentUrl.value || undefined,
		})
		if (res?.ticket_number) {
			createdTicket.value = res
			toast.success(__('Support ticket {0} created').format(res.ticket_number))
			subject.value = ''
			message.value = ''
			attachmentUrl.value = ''
		}
	} catch (e: any) {
		toast.error(e?.message || __('Failed to create support ticket'))
		close()
	} finally {
		submitting.value = false
	}
}

function resetAndClose() {
	createdTicket.value = null
	show.value = false
}

function goToTickets() {
	createdTicket.value = null
	show.value = false
	router.push({ name: 'SupportTickets' })
}
</script>
