import { mockBudgets } from '@/mocks/data/planning';
import { MOCK_TODAY, mockTransactions } from '@/mocks/data/transactions';
import { mockDashboardService } from '@/mocks/services/mockDashboardService';
import { mockTransactionService } from '@/mocks/services/mockTransactionService';
import { BudgetService } from '@/services/types';
import { Budget, BudgetCategory, BudgetInput } from '@/types/planning';
import { Transaction } from '@/types/transaction';
import { getBudgetShare } from '@/utils/planning';

/**
 * In-memory category budgets, kept until the app reloads. Spending = the Figma
 * figures + whatever changed in the mock transactions of that category this
 * month, so a saved expense shows up here as it does on Home. The overall limit
 * is Home's. Screens use `@/services/budgetService`, never this file.
 */

const RESPONSE_DELAY_MS = 300;
const CURRENT_MONTH = MOCK_TODAY.slice(0, 7);

const wait = () => new Promise((resolve) => setTimeout(resolve, RESPONSE_DELAY_MS));

const spentIn = (list: Transaction[], category: BudgetCategory) =>
  list.reduce(
    (total, { amount, date, category: candidate }) =>
      amount < 0 && candidate === category && date.startsWith(CURRENT_MONTH) ? total - amount : total,
    0,
  );

/** The limits and alerts the user set; spending is worked out on every read. */
let budgets: Budget[] = mockBudgets;

const withSpending = (budget: Budget): Budget => {
  const change = spentIn(mockTransactionService.getTransactions(), budget.category) - spentIn(mockTransactions, budget.category);
  return { ...budget, spent: Math.max(budget.spent + change, 0) };
};

const toBudget = (input: BudgetInput): Budget => {
  const existing = budgets.find(({ category }) => category === input.category);
  return { ...input, spent: existing?.spent ?? 0 };
};

export const mockBudgetService: BudgetService = {
  getOverview() {
    const { totalExpense, budgetLimit } = mockDashboardService.getSummary();
    return {
      month: MOCK_TODAY,
      monthlyLimit: budgetLimit,
      spent: totalExpense,
      budgets: budgets.map(withSpending).sort((a, b) => getBudgetShare(b) - getBudgetShare(a)),
    };
  },

  getBudget(category) {
    const budget = budgets.find((candidate) => candidate.category === category);
    return budget && withSpending(budget);
  },

  async saveBudget(input) {
    await wait();
    const saved = toBudget(input);
    budgets = budgets.some(({ category }) => category === input.category)
      ? budgets.map((budget) => (budget.category === input.category ? saved : budget))
      : [...budgets, saved];
    return withSpending(saved);
  },
};
