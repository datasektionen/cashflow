import type { ApiClient } from '#lib/api/client.ts';
import type {
	BudgetLine,
	CostCentre,
	CostCentreSummary,
	PaginatedResponse
} from '#lib/api/types.ts';

export class BudgetAPI {
	constructor(private apiClient: ApiClient) {}

	listBudgetLines(
		page: number,
		perPage: number,
		filter?: { active?: boolean; secondary_cost_centre?: number }
	): Promise<PaginatedResponse<BudgetLine>> {
		return this.apiClient.list('/budget-lines/', { page, per_page: perPage, ...filter });
	}

	/** Every cost centre with its secondary cost centres and budget lines. */
	tree(): Promise<CostCentre[]> {
		return this.apiClient.get<CostCentre[]>('/cost-centres/tree/');
	}

	getBudgetLine(id: number): Promise<BudgetLine> {
		return this.apiClient.get<BudgetLine>(`/budget-lines/${id}/`);
	}

	retrieveCostCentre(id: number, year?: number): Promise<CostCentre> {
		return this.apiClient.get<CostCentre>(`/cost-centres/${id}`, year ? { year } : undefined);
	}

	summary(year: number): Promise<CostCentreSummary[]> {
		return this.apiClient.get<CostCentreSummary[]>('/cost-centres/summary/', { year });
	}
}
