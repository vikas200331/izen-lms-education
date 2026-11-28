import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ContactUsEmail from '@/components/ContactUsEmail.vue'
import SupportTickets from '@/pages/Support/SupportTickets.vue'

const { callMock, toastMock, pushMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	toastMock: { success: vi.fn(), error: vi.fn() },
	pushMock: vi.fn(),
}))

vi.mock('frappe-ui', () => ({
	call: callMock,
	toast: toastMock,
	Button: {
		props: ['loading', 'variant', 'theme', 'size'],
		emits: ['click'],
		template: `<button type="button" @click="$emit('click')"><slot name="prefix" /><slot /></button>`,
	},
	Badge: {
		props: ['theme', 'size', 'variant'],
		template: `<span><slot /></span>`,
	},
	Dialog: {
		props: ['open', 'title', 'size'],
		template: `<div v-if="open"><slot /><slot name="actions" :close="() => {}" /></div>`,
	},
	FormControl: {
		props: ['modelValue', 'label', 'type', 'required'],
		emits: ['update:modelValue'],
		template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
	},
}))

vi.mock('vue-router', () => ({
	useRouter: () => ({ push: pushMock }),
}))

vi.mock('@/components/Form/labeling', () => ({
	InputLabel: { props: ['label'], template: `<label>{{ label }}</label>` },
}))

vi.mock('@/components/RichTextEditor.vue', () => ({
	default: {
		emits: ['change'],
		template: `<textarea @input="$emit('change', $event.target.value)"></textarea>`,
	},
}))

vi.mock('@/components/Layouts/PageHeader.vue', () => ({
	default: {
		props: ['breadcrumbs'],
		template: `<div><slot name="actions" /></div>`,
	},
}))

describe('Support Management Frontend', () => {
	beforeEach(() => {
		callMock.mockReset()
		toastMock.success.mockReset()
		toastMock.error.mockReset()
		pushMock.mockReset()
		;(globalThis as any).__ = (s: string) => s
	})

	it('submits categorized ticket from ContactUsEmail.vue and displays ticket number', async () => {
		callMock.mockResolvedValueOnce({
			status: 'success',
			ticket_number: 'TKT-2026-00042',
			support_category: 'iZensphere Technical Support',
			assigned_team: 'iZensphere Technical Support',
		})

		const wrapper = mount(ContactUsEmail, {
			props: { modelValue: true },
			global: { mocks: { __: (s: string) => s } },
		})
		await flushPromises()

		const techBtn = wrapper.findAll('button').find((b) => b.text().includes('iZensphere Technical Support'))
		await techBtn!.trigger('click')
		await wrapper.find('input[type="text"], input:not([type])').setValue('Ollama model timeout')
		await wrapper.find('textarea').setValue('Timed out generating paper.')

		const submitBtn = wrapper.findAll('button').find((b) => b.text().includes('Submit Support Ticket'))
		await submitBtn!.trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.support.api_create_support_ticket',
			expect.objectContaining({
				support_category: 'iZensphere Technical Support',
				subject: 'Ollama model timeout',
			})
		)
		expect(wrapper.text()).toContain('TKT-2026-00042')
	})

	it('loads and displays support tickets in SupportTickets.vue', async () => {
		callMock.mockResolvedValueOnce({
			tickets: [
				{
					name: 'TKT-2026-00001',
					ticket_number: 'TKT-2026-00001',
					subject: 'Exam locked',
					support_category: 'Institution Support',
					issue_type: 'Examination Issue',
					priority: 'High',
					status: 'Open',
				},
			],
			total: 1,
			role_flags: { is_student_only: false, is_institution_admin: true },
		})

		const wrapper = mount(SupportTickets, {
			global: { mocks: { __: (s: string) => s } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain('TKT-2026-00001')
		expect(wrapper.text()).toContain('Exam locked')
		expect(wrapper.text()).toContain('Institution Support')
	})
})
