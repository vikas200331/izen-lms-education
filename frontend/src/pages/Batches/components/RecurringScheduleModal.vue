<template>
	<Dialog v-model="open" :options="{ title: __('Recurring Live Class Schedule'), size: '2xl' }">
		<template #body-content>
			<div class="space-y-4 text-sm">
				<div class="grid grid-cols-1 md:grid-cols-2 gap-3">
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Schedule Title') }} *</label>
						<input v-model="form.title" type="text" class="w-full rounded-lg border px-3 py-1.5 text-sm" placeholder="e.g. Python Cohort Live Session" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Instructor') }} *</label>
						<input v-model="form.instructor" type="text" class="w-full rounded-lg border px-3 py-1.5 text-sm" placeholder="instructor@example.com" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Course (Optional)') }}</label>
						<input v-model="form.course" type="text" class="w-full rounded-lg border px-3 py-1.5 text-sm" placeholder="Course ID" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Recurrence Type') }} *</label>
						<select v-model="form.recurrence_type" class="w-full rounded-lg border px-3 py-1.5 text-sm bg-white">
							<option value="Daily">{{ __('Daily') }}</option>
							<option value="Weekly">{{ __('Weekly') }}</option>
							<option value="Monthly">{{ __('Monthly') }}</option>
							<option value="Custom Weekdays">{{ __('Custom Weekdays') }}</option>
						</select>
					</div>
				</div>

				<div v-if="form.recurrence_type === 'Custom Weekdays'" class="space-y-1">
					<label class="block text-xs font-medium text-ink-gray-7">{{ __('Select Weekdays') }}</label>
					<div class="flex flex-wrap gap-2">
						<button
							v-for="d in weekdayOptions"
							:key="d"
							type="button"
							@click="toggleWeekday(d)"
							class="px-2.5 py-1 rounded-md text-xs font-medium border transition-colors"
							:style="
								selectedWeekdays.includes(d)
									? { backgroundColor: 'var(--iz-primary)', color: 'var(--iz-primary-text)', borderColor: 'var(--iz-primary)' }
									: { backgroundColor: 'var(--iz-surface-main)', color: 'var(--iz-text-primary)', borderColor: 'var(--iz-border)' }
							"
						>
							{{ d }}
						</button>
					</div>
				</div>

				<div class="grid grid-cols-2 md:grid-cols-4 gap-3">
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Start Date') }} *</label>
						<input v-model="form.start_date" type="date" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('End Date') }} *</label>
						<input v-model="form.end_date" type="date" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Start Time') }} *</label>
						<input v-model="form.start_time" type="time" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('End Time') }} *</label>
						<input v-model="form.end_time" type="time" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
				</div>

				<div class="grid grid-cols-1 md:grid-cols-2 gap-3">
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Timezone') }}</label>
						<input v-model="form.timezone" type="text" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
					<div>
						<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Max Recurrence Period (Days)') }}</label>
						<input v-model.number="form.max_recurrence_days" type="number" min="1" max="365" class="w-full rounded-lg border px-3 py-1.5 text-sm" />
					</div>
				</div>

				<div>
					<label class="block text-xs font-medium text-ink-gray-7 mb-1">{{ __('Holiday Exclusions (YYYY-MM-DD, comma separated)') }}</label>
					<input v-model="form.holiday_exclusions" type="text" class="w-full rounded-lg border px-3 py-1.5 text-sm" placeholder="2026-12-25, 2027-01-01" />
				</div>

				<div v-if="errorMsg" class="rounded-lg bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-700">
					{{ errorMsg }}
				</div>

				<!-- Preview Panel -->
				<div v-if="preview" class="rounded-xl border border-[#E5E7EB] bg-[#F8F9FA] p-4 space-y-2">
					<div class="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-[#111111]">
						<span>{{ __('Schedule Preview') }}: {{ preview.total_occurrences }} {{ __('sessions') }} ({{ preview.duration_minutes }} {{ __('min each') }})</span>
						<span v-if="preview.uses_background_job" class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
							{{ __('Background Job Mode') }}
						</span>
					</div>
					<div v-if="preview.conflicts?.length" class="rounded-lg bg-red-50 border border-red-200 p-2 text-xs text-red-700">
						{{ __('Instructor Conflict Detected:') }} {{ preview.conflicts[0].date }} {{ preview.conflicts[0].time }} ({{ preview.conflicts[0].title }})
					</div>
					<div v-if="preview.excluded_holidays?.length" class="text-xs text-ink-gray-6">
						{{ __('Excluded Holidays:') }} {{ preview.excluded_holidays.join(', ') }}
					</div>
					<div class="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto pt-1">
						<span
							v-for="(d, i) in preview.occurrences"
							:key="d"
							class="px-2 py-0.5 rounded bg-white border text-[11px] font-mono"
						>
							#{{ i + 1 }} {{ d }}
						</span>
					</div>
				</div>
			</div>
		</template>
		<template #actions>
			<div class="flex items-center justify-end gap-2">
				<Button variant="outline" :loading="previewing" @click="runPreview">
					{{ __('Preview Schedule') }}
				</Button>
				<Button variant="solid" :loading="submitting" @click="confirmGenerate">
					{{ __('Generate Sessions') }}
				</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { Button, Dialog, call } from 'frappe-ui'

const props = defineProps({
	modelValue: { type: Boolean, default: false },
	batch: { type: String, required: true },
	defaultInstructor: { type: String, default: '' },
	defaultCourse: { type: String, default: '' },
})

const emit = defineEmits(['update:modelValue', 'generated'])

const open = ref(props.modelValue)
watch(() => props.modelValue, (v) => (open.value = v))
watch(open, (v) => emit('update:modelValue', v))

const weekdayOptions = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const selectedWeekdays = ref(['Mon', 'Wed', 'Fri'])

const form = ref({
	title: '',
	instructor: props.defaultInstructor || '',
	course: props.defaultCourse || '',
	recurrence_type: 'Weekly',
	start_date: '',
	end_date: '',
	start_time: '10:00',
	end_time: '11:00',
	timezone: 'Asia/Kolkata',
	max_recurrence_days: 180,
	holiday_exclusions: '',
})

const preview = ref(null)
const previewing = ref(false)
const submitting = ref(false)
const errorMsg = ref('')

function toggleWeekday(d) {
	const idx = selectedWeekdays.value.indexOf(d)
	if (idx >= 0) selectedWeekdays.value.splice(idx, 1)
	else selectedWeekdays.value.push(d)
}

async function runPreview() {
	errorMsg.value = ''
	previewing.value = true
	try {
		preview.value = await call(
			'lms.lms.doctype.lms_recurring_live_class_schedule.lms_recurring_live_class_schedule.preview_recurring_schedule',
			{
				batch: props.batch,
				instructor: form.value.instructor,
				recurrence_type: form.value.recurrence_type,
				start_date: form.value.start_date,
				end_date: form.value.end_date,
				start_time: form.value.start_time,
				end_time: form.value.end_time,
				weekdays: selectedWeekdays.value.join(','),
				holiday_exclusions: form.value.holiday_exclusions,
				max_recurrence_days: form.value.max_recurrence_days,
			}
		)
	} catch (e) {
		errorMsg.value = e.messages?.join(', ') || e.message || 'Preview failed'
	} finally {
		previewing.value = false
	}
}

async function confirmGenerate() {
	errorMsg.value = ''
	submitting.value = true
	try {
		const res = await call(
			'lms.lms.doctype.lms_recurring_live_class_schedule.lms_recurring_live_class_schedule.create_and_generate_schedule',
			{
				title: form.value.title,
				batch: props.batch,
				course: form.value.course || undefined,
				instructor: form.value.instructor,
				recurrence_type: form.value.recurrence_type,
				start_date: form.value.start_date,
				end_date: form.value.end_date,
				start_time: form.value.start_time,
				end_time: form.value.end_time,
				weekdays: selectedWeekdays.value.join(','),
				timezone: form.value.timezone,
				holiday_exclusions: form.value.holiday_exclusions,
				max_recurrence_days: form.value.max_recurrence_days,
			}
		)
		emit('generated', res)
		open.value = false
	} catch (e) {
		errorMsg.value = e.messages?.join(', ') || e.message || 'Generation failed'
	} finally {
		submitting.value = false
	}
}
</script>
