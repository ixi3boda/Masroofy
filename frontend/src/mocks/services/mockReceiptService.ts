import { MOCK_FAILING_TITLE } from '@/mocks/data/transactions';
import { mockCameraPhoto, mockReceiptPhotos } from '@/mocks/data/receipts';
import { attachMockReceipt, mockTransactionService } from '@/mocks/services/mockTransactionService';
import { ReceiptService } from '@/services/types';
import { strings } from '@/strings';
import { AppError } from '@/utils/errors';

/**
 * Stand-in for the camera, the photo picker and text recognition: it never opens either. The camera
 * "captures" the sample Carrefour receipt and the picker offers one sample photo per review path.
 * Screens use `@/services/receiptService`, never this file.
 */

const READ_DELAY_MS = 1200;
const RESPONSE_DELAY_MS = 300;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const photos = [mockCameraPhoto, ...mockReceiptPhotos];
let failedLastAttach = false;

/** A receipt whose merchant is the QA title fails to attach on every other attempt, so Retry always works (05-09). */
const simulateFailure = (merchant: string) => {
  if (merchant.trim().toLowerCase() !== MOCK_FAILING_TITLE.toLowerCase()) return;
  failedLastAttach = !failedLastAttach;
  if (failedLastAttach) throw new AppError(strings.common.genericError);
};

export const mockReceiptService: ReceiptService = {
  getCameraPhoto: () => mockCameraPhoto,

  getPhotos: () => mockReceiptPhotos,

  async readReceipt(photoId) {
    await wait(READ_DELAY_MS);
    return photos.find((photo) => photo.id === photoId)?.receipt ?? null;
  },

  // Merchant names on receipts rarely match how the expense was titled, so the total and the day decide.
  findMatch: ({ total, date }) =>
    mockTransactionService.getTransactions().find((candidate) => candidate.amount === -total && candidate.date === date),

  async attachToTransaction(transactionId, receipt) {
    await wait(RESPONSE_DELAY_MS);
    simulateFailure(receipt.merchant);
    return attachMockReceipt(transactionId, receipt);
  },

  async saveAsExpense(input, receipt) {
    const created = await mockTransactionService.createTransaction(input);
    return attachMockReceipt(created.id, receipt);
  },
};
