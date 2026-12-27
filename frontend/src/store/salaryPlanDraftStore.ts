import { create } from 'zustand';
import { SalaryPlan } from '@/types/planning';

/** The salary form as typed: the amount stays text until it is saved. */
export interface SalaryPlanDraft extends Omit<SalaryPlan, 'amount'> {
  amount: string;
}

interface SalaryPlanDraftState {
  /** `null` while nothing was changed: the form then shows the saved plan. */
  draft: SalaryPlanDraft | null;
  setDraft: (draft: SalaryPlanDraft | null) => void;
}

/** What is typed in Salary Setup, shared with the Salary Schedule screen pushed on top of it. */
export const useSalaryPlanDraftStore = create<SalaryPlanDraftState>((set) => ({
  draft: null,
  setDraft: (draft) => set({ draft }),
}));
