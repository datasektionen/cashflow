<script lang="ts">
	import { _ } from 'svelte-i18n';
	import { cn } from 'tailwind-variants';

	// A grip in the gap beside a column; the caller positions it
	type Props = {
		onstart: () => void;
		// How far the pointer has moved since it grabbed the grip, in pixels
		ondrag: (dx: number) => void;
		onend?: () => void;
		ondblclick: () => void;
		class?: string;
	};

	let { onstart, ondrag, onend, ondblclick, class: className }: Props = $props();

	let startX = $state<number | null>(null);
</script>

<div
	role="separator"
	aria-orientation="vertical"
	aria-label={$_('resize')}
	onpointerdown={(e) => {
		e.currentTarget.setPointerCapture(e.pointerId);
		startX = e.clientX;
		onstart();
	}}
	onpointermove={(e) => startX !== null && ondrag(e.clientX - startX)}
	onlostpointercapture={() => {
		startX = null;
		onend?.();
	}}
	{ondblclick}
	class={cn(
		'group absolute inset-y-0 hidden w-4 cursor-col-resize touch-none items-center justify-center lg:flex',
		className
	)}
>
	<span
		class={[
			'h-12 w-1 transition-colors group-hover:bg-primary',
			startX !== null ? 'bg-primary' : 'bg-border'
		]}
	></span>
</div>
