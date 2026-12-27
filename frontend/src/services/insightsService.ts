import { mockInsightsService } from '@/mocks/services/mockInsightsService';
import { InsightsService } from './types';

/**
 * Monthly spending reports. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const insightsService: InsightsService = mockInsightsService;
