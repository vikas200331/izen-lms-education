<template>
	<div class="p-6 max-w-6xl mx-auto space-y-6">
		<div class="flex flex-wrap items-center justify-between gap-3 border-b pb-4">
			<div>
				<h1 class="text-xl font-bold text-ink-gray-9">{{ __('AI & Machine Learning Lab (JupyterHub)') }}</h1>
				<p class="text-xs text-ink-gray-6">{{ __('Launch isolated JupyterLab notebook environments for Data Science, ML, Deep Learning, and NLP.') }}</p>
			</div>
			<Badge :theme="status.jupyterhub_configured ? 'green' : 'orange'" variant="subtle">
				{{ status.jupyterhub_configured ? __('JupyterHub Ready') : __('Pending Configuration') }}
			</Badge>
		</div>

		<div v-if="status.status_message" class="rounded-lg border bg-surface-white p-4 text-xs text-ink-gray-7">
			{{ status.status_message }}
		</div>

		<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
			<div
				v-for="(prof, key) in status.profiles || {}"
				:key="key"
				class="rounded-xl border bg-surface-white p-5 space-y-3 shadow-sm"
			>
				<div class="flex items-center justify-between">
					<h3 class="text-sm font-semibold text-ink-gray-9">{{ key }}</h3>
					<Badge :theme="prof.gpu_required ? 'violet' : 'blue'" variant="subtle">
						{{ prof.gpu_required ? __('GPU Profile') : __('CPU Profile') }}
					</Badge>
				</div>
				<p class="text-xs text-ink-gray-6">{{ prof.label }}</p>
				<div class="text-[11px] text-ink-gray-5">
					{{ __('Resources:') }} {{ prof.cpu_cores }} vCPU · {{ prof.memory_gb }} GB RAM
				</div>
				<div class="flex items-center justify-between pt-2">
					<Button variant="solid" size="sm" :loading="launching === key" @click="launchSession(key)">
						{{ __('Launch JupyterLab') }}
					</Button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { Badge, Button, call, toast } from 'frappe-ui'

const status = ref({})
const launching = ref('')

async function launchSession(profile) {
	launching.value = profile
	try {
		const res = await call('lms.elab.jupyter_service.launch_jupyter_session', { profile })
		if (res.started && res.notebook_url) {
			window.open(res.notebook_url, '_blank', 'noopener')
		} else {
			toast.info(res.message || res.status)
		}
	} catch (e) {
		toast.error(e.message || 'Failed to launch JupyterLab')
	} finally {
		launching.value = ''
	}
}

onMounted(async () => {
	status.value = await call('lms.elab.jupyter_service.get_ai_lab_status')
})
</script>
