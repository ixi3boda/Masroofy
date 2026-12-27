import { mockSavingsService } from '@/mocks/services/mockSavingsService';
import { SavingsService } from './types';

/**
 * Savings goals. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const savingsService: SavingsService = mockSavingsService;
