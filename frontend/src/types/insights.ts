import { BudgetCategory } from './planning';
import { ExpenseCategory } from './transaction';

export interface CategorySpending {
  category: ExpenseCategory | BudgetCategory;
  /** Positive amount in EGP. */
  amount: number;
}

/** One month's income, spending and where the spending went. */
export interface MonthlySpending {
  /** First day of the month, `YYYY-MM-01`. */
  month: string;
  income: number;
  expenses: number;
  /** Largest first; together they make `expenses`. */
  categories: CategorySpending[];
}
