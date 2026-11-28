import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import AIQuestionBank from '@/pages/AI/AIQuestionBank.vue'

const { callMock, toastMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	toastMock: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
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
		props: ['modelValue', 'options'],
		template: `<div v-if="modelValue"><slot name="body-content" /><slot name="actions" /></div>`,
	},
}))

vi.mock('vue-router', () => ({
	useRouter: () => ({ replace: vi.fn() }),
}))

vi.mock('@/components/Layouts/PageHeader.vue', () => ({
	default: {
		props: ['breadcrumbs'],
		template: `<div><slot name="actions" /></div>`,
	},
}))

vi.mock('@/stores/user', () => ({
	usersStore: () => ({
		userResource: { data: { is_instructor: true } },
	}),
}))

describe('AIQuestionBank.vue Quality Validation UI', () => {
	beforeEach(() => {
		callMock.mockReset()
		toastMock.success.mockReset()
		toastMock.error.mockReset()
		;(globalThis as any).__ = (s: string) => s
	})

	it('displays validation status, remarks, and allows teacher manual approval', async () => {
		callMock
			.mockResolvedValueOnce([{ name: 'course-1', title: 'Biology' }]) // loadCourses
			.mockResolvedValueOnce({
				total_count: 1,
				questions: [
					{
						name: 'QTS-2026-00001',
						question: 'Which pigment captures sunlight in chloroplasts?',
						type: 'Choices',
						difficulty: 'Medium',
						marks: 1,
						source: 'Course Content',
						approval_status: 'Draft',
						validation_status: 'Needs Review',
						validation_remarks: '[Ambiguous question] Clarify light reaction context.',
						validation_details: {
							correct_answer_verification: 'Verified',
							detected_ambiguity: true,
							validation_model: 'ollama:llama3.2',
							teacher_approval_status: 'Pending',
						},
						options: ['Chlorophyll', 'Hemoglobin', 'Melanin', 'Insulin'],
						correct_answer: 'Chlorophyll',
						creation: '2026-11-28',
					},
				],
			})
			.mockResolvedValueOnce({ status: 'success', validation_status: 'Manually Approved' }) // approve
			.mockResolvedValueOnce({ total_count: 1, questions: [] }) // reload

		const wrapper = mount(AIQuestionBank, {
			global: { mocks: { __: (s: string) => s } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain('Needs Review')
		expect(wrapper.text()).toContain('Clarify light reaction context.')
		expect(wrapper.text()).toContain('Ambiguity Flagged')

		const approveBtn = wrapper.findAll('button').find((b) => b.text().trim() === 'Approve')
		expect(approveBtn).toBeTruthy()
		await approveBtn!.trigger('click')
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(
			'lms.lms.ai.ai_assessment_api.api_teacher_review_question',
			expect.objectContaining({ question_name: 'QTS-2026-00001', action: 'approve' })
		)
	})
})
