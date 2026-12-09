<template>
	<div>
		<PageHeader v-if="!course && !batch" :breadcrumbs="breadcrumbs" />
		<div class="p-4 md:p-6 max-w-7xl mx-auto w-full space-y-6">
			<!-- Header -->
			<div class="rounded-2xl bg-white border border-slate-200 p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
				<div>
					<h1 class="text-xl sm:text-2xl font-bold text-slate-900">
						{{ __('Izensphere e-Lab') }}
					</h1>
					<p class="text-xs sm:text-sm text-slate-500 mt-1">
						{{ __('Online programming laboratory for practical experiments, automated testing, and evaluation.') }}
					</p>
				</div>
				<div class="flex flex-wrap gap-2">
					<button
						v-for="tab in visibleTabs"
						:key="tab.key"
						type="button"
						class="px-3 py-1.5 rounded-lg text-xs font-medium transition-colors"
						:class="
							activeTab === tab.key
								? 'bg-slate-900 text-white'
								: 'bg-slate-100 text-slate-700 hover:bg-slate-200'
						"
						@click="activeTab = tab.key"
					>
						{{ tab.label }}
					</button>
				</div>
			</div>

			<!-- Tab: My Labs -->
			<div v-if="activeTab === 'labs'" class="space-y-6">
				<div v-if="loading" class="text-sm text-slate-500 py-8 text-center">
					{{ __('Loading programming labs...') }}
				</div>
				<template v-else>
					<div v-if="labs.length === 0" class="bg-white border rounded-xl p-8 text-center text-sm text-slate-500">
						{{ __('No programming labs assigned yet.') }}
					</div>
					<div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
						<div
							v-for="lab in labs"
							:key="lab.name"
							class="bg-white border rounded-xl p-4 flex flex-col justify-between gap-3 hover:shadow-sm transition-shadow"
						>
							<div class="space-y-1.5">
								<div class="flex items-start justify-between gap-2">
									<h3 class="font-semibold text-slate-900">{{ lab.title }}</h3>
									<Badge :theme="lab.published ? 'green' : 'orange'" size="sm">
										{{ lab.published ? __('Published') : __('Draft') }}
									</Badge>
								</div>
								<div class="text-xs text-slate-500">
									<span v-if="lab.course_title">{{ lab.course_title }}</span>
									<span v-else-if="lab.is_standalone">{{ __('Standalone Lab') }}</span>
									• {{ lab.experiment_count }} {{ __('Experiments') }}
								</div>
							</div>
							<div class="flex flex-wrap items-center justify-end gap-2">
								<Button v-if="lab.can_manage" variant="outline" size="sm" @click="editLabFromCard(lab)">
									{{ __('Edit') }}
								</Button>
								<Button
									v-if="lab.can_manage"
									variant="outline"
									size="sm"
									theme="red"
									@click="deleteLabFromCard(lab)"
								>
									{{ __('Delete') }}
								</Button>
								<Button variant="solid" size="sm" @click="openLab(lab.name)">
									{{ __('Open Lab') }}
								</Button>
							</div>
						</div>
					</div>

					<!-- Available Standalone Labs (only in standalone e-Lab hub) -->
					<div v-if="!course && !batch && availableLabs.length" class="space-y-3">
						<h2 class="text-sm font-semibold text-slate-800">{{ __('Available Standalone Labs') }}</h2>
						<div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
							<div
								v-for="lab in availableLabs"
								:key="lab.name"
								class="bg-white border rounded-xl p-4 flex flex-col justify-between gap-3"
							>
								<div>
									<h3 class="font-semibold text-slate-900">{{ lab.title }}</h3>
									<p class="text-xs text-slate-500 mt-1">{{ __('Open for self-enrollment') }}</p>
								</div>
								<div class="flex justify-end">
									<Button variant="outline" size="sm" @click="enrollLab(lab.name)">
										{{ __('Enroll') }}
									</Button>
								</div>
							</div>
						</div>
					</div>
				</template>
			</div>

			<!-- Tab: Submissions -->
			<LabSubmissions v-else-if="activeTab === 'submissions'" :course="course" />

			<!-- Tab: Results -->
			<LabResults v-else-if="activeTab === 'results'" :course="course" />

			<!-- Tab: Teacher Management -->
			<TeacherLabManagement
				v-else-if="activeTab === 'manage'"
				:labs="labs"
				:default-course="course"
				:default-batch="batch"
				:initial-edit-lab="editingLab"
				@clear-edit="editingLab = null"
				@refresh="loadLabs"
			/>

			<!-- Tab: Evaluate Submissions -->
			<LabEvaluation v-else-if="activeTab === 'evaluate'" />

			<!-- Tab: Principal / Supervisor Monitoring -->
			<PrincipalLabDashboard v-else-if="activeTab === 'monitoring'" />

			<!-- Tab: Engine Comparison -->
			<EngineComparison v-else-if="activeTab === 'engines'" />
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Badge, Button, call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/PageHeader.vue'
import LabSubmissions from '@/components/ELab/LabSubmissions.vue'
import LabResults from '@/components/ELab/LabResults.vue'
import TeacherLabManagement from '@/components/ELab/TeacherLabManagement.vue'
import LabEvaluation from '@/components/ELab/LabEvaluation.vue'
import PrincipalLabDashboard from '@/components/ELab/PrincipalLabDashboard.vue'
import EngineComparison from '@/components/ELab/EngineComparison.vue'

const props = defineProps<{
	course?: string
	batch?: string
}>()

const router = useRouter()
const loading = ref(false)
const labs = ref<Record<string, any>[]>([])
const availableLabs = ref<Record<string, any>[]>([])
const canCreateLab = ref(false)
const isSupervisor = ref(false)
const isAdmin = ref(false)
const activeTab = ref('labs')
const editingLab = ref<Record<string, any> | null>(null)

const breadcrumbs = [{ label: __('e-Lab'), route: { name: 'ELabDashboard' } }]

const visibleTabs = computed(() => {
	const list = [
		{ key: 'labs', label: __('My Labs') },
		{ key: 'submissions', label: __('My Submissions') },
		{ key: 'results', label: __('Results') },
	]
	if (canCreateLab.value) {
		list.push({ key: 'manage', label: __('Manage Labs') })
		list.push({ key: 'evaluate', label: __('Evaluate') })
	}
	if (isSupervisor.value || isAdmin.value || canCreateLab.value) {
		list.push({ key: 'monitoring', label: __('Monitoring') })
	}
	if (isSupervisor.value || isAdmin.value) {
		list.push({ key: 'engines', label: __('Engines') })
	}
	return list
})

const loadLabs = async () => {
	loading.value = true
	try {
		const res = await call('lms.elab.api.get_my_labs', {
			course: props.course || null,
			batch: props.batch || null,
		})
		labs.value = res.labs || []
		availableLabs.value = res.available_labs || []
		canCreateLab.value = Boolean(res.can_create_lab)
		isSupervisor.value = Boolean(res.is_supervisor)
		isAdmin.value = Boolean(res.is_admin)
	} finally {
		loading.value = false
	}
}

const openLab = (labName: string) => {
	router.push({ name: 'ProgrammingLabDetail', params: { labName } })
}

const enrollLab = async (labName: string) => {
	await call('lms.elab.api.enroll_in_lab', { lab: labName })
	toast.success(__('Enrolled in lab'))
	await loadLabs()
}

const editLabFromCard = (lab: Record<string, any>) => {
	editingLab.value = lab
	activeTab.value = 'manage'
}

const deleteLabFromCard = async (lab: Record<string, any>) => {
	if (!window.confirm(__('Delete Programming Lab "{0}"?').format(lab.title || lab.name))) return
	try {
		await call('lms.elab.api.delete_lab', { lab: lab.name })
		toast.success(__('Programming Lab deleted'))
		await loadLabs()
	} catch (err: any) {
		toast.error(err?.message || __('Failed to delete lab'))
	}
}

onMounted(loadLabs)
</script>
