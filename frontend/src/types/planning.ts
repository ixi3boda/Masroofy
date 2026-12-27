import { ExpenseCategory } from './transaction';

/** Budgets cover the expense categories, plus planning-only ones no transaction is filed under yet. */
export type BudgetCategory = ExpenseCategory | 'entertainment';

/** Alerts a budget can send; all of them are planning reminders only. */
export interface BudgetAlerts {
  /** When spending reaches `thresholdPercent` of the limit. */
  threshold: boolean;
  /** Sunday at 09:00 Cairo. */
  weeklyReminder: boolean;
  /** When spending may exceed the plan. */
  forecast: boolean;
}

export interface Budget {
  category: BudgetCategory;
  /** Monthly limit in EGP. */
  limit: number;
  /** This month's spending in the category, in EGP. */
  spent: number;
  /** 1–100. */
  thresholdPercent: number;
  /** Optional weekly guide in EGP; `null` when off. */
  weeklyLimit: number | null;
  alerts: BudgetAlerts;
}

/** The fields a user sets when creating or editing a budget. */
export type BudgetInput = Pick<Budget, 'category' | 'limit' | 'thresholdPercent' | 'weeklyLimit' | 'alerts'>;

export interface BudgetOverview {
  /** ISO date inside the budgeted month, e.g. "2026-10-28". */
  month: string;
  /** The overall monthly spending limit in EGP. */
  monthlyLimit: number;
  /** Everything spent this month, in EGP. */
  spent: number;
  /** Highest share used first. */
  budgets: Budget[];
}

export type SalaryFrequency = 'monthly';

/** A recurring salary plan with its payday reminder. It never records income by itself. */
export interface SalaryPlan {
  /** In EGP. */
  amount: number;
  frequency: SalaryFrequency;
  /** Day of the month, 1–28. */
  payday: number;
  accountId: string;
  /** ISO calendar date, `YYYY-MM-DD`. */
  startDate: string;
  reminder: boolean;
}

/** A savings goal earmarks part of the tracked funds; no money is moved. */
export interface SavingsGoal {
  id: string;
  name: string;
  /** In EGP. */
  target: number;
  /** Already earmarked, in EGP. */
  saved: number;
  /** ISO calendar date, `YYYY-MM-DD`; goals without a date plan by `monthlyAmount`. */
  targetDate?: string;
  monthlyAmount?: number;
}

/** The fields a user sets when creating or editing a goal. */
export type SavingsGoalInput = Pick<SavingsGoal, 'name' | 'target' | 'targetDate' | 'monthlyAmount'>;
