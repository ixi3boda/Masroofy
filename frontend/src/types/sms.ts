import { TransactionCategory, TransactionType } from './transaction';

/**
 * purchase = money spent (a card payment, a bill, a transfer out) · income = money received · withdrawal = cash
 * withdrawal or transfer between the user's own funds (not spending by default).
 */
export type BankMessageKind = 'purchase' | 'income' | 'withdrawal';

/** new = waiting for review · reviewed = saved, or linked to an existing record · ignored = dismissed by the user. */
export type BankMessageStatus = 'new' | 'reviewed' | 'ignored';

/** An account the app tracks balances for, e.g. "CIB debit •4821" or "Cash". */
export interface TrackingAccount {
  id: string;
  /** Full name for pickers and review fields, e.g. "CIB debit •4821". */
  label: string;
  /** Compact name for record summaries, e.g. "CIB •4821". */
  shortLabel: string;
  /** Last four digits of the linked card, when there is one. */
  cardLast4?: string;
}

/** An existing transaction that has the same amount, merchant, card and day as the message. */
export interface BankMessageMatch {
  transactionId: string;
  merchant: string;
  category: TransactionCategory;
  account: TrackingAccount;
}

/** One bank SMS the user pasted or shared. The source text is read-only. */
export interface BankMessage {
  id: string;
  /** Sender bank, e.g. "CIB". */
  bank: string;
  /** Local Cairo time, `YYYY-MM-DDTHH:mm`. */
  receivedAt: string;
  body: string;
  /** Positive amount in EGP. */
  amount: number;
  kind: BankMessageKind;
  status: BankMessageStatus;
  /** Merchant as written in the SMS, e.g. "CARREFOUR". Withdrawals have none. */
  merchant?: string;
  cardLast4?: string;
  suggestedCategory?: TransactionCategory;
  match?: BankMessageMatch;
  /** When the user linked it (ISO time); set once `status` is `reviewed`. */
  reviewedAt?: string;
}

/** What the user checked on the review (04-06), saved as an expense or an income. */
export interface BankMessageSave {
  type: TransactionType;
  category: TransactionCategory;
  /** Positive amount in EGP. */
  amount: number;
  title: string;
  accountId: string;
  /** `YYYY-MM-DD`. */
  date: string;
}

/** The SMS screens' review routes; which one a message opens is decided by its kind and match. */
export type BankMessageReview = 'match' | 'unmatched' | 'withdrawal';
