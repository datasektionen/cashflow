import type { PageLoad } from './$types';
import { API } from '#lib/api/index.ts';
import { API_URL } from '#lib/config.ts';

export const load: PageLoad = async ({ fetch }) => {
	// Awaited so the server renders the list; null shows the load error in the page
	const summary = await new API(API_URL, fetch).budget.summary().catch(() => null);
	return { summary, title_key: 'budget.title', ownHeader: true };
};
