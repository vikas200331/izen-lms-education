<template>
	<div class="flex flex-wrap items-center gap-2">
		<select
			:value="modelValue"
			class="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 focus:border-slate-500 focus:outline-none"
			@change="onSelectChange"
		>
			<option
				v-for="lang in languages"
				:key="lang.language"
				:value="lang.language"
			>
				{{ lang.language }}
			</option>
		</select>
		<span
			v-if="currentSpec?.multi_file"
			class="text-[11px] text-slate-500 hidden sm:inline"
		>
			{{ __('Multi-file supported') }}
		</span>
	</div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

export interface LanguageOption {
	language: string
	monaco_id: string
	filename: string
	multi_file: boolean
	starter_code: string
}

const props = defineProps<{
	modelValue: string
	languages: LanguageOption[]
}>()

const emit = defineEmits<{
	(e: 'update:modelValue', value: string): void
}>()

const currentSpec = computed(() =>
	props.languages.find((l) => l.language === props.modelValue)
)

const onSelectChange = (event: Event) => {
	const target = event.target as HTMLSelectElement
	emit('update:modelValue', target.value)
}
</script>
