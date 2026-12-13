/**
 * Shared cache of GOrdian's cost centres, each holding its secondary cost centres
 * and budget lines, fetched once in a single request.
 */
import type { CostCentre } from '#lib/api/types.ts';
import { api } from '#lib/api/index.ts';
import { cached } from '#lib/api/util.ts';
import { failed } from '#lib/stores/alerts.ts';
import { _ } from 'svelte-i18n';
import { get } from 'svelte/store';

const tree = cached(() => api.budget.tree());

export const budget = {
	tree,
	/** Like `tree`, but shows why it failed and resolves to none, so budget fields don't keep loading. */
	costCentres: (): Promise<CostCentre[]> =>
		tree().catch((e) => {
			failed(e, get(_)('budget.load_error'));
			return [];
		}),
	/** Starts fetching so later lookups resolve instantly. */
	preload() {
		tree().catch(() => {});
	}
};
