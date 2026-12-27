import { mockSalaryService } from '@/mocks/services/mockSalaryService';
import { SalaryService } from './types';

/**
 * The salary plan and payday reminder. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const salaryService: SalaryService = mockSalaryService;
