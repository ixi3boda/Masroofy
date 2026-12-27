import { BudgetCategory } from '@/types/planning';
import { TransactionCategory } from '@/types/transaction';

/** Display names for transaction and budget categories. */
export const categoryStrings: Record<TransactionCategory | BudgetCategory, string> = {
  groceries: 'Groceries',
  transport: 'Transport',
  bills: 'Bills',
  rent: 'Rent',
  dining: 'Dining',
  health: 'Health',
  shopping: 'Shopping',
  entertainment: 'Entertainment',
  other: 'Other',
  salary: 'Salary',
  freelance: 'Freelance',
  investment: 'Investment',
  gift: 'Gift',
  refund: 'Refund',
  otherIncome: 'Other Income',
};
