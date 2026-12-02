import type { IconName } from '@components/atoms/Icon';
import type { ProgressBarTone } from '@components/atoms/ProgressBar';
import { CATEGORY_ICONS } from '@/constants/categories';
import { strings } from '@/strings';
import { Budget, SalaryPlan, SavingsGoal } from '@/types/planning';
import { formatCurrency, formatMonthYear, formatPercent } from './formatters';

const budgetCopy = strings.planning.budgets;

/** Share of the limit spent, e.g. 0.75 (above 1 when over budget). */
export const getBudgetShare = ({ spent, limit }: Pick<Budget, 'spent' | 'limit'>): number =>
  limit > 0 ? spent / limit : 0;

export type BudgetStatus = 'within' | 'fullyUsed' | 'over';

export const getBudgetStatus = ({ spent, limit }: Pick<Budget, 'spent' | 'limit'>): BudgetStatus =>
  spent > limit ? 'over' : spent === limit ? 'fullyUsed' : 'within';

/** The spending, in EGP, at which the threshold alert fires: 80% of 4,000 → 3,200. */
export const getThresholdAmount = ({ limit, thresholdPercent }: Pick<Budget, 'limit' | 'thresholdPercent'>): number =>
  Math.round(limit * thresholdPercent) / 100;

export const getBudgetTone = (budget: Pick<Budget, 'spent' | 'limit'>): ProgressBarTone =>
  getBudgetStatus(budget) === 'over' ? 'danger' : 'brand';

/** A saved budget as a card: its spending bar, then its settings as detail lines (07-08, 07-09). */
export const toBudgetSummary = (budget: Budget, month: string) => {
  const share = getBudgetShare(budget);
  const details = [
    { label: budgetCopy.monthlyBudget, value: formatCurrency(budget.limit) },
    {
      label: budgetCopy.alertThreshold,
      value: budgetCopy.thresholdValue(budget.thresholdPercent, formatCurrency(getThresholdAmount(budget))),
    },
  ];
  if (budget.weeklyLimit) details.push({ label: budgetCopy.weeklyGuide, value: formatCurrency(budget.weeklyLimit) });

  return {
    card: {
      icon: CATEGORY_ICONS[budget.category],
      title: strings.categories[budget.category],
      subtitle: budgetCopy.periodStatus(formatMonthYear(month), budgetCopy.status[getBudgetStatus(budget)]),
      summaryLabel: budgetCopy.currentSpending,
      summaryValue: budgetCopy.spendingValue(formatCurrency(budget.spent), formatPercent(share)),
      progress: share,
      tone: getBudgetTone(budget),
    },
    details,
  };
};

/** `YYYY-MM-DD` of the first day `months` months after the month of `isoDate`. */
const addMonths = (isoDate: string, months: number): string => {
  const date = new Date(Date.UTC(Number(isoDate.slice(0, 4)), Number(isoDate.slice(5, 7)) - 1 + months, 1));
  return date.toISOString().slice(0, 10);
};

const withDay = (monthStart: string, day: number) => `${monthStart.slice(0, 8)}${String(day).padStart(2, '0')}`;

/** The first payday on or after both `today` and the plan's start date. */
export const getNextPayday = ({ payday, startDate }: Pick<SalaryPlan, 'payday' | 'startDate'>, today: string): string => {
  const from = startDate > today ? startDate : today;
  const thisMonth = withDay(from, payday);
  return thisMonth >= from ? thisMonth : withDay(addMonths(from, 1), payday);
};

/** Whole months from the month of `from` to the month of `to`: Oct → Apr next year = 6. */
const monthsBetween = (from: string, to: string) =>
  (Number(to.slice(0, 4)) - Number(from.slice(0, 4))) * 12 + Number(to.slice(5, 7)) - Number(from.slice(5, 7));

export interface GoalPlan {
  remaining: number;
  /** Suggested amount to plan each month, in EGP. */
  monthly: number;
  /** First day of each planned month, from the month after `today`. */
  months: string[];
}

/**
 * How to plan what is left of a goal: spread to the target date, or at the goal's
 * monthly amount when it has no date. `null` once nothing is left or there is no plan.
 */
export const getGoalPlan = ({ target, saved, targetDate, monthlyAmount }: SavingsGoal, today: string): GoalPlan | null => {
  const remaining = Math.max(target - saved, 0);
  if (remaining === 0) return null;

  let count: number;
  if (targetDate) count = Math.max(monthsBetween(today, targetDate), 1);
  else if (monthlyAmount) count = Math.ceil(remaining / monthlyAmount);
  else return null;

  return {
    remaining,
    monthly: targetDate || !monthlyAmount ? Math.ceil(remaining / count) : monthlyAmount,
    months: Array.from({ length: count }, (_, index) => addMonths(today, index + 1)),
  };
};

/** A goal's icon, picked from its name; a piggy bank when nothing matches. */
const GOAL_ICONS: { pattern: RegExp; icon: IconName }[] = [
  { pattern: /emergency|safety|rainy/i, icon: 'shield-check' },
  { pattern: /laptop|computer|phone|device/i, icon: 'laptop' },
  { pattern: /home|house|flat|apartment/i, icon: 'home' },
];

export const getGoalIcon = (name: string): IconName =>
  GOAL_ICONS.find(({ pattern }) => pattern.test(name))?.icon ?? 'piggy-bank';
