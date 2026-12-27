import { mockReceiptService } from '@/mocks/services/mockReceiptService';
import { ReceiptService } from './types';

/**
 * Receipt capture and text recognition. The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const receiptService: ReceiptService = mockReceiptService;
