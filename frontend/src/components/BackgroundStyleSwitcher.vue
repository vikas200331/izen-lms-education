<template>
	<div class="relative inline-block" ref="containerRef">
		<button
			type="button"
			@click="open = !open"
			:aria-expanded="open"
			:aria-label="__('Choose Your Style')"
			:title="__('Choose Your Style')"
			class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-all hover:opacity-90"
			style="
				background-color: var(--iz-surface-secondary);
				border-color: var(--iz-border);
				color: var(--iz-text-primary);
			"
		>
			<Sparkles class="size-3.5 shrink-0" style="color: var(--iz-primary)" />
			<span class="hidden md:inline">{{ __('Style') }}</span>
		</button>

		<div
			v-if="open"
			class="iz-card absolute end-0 mt-2 w-60 p-2 z-50 space-y-1 shadow-xl"
		>
			<div
				class="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider"
				style="color: var(--iz-text-secondary)"
			>
				{{ __('Choose Your Style') }}
			</div>
			<button
				v-for="item in BG_STYLES"
				:key="item.id"
				type="button"
				@click="selectStyle(item.id)"
				class="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition-colors"
				:style="
					bgStyle === item.id
						? {
								background: 'var(--iz-nav-item-active-bg)',
								color: 'var(--iz-nav-item-active-text)',
							}
						: {
								color: 'var(--iz-text-primary)',
							}
				"
				:class="bgStyle === item.id ? '' : 'hover:bg-[var(--iz-surface-hover)]'"
			>
				<span class="flex items-center gap-2">
					<span
						class="h-3.5 w-3.5 rounded-full border"
						:style="{ background: swatchMap[item.id], borderColor: 'var(--iz-border)' }"
					/>
					<span>{{ __(item.label) }}</span>
				</span>
				<span
					v-if="item.recommended"
					class="rounded-full px-1.5 py-0.5 text-[10px] font-semibold"
					:style="
						bgStyle === item.id
							? { backgroundColor: 'rgba(255,255,255,0.2)', color: '#FFFFFF' }
							: { backgroundColor: 'var(--iz-success-soft)', color: 'var(--iz-success-text)' }
					"
				>
					{{ __('Recommended') }}
				</span>
			</button>
		</div>
	</div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Sparkles } from 'lucide-vue-next'
import { BG_STYLES, bgStyle, setBgStyle } from '@/utils/theme'
import type { BgStyle } from '@/utils/theme'

const open = ref(false)
const containerRef = ref<HTMLElement | null>(null)

const swatchMap: Record<BgStyle, string> = {
	aurora: 'linear-gradient(135deg, #A5B4FC 0%, #FBCFE8 55%, #BAE6FD 100%)',
	waves: 'linear-gradient(135deg, #7DD3FC 0%, #A5B4FC 100%)',
	gradient: 'linear-gradient(135deg, #F472B6 0%, #8B5CF6 100%)',
	dots: 'radial-gradient(#6366F1 2px, #EEF2FF 2px)',
	abstract: 'linear-gradient(135deg, #C4B5FD 0%, #93C5FD 100%)',
	glass: 'linear-gradient(135deg, #0EA5E9 0%, #312E81 100%)',
}

function selectStyle(id: BgStyle) {
	setBgStyle(id)
	open.value = false
}

function handleClickOutside(e: MouseEvent) {
	if (containerRef.value && !containerRef.value.contains(e.target as Node)) {
		open.value = false
	}
}

onMounted(() => document.addEventListener('click', handleClickOutside))
onBeforeUnmount(() => document.removeEventListener('click', handleClickOutside))
</script>
