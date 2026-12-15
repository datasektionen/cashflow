<script lang="ts">
	import { cn } from 'tailwind-variants';
	import type { CostCentreSummary } from '#lib/api/types.ts';

	let {
		costCentre,
		class: className
	}: { costCentre: Pick<CostCentreSummary, 'name' | 'logo'>; class?: string } = $props();
</script>

{#if costCentre.logo}
	<img
		src={costCentre.logo}
		alt=""
		loading="lazy"
		class={cn('shrink-0 object-contain', className)}
	/>
{:else}
	<span
		aria-hidden="true"
		class={cn(
			'grid shrink-0 place-items-center bg-muted text-xs font-semibold text-muted-foreground',
			className
		)}
	>
		{costCentre.name.charAt(0).toLocaleUpperCase('sv')}
	</span>
{/if}
