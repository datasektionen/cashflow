<script lang="ts">
	import { Search, X } from '@lucide/svelte';
	import { _ } from 'svelte-i18n';

	let {
		value = $bindable(''),
		placeholder = $_('budget.search'),
		onkeydown,
		class: className = ''
	}: {
		value: string;
		placeholder?: string;
		onkeydown?: (e: KeyboardEvent) => void;
		class?: string;
	} = $props();

	let input = $state<HTMLInputElement | null>(null);

	function clear() {
		value = '';
		input?.focus();
	}
</script>

<label
	class="flex shrink-0 items-center gap-2.5 pr-1.5 pl-4 ring-primary ring-inset focus-within:ring-1 {className}"
>
	<Search class="size-4 shrink-0 text-muted-foreground" />
	<input
		bind:this={input}
		type="search"
		bind:value
		{onkeydown}
		{placeholder}
		class="h-11 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
	/>
	{#if value}
		<button
			type="button"
			onclick={clear}
			aria-label={$_('budget.clear_search')}
			class="grid size-8 shrink-0 cursor-pointer place-items-center text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
		>
			<X class="size-4" />
		</button>
	{/if}
</label>
