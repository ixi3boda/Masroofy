import type { IconName } from '@components/atoms/Icon';
import { BudgetCategory } from '@/types/planning';
import { ExpenseCategory, IncomeCategory, TransactionCategory, TransactionType } from '@/types/transaction';

const EXPENSE_CATEGORIES: ExpenseCategory[] = [
  'groceries',
  'transport',
  'bills',
  'rent',
  'dining',
  'health',
  'shopping',
  'other',
];

const INCOME_CATEGORIES: IncomeCategory[] = ['salary', 'freelance', 'investment', 'gift', 'refund', 'otherIncome'];

/** The categories of each transaction type, in picker order. */
export const CATEGORIES: Record<TransactionType, TransactionCategory[]> = {
  expense: EXPENSE_CATEGORIES,
  income: INCOME_CATEGORIES,
};

export const CATEGORY_ICONS: Record<TransactionCategory | BudgetCategory, IconName> = {
  groceries: 'groceries',
  transport: 'transport',
  bills: 'bills',
  rent: 'rent',
  dining: 'dining',
  health: 'health',
  shopping: 'shopping',
  entertainment: 'entertainment',
  other: 'other',
  salary: 'salary',
  freelance: 'laptop',
  investment: 'trending-up',
  gift: 'piggy-bank',
  refund: 'transfer',
  otherIncome: 'other',
};

/** What a budget can be set for, in picker order: every expense category plus planning-only ones. */
export const BUDGET_CATEGORIES: BudgetCategory[] = [...EXPENSE_CATEGORIES, 'entertainment'];

/** Costs that are the same every month; insights point at the largest of the others as the one to watch. */
export const FIXED_COST_CATEGORIES: (TransactionCategory | BudgetCategory)[] = ['rent', 'bills'];
