import { redirect } from '@sveltejs/kit';
import type { LayoutServerLoad } from './$types';
import { parsePreferences } from '#lib/preferences.svelte.ts';

export const load: LayoutServerLoad = ({ locals, url, cookies, untrack }) => {
	// Untracked so client-side navigation doesn't wait on the server to check the session again
	const login = untrack(() => url.pathname === '/login');
	if (!locals.user && !login) {
		throw redirect(303, '/login');
	}
	if (locals.user && login) {
		throw redirect(303, '/');
	}
	return {
		user: locals.user,
		preferences: parsePreferences(cookies.get('preferences'))
	};
};
