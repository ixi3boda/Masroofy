/**
 * Everything fake lives under `src/mocks`: seed data in `data/`, in-memory
 * service implementations in `services/`. Screens reach mocks only through
 * `src/services/*`, except for on-screen QA hints (demo login, test code).
 */
export { MOCK_TEST_ACCOUNTS, MOCK_VERIFICATION_CODE } from './data/authAccounts';
export type { MockTestAccount } from './data/authAccounts';
export { mockDashboardSummary } from './data/dashboard';
export { mockCurrentMonthCategories, mockPreviousMonth } from './data/insights';
export { mockGold21kHistory, mockMarketSnapshot } from './data/markets';
export { mockBudgets, mockSalaryPlan, mockSavingsGoals } from './data/planning';
export { mockCameraPhoto, mockReceiptPhotos } from './data/receipts';
export { mockBankMessages, mockSharedMessageText, mockTrackingAccounts } from './data/smsMessages';
export {
  MOCK_SEVERAL_AFTER_SECONDS,
  MOCK_SPEECH_AFTER_SECONDS,
  mockVoiceLevels,
  mockVoiceMerchants,
  mockVoiceSample,
  mockVoiceSeveralSample,
} from './data/voice';
export { MOCK_FAILING_TITLE, MOCK_TODAY, mockRecentSearches, mockTransactions } from './data/transactions';
export { mockAuthService } from './services/mockAuthService';
export { mockBudgetService } from './services/mockBudgetService';
export { mockDashboardService } from './services/mockDashboardService';
export { mockInsightsService } from './services/mockInsightsService';
export { mockMarketsService } from './services/mockMarketsService';
export { mockReceiptService } from './services/mockReceiptService';
export { mockSalaryService } from './services/mockSalaryService';
export { mockSavingsService } from './services/mockSavingsService';
export { mockSmsService } from './services/mockSmsService';
export { mockTransactionService } from './services/mockTransactionService';
export { mockVoiceService } from './services/mockVoiceService';
