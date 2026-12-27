import { TransactionCategory, TransactionDraft, TransactionType } from './transaction';

/** The language the user records in: Egyptian Arabic (which also writes the English words mixed in) or English. */
export type VoiceLanguage = 'ar' | 'en';

/** What the speech recognizer made of a recording, beyond its best guess (the transcript). */
export interface VoiceSpeech {
  /** Its other guesses, best first: the voice model reads the one it understands best ("care four" → "Carrefour"). */
  alternatives: string[];
  /** 0–1; absent when the recognizer gives none. */
  confidence?: number;
}

/** The words of a recording, and what else the recognizer thought it heard. */
export interface VoiceHeard extends VoiceSpeech {
  transcript: string;
}

/** One transaction understood from a transcript, before the user reviews it. */
export interface VoiceInterpretation {
  type: TransactionType;
  /**
   * Positive amount in EGP. Absent when the amount was said in another currency: the user enters what was charged
   * in pounds on the review.
   */
  amount?: number;
  /** Merchant of an expense, or who an income came from; '' when not heard. */
  merchant: string;
  category: TransactionCategory;
  /** ISO calendar date, `YYYY-MM-DD`. */
  date: string;
  /** Account the merchant is usually paid from (or the income paid into), when known. */
  accountId?: string;
}

/** The review form of one heard transaction. */
export interface VoiceDraft extends TransactionDraft {
  type: TransactionType;
  /** Saved as a new transaction even though the same one is already recorded. */
  keepSeparate: boolean;
}
