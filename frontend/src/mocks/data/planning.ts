import { Budget, SalaryPlan, SavingsGoal } from '@/types/planning';

/** The salary plan of 07-01: EGP 30,000 into CIB on the 1st, matching October's salary on Home. QA-only. */
export const mockSalaryPlan: SalaryPlan = {
  amount: 30000,
  frequency: 'monthly',
  payday: 1,
  accountId: 'cib-4821',
  startDate: '2026-10-01',
  reminder: true,
};

const DEFAULT_ALERTS = { threshold: true, weeklyReminder: false, forecast: true };

/**
 * The category budgets of 07-05. `spent` is October spending before any change
 * to the mock transactions; together it is Home's EGP 12,450. QA-only.
 */
export const mockBudgets: Budget[] = [
  { category: 'rent', limit: 5000, spent: 5000, thresholdPercent: 80, weeklyLimit: null, alerts: DEFAULT_ALERTS },
  {
    category: 'groceries',
    limit: 4000,
    spent: 3000,
    thresholdPercent: 80,
    weeklyLimit: 1000,
    alerts: { threshold: true, weeklyReminder: true, forecast: true },
  },
  { category: 'bills', limit: 2500, spent: 1800, thresholdPercent: 80, weeklyLimit: null, alerts: DEFAULT_ALERTS },
  { category: 'transport', limit: 2000, spent: 1200, thresholdPercent: 80, weeklyLimit: null, alerts: DEFAULT_ALERTS },
  { category: 'dining', limit: 2000, spent: 1000, thresholdPercent: 80, weeklyLimit: null, alerts: DEFAULT_ALERTS },
  { category: 'other', limit: 2500, spent: 450, thresholdPercent: 80, weeklyLimit: null, alerts: DEFAULT_ALERTS },
];

/** The savings goals of 07-11: EGP 9,000 earmarked in total. QA-only. */
export const mockSavingsGoals: SavingsGoal[] = [
  { id: 'goal-emergency', name: 'Emergency fund', target: 12000, saved: 3000, targetDate: '2027-04-30' },
  { id: 'goal-laptop', name: 'Laptop', target: 24000, saved: 6000, monthlyAmount: 2000 },
];
