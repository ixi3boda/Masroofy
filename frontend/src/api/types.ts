import { CodeDelivery, UserProfile } from '@/types/auth';
import { ApiErrorDetails, FieldError } from '@/utils/errors';

/** Request and response bodies, as in docs/frontend-api/01…12. */

/** The error body every endpoint uses (docs/frontend-api/00 §5). */
export interface ApiErrorBody {
  timestamp?: string;
  status?: number;
  code?: string;
  message?: string;
  path?: string;
  fieldErrors?: FieldError[];
  details?: ApiErrorDetails;
}

/** Login (API 4) and refresh (API 5). */
export interface TokenResponse {
  accessToken: string;
  refreshToken: string;
  tokenType: 'Bearer';
  /** Access token lifetime in seconds. */
  expiresIn: number;
  user: UserProfile;
}

/** Register (API 1), `201`. */
export interface RegisterResponse {
  user: UserProfile;
  verification: CodeDelivery;
  verificationEmailSent: boolean;
}

/** Verify email (API 2), `200`. */
export interface VerifyEmailResponse {
  email: string;
  emailVerified: boolean;
}

/** Reset password (API 9), `200`. */
export interface MessageResponse {
  message: string;
}

/**
 * Home dashboard (API 11), `200`: the fields the app reads (all of them: docs/frontend-api/11-dashboard.md).
 * Money is a string, e.g. `"12450.00"`.
 */
export interface DashboardResponse {
  period: { month: string; label: string; timezone: string; asOf: string; currentMonth: boolean };
  baseCurrency: string;
  summary: { totalIncome: string; totalExpense: string; net: string };
  balance: {
    total: string;
    /** Largest `balanceInBase` first. */
    accounts: {
      id: string;
      name: string;
      type: 'cash' | 'card' | 'bank' | 'e_wallet';
      currency: string;
      balance: string;
      /** Absent when no exchange rate exists. */
      balanceInBase?: string;
    }[];
    unconvertedCurrencies: string[];
  };
  /** Absent when the user has no overall monthly budget. */
  budget?: { limit: string; spent: string; remaining: string; usedPercent: number; status: 'ON_TRACK' | 'NEAR_LIMIT' | 'OVER' };
  /** Newest first. */
  recentTransactions: {
    id: string;
    type: 'EXPENSE' | 'INCOME' | 'TRANSFER';
    title: string;
    note?: string;
    /** Absent for transfers. `key` is a `TransactionCategory`. */
    category?: { id: string; key: string; name: string };
    account: { id: string; name: string };
    /** Negative for expenses; absent for transfers. */
    signedAmount?: string;
    /** Local `YYYY-MM-DD` / `HH:mm`. */
    date: string;
    time: string;
  }[];
  badges: { pendingReview: number };
}

/** Add Transaction (API 14), request body. Money is a string, e.g. `"850.00"` (docs/frontend-api/12-add-transaction.md). */
export interface CreateTransactionRequest {
  /** One per draft; the same one again on Retry, so a retry never saves twice. */
  clientRequestId: string;
  type: 'EXPENSE' | 'INCOME';
  /** Positive, two decimals. */
  amount: string;
  title: string;
  /** A `TransactionCategory`. */
  categoryKey: string;
  /** `YYYY-MM-DD`, not in the future. */
  date: string;
  accountId: string;
  note?: string;
}

/** One income or expense (APIs 14 and 15): the same fields as the dashboard's recent transactions. */
export interface TransactionResponse {
  id: string;
  type: 'EXPENSE' | 'INCOME';
  title: string;
  note?: string;
  /** `key` is a `TransactionCategory`. */
  category?: { id: string; key: string; name: string };
  account: { id: string; name: string };
  amount: string;
  /** Negative for expenses. */
  signedAmount: string;
  currency: string;
  amountInBase: string;
  /** Local `YYYY-MM-DD` / `HH:mm` in the user's time zone. */
  date: string;
  time: string;
  /** How it was recorded: `manual`, or `sms` when confirmed from a bank SMS. */
  source: string;
}

/** API 15 — one page of the user's income and expenses, newest first. */
export interface TransactionPageResponse {
  items: TransactionResponse[];
  /** Absent on the last page. */
  nextCursor?: string;
}

/** An account a transaction can be recorded against (API 12), oldest first. */
export interface AccountResponse {
  id: string;
  name: string;
  type: 'cash' | 'card' | 'bank' | 'e_wallet';
  currency: string;
  cardLast4?: string;
}

/** SMS (API 16), request body: one bank or wallet SMS (docs/frontend-api/13-sms.md). */
export interface SmsParseRequest {
  /** Sender name shown on the phone, at most 60 characters. */
  sender?: string;
  /** The SMS text, 1–2000 characters. */
  body: string;
}

/** The SMS model's `type`; `direction` is `OUT` for money that left, `IN` for money that arrived, absent for `other`. */
export type SmsModelType =
  | 'debit'
  | 'credit'
  | 'transfer_out'
  | 'transfer_in'
  | 'atm_withdrawal'
  | 'bill_payment'
  | 'other';

export type PendingTransactionStatus = 'pending' | 'confirmed' | 'ignored';

/**
 * What the SMS model read. Money is a string with two decimals; fields the SMS lacks are absent. The app is EGP only,
 * so the SMS `currency` is not read.
 */
interface SmsReading {
  type?: SmsModelType;
  direction?: 'OUT' | 'IN';
  amount?: string;
  fee?: string;
  balanceAfter?: string;
  merchant?: string;
  channel?: string;
  /** `YYYY-MM-DD` / `HH:mm`, as written in the SMS. */
  date?: string;
  time?: string;
  accountLast4?: string;
  /** The user's account whose card ends with `accountLast4`, when exactly one does. */
  account?: { id: string; name: string };
  confidence: number;
}

/** API 16: `201` stored as pending (`id`); `200` not a transaction (`transaction: false`, no `id`) or already stored. */
export interface SmsParseResponse extends SmsReading {
  id?: string;
  status?: PendingTransactionStatus;
  transaction: boolean;
  /** Why a look-alike (OTP, declined payment, …) is not a transaction. */
  reason?: string;
}

/** APIs 17 and 20: one stored SMS and its review status. */
export interface PendingTransactionResponse extends SmsReading {
  id: string;
  status: PendingTransactionStatus;
  sender?: string;
  body: string;
  /** ISO instant: when the app sent the SMS. */
  receivedAt: string;
  /** ISO instant: when it was confirmed or ignored. */
  resolvedAt?: string;
}

/**
 * API 19 request: what the user checked on the review. The app always sends the EGP amount it shows, so the
 * backend's "SMS amount plus fee" default and its currency check never apply (docs/frontend-api/13-sms.md §19).
 */
export interface ConfirmPendingSmsRequest {
  categoryKey: string;
  type: 'EXPENSE' | 'INCOME';
  /** Two decimals, e.g. `"850.00"`. */
  amount: string;
  title: string;
  accountId: string;
  /** `YYYY-MM-DD`. */
  date: string;
}

/** API 19: `201` saved now, `200` saved before (the same transaction). */
export interface ConfirmPendingSmsResponse {
  pending: PendingTransactionResponse;
  transaction: TransactionResponse;
}

/** Voice parse (backend README "Voice entry"), request body: the user's words, typed or written by the speech recognizer. */
export interface VoiceParseRequest {
  /** 1–1000 characters, Egyptian Arabic, English or a mix. For speech, the recognizer's best guess. */
  text: string;
  /** `typed`: the app's text box (keyboard dictation included); `speech`: the speech recognizer wrote `text`. */
  source: 'typed' | 'speech';
  /** Speech only: the recognizer's other guesses, best first, at most 5. */
  alternatives?: string[];
  /** Speech only: the recognizer's confidence in `text`, 0–1. */
  speechConfidence?: number;
}

/** One transaction the voice model read. Absent fields were not heard. */
export interface VoiceParseItem {
  type: 'EXPENSE' | 'INCOME';
  /** Positive, two decimals; absent when no amount was heard. */
  amount?: string;
  /** `EGP`, `USD`, … */
  currency?: string;
  merchant?: string;
  /** A `TransactionCategory`: `otherIncome` for an income, `other` when unsure. */
  categoryKey?: string;
  /** `YYYY-MM-DD` in the user's time zone; absent when not said or in the future. */
  date?: string;
  time?: string;
  /** Words the model kept but could not place, e.g. "freelance work". */
  note?: string;
  /** Fields the user should check, with this API's names (`amount`, `date`, `categoryKey`, …). */
  needsReview: string[];
  confidence?: number;
}

/** Voice parse, `200`: the first transaction at the top level; several in one sentence also come in `items`. */
export interface VoiceParseResponse extends VoiceParseItem {
  transcript?: string;
  expenseCount?: number;
  items?: VoiceParseItem[];
}
