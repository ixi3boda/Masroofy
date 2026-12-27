import { mockCurrentMonthCategories, mockPreviousMonth } from '@/mocks/data/insights';
import { MOCK_TODAY, mockTransactions } from '@/mocks/data/transactions';
import { mockDashboardService } from '@/mocks/services/mockDashboardService';
import { mockTransactionService } from '@/mocks/services/mockTransactionService';
import { InsightsService } from '@/services/types';
import { CategorySpending, MonthlySpending } from '@/types/insights';
import { Transaction } from '@/types/transaction';
import { addMonths } from '@/utils/dates';

/**
 * September is fixed sample data; October follows Home's totals, and each category = the Figma
 * figure + whatever changed in the mock transactions of that category this month (as budgets do).
 * Screens use `@/services/insightsService`, never this file.
 */

const CURRENT_MONTH = addMonths(MOCK_TODAY, 0);

/** This month's spending per category in `list`. */
const spendingByCategory = (list: Transaction[]) => {
  const totals = new Map<string, number>();
  list.forEach(({ amount, date, category }) => {
    if (amount < 0 && date.startsWith(CURRENT_MONTH.slice(0, 7))) totals.set(category, (totals.get(category) ?? 0) - amount);
  });
  return totals;
};

const currentCategories = (): CategorySpending[] => {
  const now = spendingByCategory(mockTransactionService.getTransactions());
  const before = spendingByCategory(mockTransactions);
  const change = (category: string) => (now.get(category) ?? 0) - (before.get(category) ?? 0);

  const known = mockCurrentMonthCategories.map(({ category, amount }) => ({ category, amount: amount + change(category) }));
  // An expense in a category October had none of yet, e.g. Health.
  const added = [...now.keys()]
    .filter((category) => !mockCurrentMonthCategories.some((slice) => slice.category === category))
    .map((category) => ({ category, amount: change(category) }) as CategorySpending);

  return [...known, ...added].filter(({ amount }) => amount > 0).sort((a, b) => b.amount - a.amount);
};

export const mockInsightsService: InsightsService = {
  getMonths(): MonthlySpending[] {
    const { totalSalary, totalExpense } = mockDashboardService.getSummary();
    return [
      mockPreviousMonth,
      { month: CURRENT_MONTH, income: totalSalary, expenses: totalExpense, categories: currentCategories() },
    ];
  },
};
