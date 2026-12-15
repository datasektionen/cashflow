<script lang="ts">
	import { _ } from 'svelte-i18n';
	import { cn } from 'tailwind-variants';
	import { formatKronor } from '#lib/money.ts';

	type Props = {
		budget: number;
		uploaded: number;
		attested?: number;
		paid?: number;
		legend?: boolean;
		// Before the bar fills, in ms
		delay?: number;
		class?: string;
	};

	let {
		budget,
		uploaded,
		attested = 0,
		paid = 0,
		legend = false,
		delay = 0,
		class: className
	}: Props = $props();

	// Over budget, the bar extends past the budget and the excess turns red
	const over = $derived(budget > 0 && uploaded > budget ? uploaded - budget : 0);
	const scale = $derived(Math.max(budget, uploaded));
	const pct = (v: number) => (scale > 0 ? Math.min(100, (v / scale) * 100) : 0);
	const limit = $derived(budget > 0 ? budget : scale);

	const stages = $derived([
		{
			label: $_('budget.uploaded'),
			value: uploaded,
			within: 'bg-primary/25',
			beyond: 'bg-danger/30'
		},
		{
			label: $_('budget.attested'),
			value: attested,
			within: 'bg-primary/55',
			beyond: 'bg-danger/60'
		},
		{ label: $_('budget.paid'), value: paid, within: 'bg-primary', beyond: 'bg-danger' }
	]);

	let track = $state<HTMLElement | null>(null);
	// The label of the part under the pointer, and where to show the breakdown
	let hover = $state<{ label: string; x: number; y: number } | null>(null);

	function onpointermove(e: PointerEvent) {
		if (!track || scale <= 0) return;
		const rect = track.getBoundingClientRect();
		const at = ((e.clientX - rect.left) / rect.width) * scale;
		const part = stages.findLast((stage) => at <= stage.value);
		// Kept clear of the window edges
		const x = Math.min(Math.max(e.clientX, 96), window.innerWidth - 96);
		hover = { label: part?.label ?? $_('budget.rest'), x, y: rect.top };
	}
</script>

<div class={cn('flex flex-col gap-1', className)}>
	<!-- Padded so the thin bar is easy to hover -->
	<div
		aria-hidden="true"
		class="-my-1.5 cursor-help py-1.5"
		{onpointermove}
		onpointerleave={() => (hover = null)}
	>
		<div bind:this={track} class="relative h-2 overflow-hidden bg-border">
			<div
				class="absolute inset-0 animate-reveal motion-reduce:animate-none"
				style:animation-delay="{delay}ms"
			>
				{#each stages as stage (stage.label)}
					<div
						class={['absolute inset-y-0 left-0', stage.within]}
						style="width: {pct(Math.min(stage.value, limit))}%"
					></div>
					{#if over && stage.value > budget}
						<div
							class={['absolute inset-y-0', stage.beyond]}
							style="left: {pct(budget)}%; width: {pct(stage.value) - pct(budget)}%"
						></div>
					{/if}
				{/each}
				{#if over}
					<div class="absolute inset-y-0 w-0.5 bg-card" style="left: {pct(budget)}%"></div>
				{/if}
			</div>
		</div>
	</div>
	{#if legend && uploaded > 0}
		<div class="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground tabular-nums">
			{#each [...stages].reverse() as stage (stage.label)}
				<span class="flex items-center gap-1">
					<span class={['size-1.5', stage.within]}></span>
					{stage.label}
					{formatKronor(stage.value)}
				</span>
			{/each}
		</div>
	{/if}
</div>

<!-- Scrolling moves the bar away from the breakdown -->
<svelte:window onscrollcapture={() => (hover = null)} />

{#if hover}
	{@const rows = [
		...[...stages].reverse().map((stage) => ({
			...stage,
			swatch: stage.value > budget && budget > 0 ? stage.beyond : stage.within
		})),
		...(budget > 0 ? [{ label: $_('budget.rest'), value: budget - uploaded, swatch: null }] : [])
	]}
	<!-- Shown once the pointer rests on the bar a moment -->
	<div
		aria-hidden="true"
		class="pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-full animate-delayed-fade-in border border-border bg-card px-3 py-2 text-xs shadow-lg"
		style="left: {hover.x}px; top: {hover.y - 8}px"
	>
		<dl class="grid grid-cols-[auto_auto] gap-x-4 gap-y-1 tabular-nums">
			{#each rows as row (row.label)}
				{@const current = hover.label === row.label}
				<!-- The rest sits below a line -->
				{@const divider = !row.swatch && 'mt-1 border-t border-border pt-1'}
				<dt
					class={[
						'flex items-center gap-1.5 transition-opacity',
						!current && 'opacity-60',
						divider
					]}
				>
					{#if row.swatch}<span class={['size-2', row.swatch]}></span>{/if}
					{row.label}
				</dt>
				<dd
					class={[
						'text-right transition-opacity',
						current ? 'font-semibold' : 'opacity-60',
						divider,
						!row.swatch && (row.value < 0 ? 'text-danger-text' : 'text-primary-text')
					]}
				>
					{formatKronor(row.value)}
				</dd>
			{/each}
		</dl>
	</div>
{/if}
