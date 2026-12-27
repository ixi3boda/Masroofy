import { mockMarketsService } from '@/mocks/services/mockMarketsService';
import { MarketsService } from './types';

/**
 * Egyptian stock, index and gold quotes. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const marketsService: MarketsService = mockMarketsService;
