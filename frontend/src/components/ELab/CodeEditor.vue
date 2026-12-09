<template>
	<div
		ref="wrapperRef"
		class="relative flex flex-col border rounded-lg overflow-hidden"
		style="background-color: var(--iz-card-bg); border-color: var(--iz-border)"
		:class="isFullscreen ? 'fixed inset-0 z-50 rounded-none' : 'h-full min-h-[340px]'"
	>
		<div
			class="flex items-center justify-between px-3 py-1.5 border-b text-xs"
			style="background-color: var(--iz-surface-secondary); border-color: var(--iz-border)"
		>
			<div class="flex items-center gap-2" style="color: var(--iz-text-secondary)">
				<span class="font-mono font-medium" style="color: var(--iz-text-primary)">{{ filename || 'main' }}</span>
				<span v-if="savedIndicator" style="color: var(--iz-success)">
					• {{ savedIndicator }}
				</span>
			</div>
			<div class="flex items-center gap-1.5">
				<button
					type="button"
					class="iz-btn-ghost !px-2 !py-1 !text-xs"
					:title="__('Format Code')"
					@click="formatCode"
				>
					{{ __('Format') }}
				</button>
				<button
					type="button"
					class="iz-btn-ghost !px-2 !py-1 !text-xs"
					:title="__('Toggle Theme')"
					@click="toggleTheme"
				>
					{{ theme === 'vs-dark' ? __('Light') : __('Dark') }}
				</button>
				<button
					type="button"
					class="iz-btn-ghost !px-2 !py-1 !text-xs"
					:title="__('Toggle Fullscreen')"
					@click="isFullscreen = !isFullscreen"
				>
					{{ isFullscreen ? __('Exit Fullscreen') : __('Fullscreen') }}
				</button>
			</div>
		</div>
		<div ref="editorContainer" class="flex-1 w-full min-h-[280px]" />
	</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as monaco from 'monaco-editor'
import { theme as appTheme } from '@/utils/theme'

const props = withDefaults(
	defineProps<{
		modelValue: string
		language?: string
		filename?: string
		readOnly?: boolean
		savedIndicator?: string
	}>(),
	{
		language: 'python',
		filename: 'main.py',
		readOnly: false,
		savedIndicator: '',
	}
)

const emit = defineEmits<{
	(e: 'update:modelValue', value: string): void
	(e: 'save'): void
	(e: 'run'): void
}>()

const editorContainer = ref<HTMLElement | null>(null)
const theme = ref<'vs' | 'vs-dark'>(appTheme.value === 'dark' ? 'vs-dark' : 'vs')
const isFullscreen = ref(false)
let editor: monaco.editor.IStandaloneCodeEditor | null = null
let suppressChange = false

onMounted(() => {
	if (!editorContainer.value) return
	editor = monaco.editor.create(editorContainer.value, {
		value: props.modelValue || '',
		language: props.language || 'python',
		theme: theme.value,
		automaticLayout: true,
		minimap: { enabled: false },
		fontSize: 13,
		lineNumbers: 'on',
		autoIndent: 'full',
		tabSize: 4,
		scrollBeyondLastLine: false,
		readOnly: props.readOnly,
	})

	editor.onDidChangeModelContent(() => {
		if (suppressChange || !editor) return
		emit('update:modelValue', editor.getValue())
	})

	editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
		emit('save')
	})
	editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
		emit('run')
	})
})

watch(
	() => props.modelValue,
	(next) => {
		if (!editor) return
		if (editor.getValue() !== (next || '')) {
			suppressChange = true
			editor.setValue(next || '')
			suppressChange = false
		}
	}
)

watch(
	() => props.language,
	(next) => {
		if (!editor) return
		const model = editor.getModel()
		if (model && next) {
			monaco.editor.setModelLanguage(model, next)
		}
	}
)

watch(appTheme, (next) => {
	const mapped = next === 'dark' ? 'vs-dark' : 'vs'
	theme.value = mapped
	monaco.editor.setTheme(mapped)
})

const toggleTheme = () => {
	theme.value = theme.value === 'vs-dark' ? 'vs' : 'vs-dark'
	monaco.editor.setTheme(theme.value)
}

const formatCode = () => {
	editor?.getAction('editor.action.formatDocument')?.run()
}

onBeforeUnmount(() => {
	editor?.dispose()
	editor = null
})
</script>
