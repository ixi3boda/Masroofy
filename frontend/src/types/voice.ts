import { ExpenseCategory } from './transaction';

/** What was understood from a transcript, before the user reviews it. */
export interface VoiceInterpretation {
  /** Positive amount in EGP. */
  amount: number;
  merchant: string;
  category: ExpenseCategory;
  /** ISO calendar date, `YYYY-MM-DD`. */
  date: string;
  /** Account the merchant is usually paid from, when known. */
  accountId?: string;
}

