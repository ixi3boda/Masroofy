import { useCallback, useMemo } from 'react';
import { salaryService } from '@/services/salaryService';
import { transactionService } from '@/services/transactionService';
import { SalaryPlanDraft, useSalaryPlanDraftStore } from '@/store/salaryPlanDraftStore';
import { formatNumber } from '@/utils/formatters';

/** The saved plan as a form, or a monthly plan into the first account from today when there is none. */
const savedDraft = (): SalaryPlanDraft => {
  const plan = salaryService.getPlan();
  if (plan) return { ...plan, amount: formatNumber(plan.amount) };
  return {
    amount: '',
    frequency: 'monthly',
    payday: 1,
    accountId: salaryService.getAccounts()[0]?.id ?? '',
    startDate: transactionService.getToday(),
    reminder: true,
  };
};

/**
 * The salary plan being edited, shared by Salary Setup and Salary Schedule, and a stable
 * `update`. Until something changes it is the saved plan, so a deep link opens filled in.
 */
export const useSalaryDraft = () => {
  const stored = useSalaryPlanDraftStore((state) => state.draft);
  const draft = useMemo(() => stored ?? savedDraft(), [stored]);

  const update = useCallback((changes: Partial<SalaryPlanDraft>) => {
    const { draft: current, setDraft } = useSalaryPlanDraftStore.getState();
    setDraft({ ...(current ?? savedDraft()), ...changes });
  }, []);

  return [draft, update] as const;
};
