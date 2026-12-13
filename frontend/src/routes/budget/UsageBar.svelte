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
			key: 'uploaded',
			label: $_('budget.uploaded'),
			value: uploaded,
			within: 'bg-primary/25',
			beyond: 'bg-danger/30'
		},
		{
			key: 'attested',
			label: $_('budget.attested'),
			value: attested,
			within: 'bg-primary/55',
			beyond: 'bg-danger/60'
		},
		{
			key: 'paid',
			label: $_('budget.paid'),
			value: paid,
			within: 'bg-primary',
			beyond: 'bg-danger'
		}
	]);

	let track = $state<HTMLElement | null>(null);
	// The part of the bar under the pointer, and where to show its breakdown
	type Hover = { key: string; x: number; y: number };
	let hover = $state<Hover | null>(null);
	// Shown once the pointer rests on the bar a moment, then follows it
	let pending: Hover | null = null;
	let timer: ReturnType<typeof setTimeout> | undefined;

	function onpointermove(e: PointerEvent) {
		if (!track || scale <= 0) return;
		const rect = track.getBoundingClientRect();
		const at = ((e.clientX - rect.left) / rect.width) * scale;
		const key =
			at <= paid ? 'paid' : at <= attested ? 'attested' : at <= uploaded ? 'uploaded' : 'rest';
		// Kept clear of the window edges
		const x = Math.min(Math.max(e.clientX, 96), window.innerWidth - 96);
		const next = { key, x, y: rect.top };
		if (hover) hover = next;
		else {
			pending = next;
			timer ??= setTimeout(() => (hover = pending), 250);
		}
	}

	function onpointerleave() {
		clearTimeout(timer);
		timer = undefined;
		hover = null;
	}

	// Scrolling moves the bar away from the card
	$effect(() => {
		if (!hover) return;
		window.addEventListener('scroll', onpointerleave, { capture: true, once: true });
		return () => window.removeEventListener('scroll', onpointerleave, { capture: true });
	});
</script>

<div class={cn('flex flex-col gap-1', className)}>
	<!-- Padded so the thin bar is easy to hover -->
	<div aria-hidden="true" class="-my-1.5 cursor-help py-1.5" {onpointermove} {onpointerleave}>
		<div bind:this={track} class="relative h-2 overflow-hidden bg-border">
			<div
				class="absolute inset-0 animate-reveal motion-reduce:animate-none"
				style:animation-delay="{delay}ms"
			>
				{#each stages as stage (stage.key)}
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
			{#each [...stages].reverse() as stage (stage.key)}
				<span class="flex items-center gap-1">
					<span class={['size-1.5', stage.within]}></span>
					{stage.label}
					{formatKronor(stage.value)}
				</span>
			{/each}
		</div>
	{/if}
</div>

{#if hover}
	{@const rest = budget - uploaded}
	<div
		aria-hidden="true"
		class="pointer-events-none fixed z-50 -translate-x-1/2 -translate-y-full border border-border bg-card px-3 py-2 text-xs shadow-lg"
		style="left: {hover.x}px; top: {hover.y - 8}px"
	>
		<dl class="grid grid-cols-[auto_auto] gap-x-4 gap-y-1 tabular-nums">
			{#each [...stages].reverse() as stage (stage.key)}
				<dt
					class={[
						'flex items-center gap-1.5 transition-opacity',
						hover.key !== stage.key && 'opacity-60'
					]}
				>
					<span class={['size-2', stage.value > budget && budget > 0 ? stage.beyond : stage.within]}
					></span>
					{stage.label}
				</dt>
				<dd
					class={[
						'text-right transition-opacity',
						hover.key === stage.key ? 'font-semibold' : 'opacity-60'
					]}
				>
					{formatKronor(stage.value)}
				</dd>
			{/each}
			{#if budget > 0}
				<dt
					class={[
						'mt-1 border-t border-border pt-1 transition-opacity',
						hover.key !== 'rest' && 'opacity-60'
					]}
				>
					{$_('budget.rest')}
				</dt>
				<dd
					class={[
						'mt-1 border-t border-border pt-1 text-right transition-opacity',
						rest < 0 ? 'text-danger-text' : 'text-primary-text',
						hover.key === 'rest' ? 'font-semibold' : 'opacity-60'
					]}
				>
					{formatKronor(rest)}
				</dd>
			{/if}
		</dl>
	</div>
{/if}
