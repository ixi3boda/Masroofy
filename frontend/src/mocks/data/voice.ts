import { ExpenseCategory } from '@/types/transaction';
import { VoiceLanguage } from '@/types/voice';

/** The phrase the mock "hears" in each language: the Uber expense already recorded on 28 Oct (06-04 → 06-06). QA-only. */
export const mockVoiceSamples: Record<VoiceLanguage, string> = {
  en: 'I spent 120 pounds on Uber today',
  'ar-EG': 'صرفت 120 جنيه على أوبر النهارده',
};

/** Seconds of recording before the sample is heard: stopping earlier gives "no speech" (06-07). QA-only. */
export const MOCK_SPEECH_AFTER_SECONDS = 2;

/** Merchants the mock recognises, in English or Egyptian Arabic, with the account they are usually paid from. QA-only. */
export const mockVoiceMerchants: {
  pattern: RegExp;
  merchant: string;
  category: ExpenseCategory;
  accountId?: string;
}[] = [
  { pattern: /uber|أوبر/i, merchant: 'Uber', category: 'transport', accountId: 'cash' },
  { pattern: /carrefour|كارفور/i, merchant: 'Carrefour', category: 'groceries', accountId: 'cib-4821' },
  { pattern: /vodafone|فودافون/i, merchant: 'Vodafone', category: 'bills' },
  { pattern: /talabat|طلبات/i, merchant: 'Talabat', category: 'dining' },
];

/** Microphone levels of the Figma waveform (06-02); the mock rolls them along while recording. QA-only. */
export const mockVoiceLevels = [0.2, 0.35, 0.25, 0.5, 0.7, 0.45, 0.85, 0.6, 0.4, 0.75, 1, 0.55, 0.8, 0.45, 0.65, 0.3, 0.4];
