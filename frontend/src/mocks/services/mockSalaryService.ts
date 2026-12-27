import { mockSalaryPlan } from '@/mocks/data/planning';
import { mockTrackingAccounts } from '@/mocks/data/smsMessages';
import { SalaryService } from '@/services/types';

/** In-memory salary plan, kept until the app reloads. It never records income. Screens use `@/services/salaryService`. */

const RESPONSE_DELAY_MS = 300;

let plan = mockSalaryPlan;

export const mockSalaryService: SalaryService = {
  getPlan: () => plan,

  getAccounts: () => mockTrackingAccounts,

  async savePlan(next) {
    await new Promise((resolve) => setTimeout(resolve, RESPONSE_DELAY_MS));
    plan = next;
    return plan;
  },
};
