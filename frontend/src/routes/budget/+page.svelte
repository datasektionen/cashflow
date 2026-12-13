<script lang="ts">
	import { _ } from 'svelte-i18n';
	import { prefersReducedMotion } from 'svelte/motion';
	import { slide } from 'svelte/transition';
	import { ChevronLeft, Pin, TriangleAlert } from '@lucide/svelte';
	import { afterNavigate, goto, replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import type { CostCentreType } from '#lib/api/types.ts';
	import { Card, Combobox, Switch } from '#lib/components/ui/index.ts';
	import ResizeHandle from '#lib/components/ResizeHandle.svelte';
	import { DEFAULT_PREFERENCES, getPreferences } from '#lib/preferences.svelte.ts';
	import { rankOptions } from '#lib/search.ts';
	import CostCentreDetail from './CostCentreDetail.svelte';
	import CostCentreLogo from './CostCentreLogo.svelte';
	import SearchField from './SearchField.svelte';

	let { data } = $props();

	const prefs = getPreferences();
	const pinned = $derived(new Set(prefs.pinnedCostCentres));

	function togglePin(name: string) {
		prefs.pinnedCostCentres = pinned.has(name)
			? prefs.pinnedCostCentres.filter((n) => n !== name)
			: [...prefs.pinnedCostCentres, name];
	}

	const groups: { key: string; types: CostCentreType[] }[] = [
		{ key: 'committee', types: ['committee'] },
		{ key: 'partition', types: ['partition'] },
		{ key: 'project', types: ['project', 'projectX'] },
		{ key: 'other', types: ['other'] }
	];

	let query = $state('');
	let blownOnly = $state(page.url.searchParams.get('contains_blown') === 'true');

	function urlWith(change: Record<string, string | null>) {
		const url = new URL(page.url.href);
		for (const [key, value] of Object.entries(change)) {
			if (value === null) url.searchParams.delete(key);
			else url.searchParams.set(key, value);
		}
		url.hash = '';
		return url;
	}

	const setParams = (change: Record<string, string | null>) =>
		replaceState(urlWith(change), page.state);

	// The open cost centre, by name; none shows the overview
	let ccName = $state(page.url.searchParams.get('cc'));

	// Switching in the open view doesn't add to the history; opening one from the overview does
	function select(name: string) {
		ccName = name;
		setParams({ cc: name });
	}
	const hrefFor = (change: Record<string, string | null>) => {
		const url = urlWith(change);
		return url.pathname + url.search;
	};

	// Older links name the cost centre in the hash
	afterNavigate(() => {
		const name = decodeURIComponent(location.hash.slice(1));
		if (name) select(name);
		else ccName = new URL(location.href).searchParams.get('cc');
	});

	// The list is one tab stop; arrow keys move between cost centres
	function onListKeydown(e: KeyboardEvent) {
		const keys = ['ArrowDown', 'ArrowUp', 'Home', 'End'];
		if (!keys.includes(e.key)) return;
		const buttons = [
			...(e.currentTarget as HTMLElement).querySelectorAll<HTMLElement>('[data-cc]')
		];
		const current = buttons.indexOf(document.activeElement as HTMLElement);
		const next =
			e.key === 'Home'
				? 0
				: e.key === 'End'
					? buttons.length - 1
					: Math.max(0, Math.min(buttons.length - 1, current + (e.key === 'ArrowDown' ? 1 : -1)));
		e.preventDefault();
		buttons[next]?.focus();
		buttons[next]?.click();
	}

	let nav = $state<HTMLElement | null>(null);

	// Enter picks the best match, ArrowDown moves into the list
	function onSearchKeydown(e: KeyboardEvent) {
		const best = list[0];
		if (!best || (e.key !== 'ArrowDown' && e.key !== 'Enter')) return;
		e.preventDefault();
		const id = e.key === 'Enter' ? best.id : focusId;
		nav?.querySelector<HTMLElement>(`[data-cc="${id}"]`)?.focus();
		if (e.key === 'Enter') select(best.name);
	}

	// Enter opens the best match
	function onOverviewKeydown(e: KeyboardEvent) {
		if (e.key !== 'Enter' || !list[0]) return;
		e.preventDefault();
		goto(hrefFor({ cc: list[0].name }));
	}

	const summary = $derived(
		(data.summary ?? []).toSorted((a, b) => a.name.localeCompare(b.name, 'sv'))
	);
	// The selection stays within the exceeded filter so the detail never shows a filtered-out cost centre
	const shown = $derived(summary.filter((cc) => !blownOnly || cc.blown_lines > 0));
	const selected = $derived.by(() => {
		if (ccName === null) return undefined;
		const name = ccName.toLocaleLowerCase('sv');
		return shown.find((cc) => cc.name.toLocaleLowerCase('sv') === name) ?? shown[0];
	});
	const list = $derived(query.trim() ? rankOptions(shown, query, (cc) => cc.name) : shown);
	// Pinned ones stay in their own group too
	const listGroups = $derived([
		{ label: $_('budget.pinned'), pinned: true, items: list.filter((cc) => pinned.has(cc.name)) },
		...groups.map((group) => ({
			label: $_(`budget.types.${group.key}`),
			pinned: false,
			items: list.filter((cc) => group.types.includes(cc.type))
		}))
	]);

	let split = $state<HTMLElement | null>(null);
	let startWidth = 0;
	// Follows the pointer from where it grabbed the handle, up to half the page
	function resize(dx: number) {
		const max = (split?.clientWidth ?? 0) / 2;
		prefs.budgetListWidth = Math.round(Math.min(max, Math.max(210, startWidth + dx)));
	}

	// Keeps the selected cost centre in view, e.g. after a deep link
	$effect(() => {
		nav?.querySelector(`[data-cc="${selected?.id}"]`)?.scrollIntoView({ block: 'nearest' });
	});
	const selectedVisible = $derived(list.some((cc) => cc.id === selected?.id));
	const focusId = $derived(selectedVisible ? selected?.id : list[0]?.id);
</script>

<!-- An open cost centre fills the window below the nav bar, within the page's padding -->
<div class={['flex flex-col', selected && 'lg:h-[calc(100dvh-7rem)] lg:min-h-[32rem]']}>
	<header class="flex flex-wrap items-center gap-x-6 gap-y-3 pb-4">
		<h1 class="mr-auto flex text-3xl leading-none font-bold tracking-tight">
			<!-- A link back to the overview while a cost centre is open; its arrow slides in -->
			<a
				href={selected ? hrefFor({ cc: null }) : undefined}
				class="flex items-center transition-colors [&[href]:hover]:text-muted-foreground"
			>
				{#if selected}
					<span
						transition:slide={{ axis: 'x', duration: prefersReducedMotion.current ? 0 : 200 }}
						class="-ml-1.5 pr-1"
					>
						<ChevronLeft class="size-7" />
					</span>
				{/if}
				{$_('budget.title')}
			</a>
		</h1>
		<div class="order-last flex w-full flex-wrap gap-x-6 gap-y-3 text-sm sm:order-none sm:w-auto">
			<label class="flex cursor-pointer items-center gap-2">
				<Switch bind:checked={prefs.budgetLogos} />
				{$_('budget.show_logos')}
			</label>
			<label class="flex cursor-pointer items-center gap-2">
				<Switch
					checked={blownOnly}
					onCheckedChange={(checked) => {
						blownOnly = checked;
						setParams({ contains_blown: checked ? 'true' : null });
					}}
				/>
				{$_('budget.exceeded_filter_help')}
			</label>
		</div>
	</header>

	<div class={['flex flex-col gap-6', selected && 'lg:min-h-0 lg:flex-1']}>
		{#if data.summary === null}
			<p class="text-sm text-danger-text">{$_('budget.load_error')}</p>
		{:else if !selected}
			<SearchField
				bind:value={query}
				onkeydown={onOverviewKeydown}
				class="border border-border bg-card sm:max-w-sm lg:w-80"
			/>
			{#each listGroups as { label, pinned: pinnedGroup, items } (label)}
				{#if items.length > 0}
					<section class="flex flex-col gap-2">
						<h2
							class="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase"
						>
							{#if pinnedGroup}<Pin class="size-3" />{/if}
							{label}
						</h2>
						<ul class="grid grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fill,minmax(11rem,1fr))]">
							{#each items as cc (cc.id)}
								<li>
									<a
										href={hrefFor({ cc: cc.name })}
										class="flex h-full min-h-10 items-center gap-2.5 border border-border bg-card px-3 py-1.5 text-sm font-medium transition-colors hover:border-primary hover:bg-accent hover:text-accent-foreground"
									>
										{#if prefs.budgetLogos}
											<CostCentreLogo costCentre={cc} class="size-6" />
										{/if}
										<!-- Swedish names, hyphenated where they break -->
										<span lang="sv" class="min-w-0 flex-1 wrap-break-word hyphens-auto"
											>{cc.name}</span
										>
									</a>
								</li>
							{/each}
						</ul>
					</section>
				{/if}
			{/each}
			{#if list.length === 0}
				<p class="py-6 text-center text-sm text-muted-foreground">{$_('no_results')}</p>
			{/if}
		{:else}
			<div
				bind:this={split}
				style:--list-width="{prefs.budgetListWidth}px"
				class="grid gap-6 lg:min-h-0 lg:flex-1 lg:grid-cols-[var(--list-width)_minmax(0,1fr)]"
			>
				<Combobox
					items={list}
					getValue={(cc) => cc.name}
					getLabel={(cc) => cc.name}
					value={selected && selectedVisible ? selected.name : ''}
					onchange={(v) => v && select(v)}
					label={$_('budget.search')}
					clearable
					class="lg:hidden"
				>
					{#snippet item(cc)}
						<span class="flex items-center gap-2">
							{cc.name}
							{#if cc.blown_lines > 0}
								<TriangleAlert class="size-3.5 shrink-0 text-danger-text" />
							{/if}
						</span>
					{/snippet}
				</Combobox>
				<Card padded={false} class="relative hidden min-h-0 flex-col lg:flex">
					<ResizeHandle
						onstart={() => (startWidth = prefs.budgetListWidth)}
						ondrag={resize}
						ondblclick={() => (prefs.budgetListWidth = DEFAULT_PREFERENCES.budgetListWidth)}
						class="-right-5"
					/>
					<SearchField
						bind:value={query}
						onkeydown={onSearchKeydown}
						class="border-b border-border"
					/>
					<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
					<nav
						bind:this={nav}
						onkeydown={onListKeydown}
						class="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-2"
					>
						{#each listGroups as { label, pinned: pinnedGroup, items } (label)}
							{#if items.length > 0}
								<p
									class="flex items-center gap-1.5 px-4 pt-3 pb-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase"
								>
									{#if pinnedGroup}<Pin class="size-3" />{/if}
									{label}
								</p>
								<ul>
									{#each items as cc (cc.id)}
										{@const active = cc.id === selected?.id}
										<!-- A pinned one's copy in its own group isn't a separate tab stop -->
										{@const copy = !pinnedGroup && pinned.has(cc.name)}
										<li>
											<button
												type="button"
												aria-current={active || undefined}
												data-cc={cc.id}
												tabindex={cc.id === focusId && !copy ? 0 : -1}
												onclick={() => select(cc.name)}
												class={[
													'flex w-full cursor-pointer items-center gap-2 px-4 py-2 text-left text-sm transition-colors',
													active
														? 'bg-accent font-semibold text-accent-foreground'
														: 'hover:bg-muted'
												]}
											>
												{#if prefs.budgetLogos}
													<CostCentreLogo costCentre={cc} class="size-5" />
												{/if}
												<span class="min-w-0 flex-1 wrap-break-word">{cc.name}</span>
												{#if cc.blown_lines > 0}
													<TriangleAlert class="size-3.5 shrink-0 text-danger-text" />
												{/if}
											</button>
										</li>
									{/each}
								</ul>
							{/if}
						{/each}
						{#if list.length === 0}
							<p class="px-4 py-6 text-center text-sm text-muted-foreground">{$_('no_results')}</p>
						{/if}
					</nav>
				</Card>

				<div class="min-w-0 lg:min-h-0">
					<CostCentreDetail
						costCentre={selected}
						pinned={pinned.has(selected.name)}
						ontogglepin={() => togglePin(selected.name)}
						{blownOnly}
						user={data.user}
					/>
				</div>
			</div>
		{/if}
	</div>
</div>
