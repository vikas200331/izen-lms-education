<template>
	<div>
		<PageHeader :breadcrumbs="breadcrumbs" />
		<div class="p-4 md:p-6 max-w-7xl mx-auto w-full space-y-6">
			<!-- Header -->
			<div class="bg-white border border-slate-200 rounded-2xl p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
				<div>
					<h1 class="text-xl sm:text-2xl font-bold text-slate-900">
						{{ __('Enterprise AI Assessment Intelligence') }}
					</h1>
					<p class="text-xs sm:text-sm text-slate-500 mt-1">
						{{ __('Multimodal curriculum analysis, 17-type Bloom-aligned generation, QA validation, and academic review.') }}
					</p>
				</div>
				<div class="flex flex-wrap gap-2">
					<button
						v-for="tab in tabs"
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

			<!-- TAB 1: Enterprise Quiz Builder -->
			<div v-if="activeTab === 'quiz'" class="bg-white border rounded-2xl p-5 space-y-4">
				<h2 class="text-base font-semibold text-slate-900">{{ __('Multimodal & Bloom-Aligned Quiz Generator') }}</h2>
				<div class="grid grid-cols-1 md:grid-cols-4 gap-3 text-sm">
					<input v-model="quizForm.course" type="text" :placeholder="__('LMS Course ID')" class="border rounded-md px-3 py-2" />
					<input v-model="quizForm.batch" type="text" :placeholder="__('Batch ID (optional)')" class="border rounded-md px-3 py-2" />
					<input v-model.number="quizForm.question_count" type="number" min="1" max="50" :placeholder="__('Questions')" class="border rounded-md px-3 py-2" />
					<input v-model.number="quizForm.marks_per_question" type="number" min="1" :placeholder="__('Marks/Question')" class="border rounded-md px-3 py-2" />
				</div>
				<div class="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
					<div>
						<label class="font-medium text-slate-700 block mb-1">{{ __('Question Types') }}</label>
						<select v-model="quizForm.question_types" multiple class="w-full border rounded-md p-2 h-28">
							<option v-for="t in taxonomy.question_types" :key="t" :value="t">{{ t }}</option>
						</select>
					</div>
					<div>
						<label class="font-medium text-slate-700 block mb-1">{{ __('Cognitive Levels (Bloom)') }}</label>
						<select v-model="quizForm.cognitive_levels" multiple class="w-full border rounded-md p-2 h-28">
							<option v-for="c in taxonomy.cognitive_levels" :key="c" :value="c">{{ c }}</option>
						</select>
					</div>
					<div class="space-y-2">
						<label class="font-medium text-slate-700 block">{{ __('Visual & Paper Options') }}</label>
						<select v-model="quizForm.image_mode" class="w-full border rounded-md px-2.5 py-2">
							<option value="mixed">{{ __('Mixed (Text + Visual)') }}</option>
							<option value="text_only">{{ __('Text Only') }}</option>
							<option value="image_only">{{ __('Visual / Image Only') }}</option>
						</select>
						<select v-model="quizForm.image_source" class="w-full border rounded-md px-2.5 py-2">
							<option value="auto">{{ __('Auto (Source + AI Fallback)') }}</option>
							<option value="source_materials">{{ __('Course Materials Only') }}</option>
							<option value="ai_generated">{{ __('AI Generated Illustrations') }}</option>
						</select>
						<label class="flex items-center gap-2">
							<input v-model="quizForm.use_previous_papers" type="checkbox" />
							<span>{{ __('Use Previous-Year Paper Intelligence') }}</span>
						</label>
					</div>
				</div>
				<div class="flex gap-2">
					<Button variant="outline" size="sm" @click="previewMultimodal">{{ __('Preview Multimodal Content') }}</Button>
					<Button variant="solid" size="sm" :loading="generating" @click="generateQuiz">{{ __('Generate & Validate Questions') }}</Button>
				</div>

				<div v-if="mmPreview" class="p-3 bg-slate-50 border rounded-xl text-xs space-y-1">
					<div><strong>{{ __('Extracted Words:') }}</strong> {{ mmPreview.word_count }} | <strong>{{ __('Sources:') }}</strong> {{ mmPreview.source_count }} | <strong>{{ __('Images Found:') }}</strong> {{ mmPreview.image_count }}</div>
				</div>
			</div>

			<!-- TAB 2: Academic Review & QA Queue -->
			<div v-else-if="activeTab === 'review'" class="space-y-4">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<h2 class="text-base font-semibold text-slate-900">{{ __('Academic Review & QA Workflow') }}</h2>
					<div class="flex gap-2 text-xs">
						<input v-model="reviewFilterCourse" type="text" :placeholder="__('Filter Course')" class="border rounded-md px-2.5 py-1.5" />
						<Button variant="outline" size="sm" @click="loadReviewQueue">{{ __('Refresh') }}</Button>
					</div>
				</div>

				<div v-if="reviewQueue.length === 0" class="bg-white border rounded-xl p-8 text-center text-sm text-slate-500">
					{{ __('No AI-generated questions in the review queue.') }}
				</div>

				<div v-for="q in reviewQueue" :key="q.name" class="bg-white border rounded-xl p-4 space-y-3 text-xs">
					<div class="flex flex-wrap items-center justify-between gap-2">
						<div class="flex flex-wrap items-center gap-2">
							<Badge theme="blue">{{ q.question_subtype || q.type }}</Badge>
							<Badge v-if="q.cognitive_level" theme="gray">{{ q.cognitive_level }}</Badge>
							<Badge theme="orange">{{ q.difficulty }} • {{ q.marks }}m</Badge>
							<Badge :theme="q.validation_status === 'Validated' ? 'green' : 'red'">{{ q.validation_status }}</Badge>
							<Badge :theme="q.approval_status === 'Published' ? 'green' : 'gray'">{{ q.approval_status }}</Badge>
						</div>
						<span class="text-slate-400 font-mono">{{ q.name }}</span>
					</div>

					<div class="text-sm font-medium text-slate-900" v-html="q.question" />
					<img v-if="q.image_url" :src="q.image_url" alt="Question visual" class="max-h-44 rounded border" />

					<div v-if="q.explanation" class="bg-slate-50 border rounded p-2 text-slate-700">
						<strong>{{ __('Explanation:') }}</strong> {{ q.explanation }}
					</div>
					<div v-if="q.source_reference" class="text-slate-500">
						<strong>{{ __('Source:') }}</strong> {{ q.source_reference }}
						<span v-if="q.validation_meta?.grounding_score !== undefined"> • {{ __('Grounding:') }} {{ q.validation_meta.grounding_score }}</span>
					</div>

					<div class="flex flex-wrap gap-2 pt-2 border-t">
						<Button variant="outline" size="sm" @click="reviewAction(q.name, 'approve')">{{ __('Approve') }}</Button>
						<Button variant="solid" size="sm" @click="reviewAction(q.name, 'publish')">{{ __('Publish') }}</Button>
						<Button variant="ghost" size="sm" @click="reviewAction(q.name, 'reject')">{{ __('Reject') }}</Button>
					</div>
				</div>
			</div>

			<!-- TAB 3: Provider Capability Matrix -->
			<div v-else-if="activeTab === 'capabilities'" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
				<div
					v-for="p in capabilities.providers || []"
					:key="p.provider"
					class="bg-white border rounded-xl p-4 space-y-2 text-xs"
				>
					<div class="flex items-center justify-between">
						<h3 class="text-sm font-bold text-slate-900">{{ p.provider }}</h3>
						<Badge :theme="p.configured ? 'green' : 'gray'">{{ p.configured ? __('Configured') : __('Not Set') }}</Badge>
					</div>
					<div class="text-slate-500 font-mono truncate">{{ p.model }}</div>
					<div class="space-y-1 pt-2 border-t">
						<div>{{ __('Text Generation:') }} <strong>{{ p.text_generation ? 'Yes' : 'No' }}</strong></div>
						<div>{{ __('Vision Understanding:') }} <strong>{{ p.vision_understanding ? 'Yes' : 'No' }}</strong></div>
						<div>{{ __('Image Generation:') }} <strong>{{ p.image_generation ? 'Yes' : 'No' }}</strong></div>
						<div>{{ __('Embeddings:') }} <strong>{{ p.embedding_generation ? 'Yes' : 'No' }}</strong></div>
						<div>{{ __('Answer Verification:') }} <strong>{{ p.answer_verification ? 'Yes' : 'No' }}</strong></div>
					</div>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Badge, Button, call, toast } from 'frappe-ui'
import PageHeader from '@/components/Layouts/PageHeader.vue'

const breadcrumbs = [{ label: __('AI Assessment Intelligence'), route: { name: 'AIAssessmentIntelligence' } }]
const activeTab = ref('quiz')
const tabs = [
	{ key: 'quiz', label: __('Enterprise Quiz Builder') },
	{ key: 'review', label: __('Academic Review & QA') },
	{ key: 'capabilities', label: __('Provider Capabilities') },
]

const taxonomy = ref<{ question_types: string[]; cognitive_levels: string[]; difficulty_levels: string[] }>({
	question_types: [],
	cognitive_levels: [],
	difficulty_levels: [],
})
const capabilities = ref<Record<string, any>>({})
const mmPreview = ref<Record<string, any> | null>(null)
const reviewQueue = ref<Record<string, any>[]>([])
const reviewFilterCourse = ref('')
const generating = ref(false)

const quizForm = ref({
	course: '',
	batch: '',
	question_count: 5,
	marks_per_question: 2,
	question_types: ['Multiple Choice', 'Assertion and Reasoning'],
	cognitive_levels: ['Understand', 'Apply'],
	image_mode: 'mixed',
	image_source: 'auto',
	use_previous_papers: false,
})

const loadMeta = async () => {
	taxonomy.value = await call('lms.lms.ai.enterprise_api.api_get_question_taxonomy')
	capabilities.value = await call('lms.lms.ai.enterprise_api.api_get_provider_capabilities')
}

const previewMultimodal = async () => {
	if (!quizForm.value.course) return toast.error(__('Enter an LMS Course ID'))
	mmPreview.value = await call('lms.lms.ai.enterprise_api.api_extract_multimodal_preview', {
		course: quizForm.value.course,
		batch: quizForm.value.batch || null,
	})
}

const generateQuiz = async () => {
	if (!quizForm.value.course) return toast.error(__('Enter an LMS Course ID'))
	generating.value = true
	try {
		const res = await call('lms.lms.ai.enterprise_api.api_generate_enterprise_quiz', {
			...quizForm.value,
			use_previous_papers: quizForm.value.use_previous_papers ? 1 : 0,
		})
		toast.success(__('Generated {0} questions for review', [res.generated_count]))
		activeTab.value = 'review'
		await loadReviewQueue()
	} catch (err: any) {
		toast.error(err?.message || __('Generation failed'))
	} finally {
		generating.value = false
	}
}

const loadReviewQueue = async () => {
	reviewQueue.value = await call('lms.lms.ai.enterprise_api.api_get_review_queue', {
		course: reviewFilterCourse.value || null,
	})
}

const reviewAction = async (questionName: string, action: string) => {
	await call('lms.lms.ai.enterprise_api.api_review_and_publish_question', {
		question_name: questionName,
		action,
	})
	toast.success(__('Question updated'))
	await loadReviewQueue()
}

onMounted(async () => {
	await loadMeta()
	await loadReviewQueue()
})
</script>
