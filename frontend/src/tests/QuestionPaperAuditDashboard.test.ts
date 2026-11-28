import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import QuestionPaperAuditDashboard from '@/pages/AI/QuestionPaperAuditDashboard.vue'

const { callMock, toastMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	toastMock: { success: vi.fn(), error: vi.fn() },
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
}))

vi.mock('@/components/Layouts/PageHeader.vue', () => ({
	default: {
		props: ['breadcrumbs'],
		template: `<div><slot name="actions" /></div>`,
	},
}))

describe('QuestionPaperAuditDashboard.vue', () => {
	beforeEach(() => {
		callMock.mockReset()
		toastMock.error.mockReset()
		;(globalThis as any).__ = (s: string) => s
	})

	it('renders summary KPIs, user-wise downloads, date activity, and unauthorized attempts', async () => {
		callMock.mockResolvedValueOnce({
			summary: {
				total_generated: 4,
				total_downloads: 7,
				total_previews: 10,
				total_modified: 2,
				total_regenerated: 1,
				total_deleted_archived: 1,
				unauthorized_attempts: 2,
			},
			user_download_history: [
				{ user: 'principal@example.com', user_role: 'Principal', downloads: 5, last_download: '2026-11-28 10:00:00' },
			],
			date_activity: [
				{ date: '2026-11-28', total: 12, generated: 2, downloads: 5, previews: 4, unauthorized: 1 },
			],
			paper_access_history: [
				{ question_paper: 'QP-2026-00001', question_paper_title: 'Midterm Science', latest_version: 2, downloads: 5, previews: 4, unauthorized: 1 },
			],
			unauthorized_logs: [
				{
					name: 'QPAUD-2026-00010',
					user: 'student@example.com',
					user_role: 'LMS Student',
					question_paper: 'QP-2026-00001',
					document_type: 'answer_key',
					timestamp: '2026-11-28 10:05:00',
					ip_address: '127.0.0.1',
					details: 'Blocked student from answer_key',
				},
			],
			logs: [
				{
					name: 'QPAUD-2026-00011',
					user: 'principal@example.com',
					user_role: 'Principal',
					action: 'Downloaded',
					question_paper: 'QP-2026-00001',
					document_type: 'question_paper',
					examination_reference: 'Midterm',
					course: 'science-10',
					document_version: 2,
					timestamp: '2026-11-28 10:00:00',
					ip_address: '127.0.0.1',
					status: 'Success',
				},
			],
			total_count: 1,
		})

		const wrapper = mount(QuestionPaperAuditDashboard, {
			global: { mocks: { __: (s: string) => s } },
		})
		await flushPromises()

		expect(wrapper.text()).toContain('Papers Generated')
		expect(wrapper.text()).toContain('principal@example.com')
		expect(wrapper.text()).toContain('student@example.com')
		expect(wrapper.text()).toContain('Midterm Science')
		expect(wrapper.text()).toContain('Blocked student from answer_key')
	})
})
