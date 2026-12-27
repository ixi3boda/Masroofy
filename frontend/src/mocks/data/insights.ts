import { MonthlySpending } from '@/types/insights';

/** September 2026 of the "08 / Insights & Reports" frames: the month October is compared with. QA-only. */
export const mockPreviousMonth: MonthlySpending = {
  month: '2026-09-01',
  income: 30000,
  expenses: 14000,
  categories: [
    { category: 'rent', amount: 5000 },
    { category: 'groceries', amount: 3600 },
    { category: 'bills', amount: 2000 },
    { category: 'transport', amount: 1500 },
    { category: 'dining', amount: 1400 },
    { category: 'other', amount: 500 },
  ],
};

/**
 * Where October's EGP 12,450 went before any change to the mock transactions (08-01). Income and the
 * total follow Home; these shares follow the mock transactions the way category budgets do. QA-only.
 */
export const mockCurrentMonthCategories: MonthlySpending['categories'] = [
  { category: 'rent', amount: 5000 },
  { category: 'groceries', amount: 3000 },
  { category: 'bills', amount: 1800 },
  { category: 'transport', amount: 1200 },
  { category: 'dining', amount: 1000 },
  { category: 'other', amount: 450 },
];
