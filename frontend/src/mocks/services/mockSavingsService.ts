import { mockSavingsGoals } from '@/mocks/data/planning';
import { SavingsService } from '@/services/types';
import { strings } from '@/strings';
import { AppError } from '@/utils/errors';

/**
 * In-memory savings goals, kept until the app reloads. Every write replaces the
 * list, so readers can compare by reference. Screens use `@/services/savingsService`.
 */

const RESPONSE_DELAY_MS = 300;

let goals = mockSavingsGoals;
let nextId = 1;

export const mockSavingsService: SavingsService = {
  getGoals: () => goals,

  getGoal: (id) => goals.find((goal) => goal.id === id),

  async saveGoal(input, id) {
    await new Promise((resolve) => setTimeout(resolve, RESPONSE_DELAY_MS));
    if (!id) {
      const created = { ...input, id: `goal-${nextId++}`, saved: 0 };
      goals = [...goals, created];
      return created;
    }
    const existing = goals.find((goal) => goal.id === id);
    if (!existing) throw new AppError(strings.common.genericError);
    const updated = { ...existing, ...input };
    goals = goals.map((goal) => (goal.id === id ? updated : goal));
    return updated;
  },
};
