<template>
	<div>
		<PageHeader :breadcrumbs="breadcrumbs" />
		<div class="p-4 md:p-6 max-w-6xl mx-auto w-full space-y-6">
			<div v-if="loading" class="text-sm text-slate-500 py-8 text-center">
				{{ __('Loading lab experiments...') }}
			</div>
			<template v-else>
				<div class="bg-white border rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
					<div>
						<h1 class="text-xl font-bold text-slate-900">{{ lab.title }}</h1>
						<p class="text-xs text-slate-500 mt-1">
							{{ __('Supported Languages:') }} {{ (lab.allowed_languages || []).join(', ') }}
						</p>
					</div>
					<Button variant="outline" size="sm" @click="router.push({ name: 'ELabDashboard' })">
						{{ __('All Labs') }}
					</Button>
				</div>

				<div v-if="experiments.length === 0" class="bg-white border rounded-xl p-8 text-center text-sm text-slate-500">
					{{ __('No experiments published in this lab yet.') }}
				</div>
				<div v-else class="space-y-3">
					<div
						v-for="exp in experiments"
						:key="exp.name"
						class="bg-white border rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
					>
						<div class="space-y-1">
							<div class="flex flex-wrap items-center gap-2">
								<h3 class="font-semibold text-slate-900">{{ exp.title }}</h3>
								<Badge theme="gray" size="sm">{{ exp.difficulty }}</Badge>
								<Badge v-if="exp.is_sql_exercise" theme="blue" size="sm">SQL</Badge>
								<Badge v-if="!exp.published" theme="orange" size="sm">{{ __('Unpublished') }}</Badge>
							</div>
							<div class="text-xs text-slate-500">
								{{ __('Marks:') }} {{ exp.total_marks }} • {{ __('Mode:') }} {{ exp.evaluation_mode }}
								<template v-if="exp.my_latest_submission">
									• {{ __('Latest:') }} {{ exp.my_latest_submission.evaluation_status }}
									({{ exp.my_latest_submission.final_marks }}/{{ exp.total_marks }})
								</template>
							</div>
						</div>
						<div class="flex items-center gap-2 shrink-0">
							<Button
								v-if="canManage"
								variant="ghost"
								size="sm"
								@click="togglePublish(exp)"
							>
								{{ exp.published ? __('Unpublish') : __('Publish') }}
							</Button>
							<Button variant="solid" size="sm" @click="openExperiment(exp.name)">
								{{ __('Open IDE') }}
							</Button>
						</div>
					</div>
				</div>
			</template>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/PageHeader.vue'

const props = defineProps<{
	labName: string
}>()

const router = useRouter()
const loading = ref(false)
const lab = ref<Record<string, any>>({})
const experiments = ref<Record<string, any>[]>([])
const canManage = ref(false)

const breadcrumbs = computed(() => [
	{ label: __('e-Lab'), route: { name: 'ELabDashboard' } },
	{ label: lab.value.title || props.labName },
])

const load = async () => {
	loading.value = true
	try {
		const res = await call('lms.elab.api.get_lab_experiments', { lab: props.labName })
		lab.value = res.lab || {}
		experiments.value = res.experiments || []
		canManage.value = Boolean(res.can_manage)
	} finally {
		loading.value = false
	}
}

const openExperiment = (experimentName: string) => {
	router.push({ name: 'LabExperimentIDE', params: { experimentName } })
}

const togglePublish = async (exp: Record<string, any>) => {
	await call('lms.elab.api.toggle_experiment_publish', {
		experiment: exp.name,
		published: exp.published ? 0 : 1,
	})
	toast.success(exp.published ? __('Unpublished') : __('Published'))
	await load()
}

onMounted(load)
</script>
