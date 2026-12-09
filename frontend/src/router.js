import { createRouter, createWebHistory } from 'vue-router'
import { call } from 'frappe-ui'
import { usersStore } from './stores/user'
import { sessionStore } from './stores/session'
import { useSettings } from './stores/settings'
import { getLmsBasePath } from './utils/basePath'
import { routes } from './routes'

// Run the fresh-site-admin persona check at most once per app load.
let personaChecked = false

async function shouldCapturePersona() {
	const captured = await call('frappe.client.get_single_value', {
		doctype: 'LMS Settings',
		field: 'persona_captured',
	})
	if (captured) return false
	const courseCount = await call('frappe.client.get_count', {
		doctype: 'LMS Course',
		filters: {
			title: ['not like', '%A guide to Frappe Learning%'],
		},
	})
	return !courseCount
}

let router = createRouter({
	history: createWebHistory(`/${getLmsBasePath()}`),
	routes,
})

router.beforeEach(async (to, from, next) => {
	const { userResource } = usersStore()
	let { isLoggedIn } = sessionStore()
	const { settings } = useSettings()

	try {
		if (isLoggedIn) {
			await userResource.promise
		}
	} catch (error) {
		isLoggedIn = false
	}

	if (!isLoggedIn) {
		await settings.promise
		if (!settings.data?.allow_guest_access) {
			window.location.href = '/login'
			return
		}
		if (to.name == 'Home') {
			return next({ name: 'Courses' })
		}
	}

	if (isLoggedIn && (to.meta?.requiresAIAdmin || to.meta?.requiresAIStaff)) {
		const u = userResource.data || {}
		const isAIAdmin = Boolean(u.is_system_manager || u.name === 'Administrator')
		const isAIStaff = Boolean(
			isAIAdmin || u.is_moderator || u.is_instructor || u.is_evaluator || u.is_principal
		)
		if (to.meta?.requiresAIAdmin && !isAIAdmin) {
			return next({ name: 'AIStudentPractice' })
		}
		if (to.meta?.requiresAIStaff && !isAIStaff) {
			return next({ name: 'AIStudentPractice' })
		}
	}

	if (
		isLoggedIn &&
		!personaChecked &&
		to.name !== 'PersonaForm' &&
		userResource.data?.is_system_manager &&
		!userResource.data?.developer_mode
	) {
		personaChecked = true
		try {
			if (await shouldCapturePersona()) {
				return next({ name: 'PersonaForm' })
			}
		} catch (_) {
			// Fail open: a transient API error must not block navigation.
		}
	}

	return next()
})

export default router
