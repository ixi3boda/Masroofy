import { TransactionCategory } from '@/types/transaction';

/** The phrase the mock "hears": the Uber expense already recorded on 28 Oct (06-04 → 06-06). QA-only. */
export const mockVoiceSample = 'I spent 120 pounds on Uber today';

/**
 * Heard when the recording runs on: three transactions in one go, an expense ready to save, an income
 * and an expense with no account yet (06-08 → 06-09). QA-only.
 */
export const mockVoiceSeveralSample = 'I paid 100 at Carrefour, got 200 from freelance work and spent another 500 on Talabat';

/** Seconds of recording before the sample is heard: stopping earlier gives "no speech" (06-07). QA-only. */
export const MOCK_SPEECH_AFTER_SECONDS = 2;

/** Seconds of recording before the three-transaction sample replaces the single one. QA-only. */
export const MOCK_SEVERAL_AFTER_SECONDS = 6;

/**
 * Merchants and income sources the mock recognises, in English or Egyptian Arabic, with the account
 * they are usually paid from or into. QA-only.
 */
export const mockVoiceMerchants: {
  pattern: RegExp;
  merchant: string;
  category: TransactionCategory;
  accountId?: string;
}[] = [
  { pattern: /uber|أوبر/i, merchant: 'Uber', category: 'transport', accountId: 'cash' },
  { pattern: /carrefour|كارفور/i, merchant: 'Carrefour', category: 'groceries', accountId: 'cib-4821' },
  { pattern: /vodafone|فودافون/i, merchant: 'Vodafone', category: 'bills' },
  { pattern: /talabat|طلبات/i, merchant: 'Talabat', category: 'dining' },
  { pattern: /freelance|فريلانس/i, merchant: 'Freelance work', category: 'freelance', accountId: 'cib-4821' },
  { pattern: /salary|مرتب|راتب/i, merchant: 'Salary', category: 'salary', accountId: 'cib-4821' },
];

/** Microphone levels of the Figma waveform (06-02); the mock rolls them along while recording. QA-only. */
export const mockVoiceLevels = [0.2, 0.35, 0.25, 0.5, 0.7, 0.45, 0.85, 0.6, 0.4, 0.75, 1, 0.55, 0.8, 0.45, 0.65, 0.3, 0.4];
