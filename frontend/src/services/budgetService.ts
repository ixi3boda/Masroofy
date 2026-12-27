import { mockBudgetService } from '@/mocks/services/mockBudgetService';
import { BudgetService } from './types';

/**
 * Category budgets and alerts. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const budgetService: BudgetService = mockBudgetService;
