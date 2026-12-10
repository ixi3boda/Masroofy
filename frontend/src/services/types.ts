import {
  CodeDelivery,
  PasswordResetRequest,
  ResetPasswordInput,
  ResetTokenGrant,
  SignUpInput,
  SignUpResult,
  UserProfile,
} from '@/types/auth';
import { DashboardSummary } from '@/types/dashboard';
import { MonthlySpending } from '@/types/insights';
import { GoldKarat, HistoryRange, MarketSnapshot, PriceHistory } from '@/types/markets';
import {
  Budget,
  BudgetCategory,
  BudgetInput,
  BudgetOverview,
  SalaryPlan,
  SavingsGoal,
  SavingsGoalInput,
} from '@/types/planning';
import { BankMessage, BankMessageReview, BankMessageSave, TrackingAccount } from '@/types/sms';
import { ReceiptPhoto, ScannedReceipt } from '@/types/receipt';
import { Transaction, TransactionInput, TransactionReceipt } from '@/types/transaction';
import { VoiceHeard, VoiceInterpretation, VoiceLanguage, VoiceSpeech } from '@/types/voice';

/**
 * The auth contract every implementation follows (mock and API), so screens
 * behave the same whichever source `EXPO_PUBLIC_AUTH_SOURCE` picks. Failures
 * throw `ApiError` with the backend's `code` (docs/frontend-api/01…10).
 */
export interface AuthService {
  /** API 1. The user is not signed in afterwards: they verify the email, then log in. */
  signUp(input: SignUpInput): Promise<SignUpResult>;
  /** API 2. No tokens: the next step is Login. */
  verifySignUpCode(email: string, code: string): Promise<{ email: string }>;
  /** API 3. */
  resendSignUpCode(email: string): Promise<CodeDelivery>;
  /** API 4. Keeps the tokens internally and returns the profile. */
  logIn(email: string, password: string): Promise<UserProfile>;
  /** API 5 at app start: the stored session's profile, or `null` when there is none or it is over. */
  restoreSession(): Promise<UserProfile | null>;
  /** API 6. Never throws; always clears the local session. */
  logOut(): Promise<void>;
  /** API 7. */
  requestPasswordReset(email: string): Promise<PasswordResetRequest>;
  /** API 7, from the "Resend" button on the reset-code screen. */
  resendResetCode(email: string): Promise<CodeDelivery>;
  /** API 8. */
  verifyResetCode(email: string, code: string): Promise<ResetTokenGrant>;
  /** API 9. Ends every session; the user logs in again. */
  resetPassword(input: ResetPasswordInput): Promise<void>;
  /** API 10. */
  getCurrentUser(): Promise<UserProfile>;
}

/** Home dashboard (Figma "02 / Home Dashboard"). */
export interface DashboardService {
  /** The latest summary, synchronously (screens that only show a total). */
  getSummary(): DashboardSummary;
  /** A fresh summary (API 11); Home calls it every time it is shown. */
  loadSummary(): Promise<DashboardSummary>;
}

/**
 * Transactions (Figma "03 / Transactions"). Reads are synchronous like
 * `dashboardService`; writes are async. The API version lists, reads one and
 * adds transactions (APIs 12, 14 and 15); edit and delete wait for their APIs.
 */
export interface TransactionService {
  /** Newest date first. The same array until something changes. */
  getTransactions(): Transaction[];
  getTransaction(id: string): Transaction | undefined;
  /** Fetches what `getTransactions()` returns. */
  loadTransactions(): Promise<Transaction[]>;
  /** Fetches one record into what `getTransaction(id)` returns; `undefined` when it doesn't exist (any more). */
  loadTransaction(id: string): Promise<Transaction | undefined>;
  /** Accounts a transaction can be recorded against; the first is the default. Empty until `loadAccounts()`. */
  getAccounts(): TrackingAccount[];
  /** Fetches what `getAccounts()` returns. Call it before showing a form. */
  loadAccounts(): Promise<TrackingAccount[]>;
  /** The date new entries start on, `YYYY-MM-DD`. */
  getToday(): string;
  /** Latest first. */
  getRecentSearches(): string[];
  addRecentSearch(query: string): void;
  /** `recordedVia: 'voice'` saves a reviewed voice entry as one (the backend records it with source voice). */
  createTransaction(input: TransactionInput, recordedVia?: 'voice'): Promise<Transaction>;
  updateTransaction(id: string, input: TransactionInput): Promise<Transaction>;
  /** Also takes the amount back out of its account and month. */
  deleteTransaction(id: string): Promise<void>;
}

/**
 * Bank SMS import and review (Figma "04 / SMS Capture"). Reads are synchronous
 * like `dashboardService` and return what the last load fetched; actions are async.
 * The mock or the real backend (APIs 16, 17, 19 and 20, docs/frontend-api/13-sms.md).
 */
export interface SmsService {
  /** Every imported message, latest import first, whatever its status. Empty until `loadMessages()` on the API. */
  getMessages(): BankMessage[];
  getMessage(id: string): BankMessage | undefined;
  /** Fetches the messages and the accounts that `getMessages()` and `getTrackingAccounts()` return. */
  loadMessages(): Promise<BankMessage[]>;
  /** Accounts a message can be recorded against. */
  getTrackingAccounts(): TrackingAccount[];
  /** Text received from the system share sheet ("Share a selected message"). */
  getSharedText(): string;
  /**
   * `null` when the text is empty or is not a transaction (no amount and date, an OTP, an ad…). The same text again
   * returns the existing message.
   */
  importMessage(text: string): Promise<BankMessage | null>;
  /** Reads amount, merchant and date, then says which review the message needs. */
  extractDetails(id: string): Promise<BankMessageReview>;
  /**
   * Saves what the user checked on the review (04-06) as an expense or an income, and the message becomes
   * `reviewed`. Saving the same message again returns it without adding a second transaction.
   */
  saveReviewed(id: string, input: BankMessageSave): Promise<BankMessage>;
  /** Links the message to its matching transaction; no new expense is added. */
  confirmMatch(id: string): Promise<BankMessage>;
  /** Hides the message from both lists without recording anything. */
  ignoreMessage(id: string): Promise<void>;
}

/** What a voice recording has heard so far. */
export interface VoiceRecordingUpdate {
  /** The words so far ('' before any clear speech). */
  transcript: string;
  /** Recent microphone levels, 0–1, oldest first. */
  levels: number[];
}

/** A voice recording in progress. */
export interface VoiceRecording {
  /** What was heard (transcript '' when nothing), once the recording ends: stopped, or silent for too long. Rejects with an `AppError`. */
  finished: Promise<VoiceHeard>;
  /** Stops listening; `finished` then gives the words. */
  stop(): void;
  /** Stops listening and drops the words (the screen was left). */
  cancel(): void;
}

/**
 * Voice entry (Figma "06 / Voice Transactions"). The mock never opens the microphone: it plays back a sample
 * phrase. On the backend the phone's own speech recognizer writes the words (or, where it can't, the user types
 * them) and the backend's voice model reads them (Backend/README.md "Voice entry").
 */
export interface VoiceService {
  /** The sample phrase shown before recording or typing. */
  getExample(): string;
  /**
   * Whether `record()` works here: always for the mock's simulated recording; on the backend, when the phone has
   * a speech recognizer and the app is a development build (not Expo Go). Otherwise the words are typed.
   */
  canRecord(): boolean;
  /**
   * Asks for microphone permission, then records in `language`: `onUpdate` gets the words so far and the levels as
   * they change. Rejects with an `AppError` when recording can't start (e.g. permission refused).
   */
  record(language: VoiceLanguage, onUpdate: (update: VoiceRecordingUpdate) => void): Promise<VoiceRecording>;
  /**
   * Every transaction said in the words, in order: one per amount, each an expense or an income with
   * its merchant, category and date. Empty when the words hold no amount. `speech` is set when a recording
   * wrote the words. Throws an `AppError` when the words could not be read (e.g. the voice model is not running).
   */
  interpret(transcript: string, speech?: VoiceSpeech): Promise<VoiceInterpretation[]>;
  /** Records that the voice entry is this existing transaction; nothing new is added (the backend stores nothing). */
  linkToExisting(transactionId: string): Promise<void>;
}

/** The salary plan and its payday reminder (Figma "07 / Budgets & Planning", 07-01 → 07-04). Only a mock exists today. */
export interface SalaryService {
  /** `null` until a plan is saved. */
  getPlan(): SalaryPlan | null;
  /** Accounts a salary can be paid into. */
  getAccounts(): TrackingAccount[];
  savePlan(plan: SalaryPlan): Promise<SalaryPlan>;
}

/** Category budgets and their alerts (07-05 → 07-10, 07-14, 07-15). Only a mock exists today. */
export interface BudgetService {
  getOverview(): BudgetOverview;
  getBudget(category: BudgetCategory): Budget | undefined;
  /** Creates the category's budget, or replaces it. Spending is never changed. */
  saveBudget(input: BudgetInput): Promise<Budget>;
}

/** Savings goals (07-11 → 07-13). Goals earmark tracked funds; no money moves. Only a mock exists today. */
export interface SavingsService {
  /** Oldest first. */
  getGoals(): SavingsGoal[];
  getGoal(id: string): SavingsGoal | undefined;
  /** Creates a goal, or updates goal `id`. */
  saveGoal(input: SavingsGoalInput, id?: string): Promise<SavingsGoal>;
}

/**
 * Receipt capture and text recognition (Figma "05 / Receipt Scanning"). Only a mock exists today: it never
 * opens the camera or the photo library, it offers sample receipt images instead.
 */
export interface ReceiptService {
  /** What the camera captures. */
  getCameraPhoto(): ReceiptPhoto;
  /** Images "Upload from photos" can pick, in picker order. */
  getPhotos(): ReceiptPhoto[];
  /** Merchant, date, total and lines read from the image; `null` when the text isn't clear enough to trust. */
  readReceipt(photoId: string): Promise<ScannedReceipt | null>;
  /** The recorded expense with the receipt's total on its date, which the receipt would only be evidence for. */
  findMatch(receipt: Pick<TransactionReceipt, 'total' | 'date'>): Transaction | undefined;
  /** Keeps the receipt with an existing transaction; no expense is added and spending is unchanged. */
  attachToTransaction(transactionId: string, receipt: TransactionReceipt): Promise<Transaction>;
  /** Saves a new expense with the receipt kept as its evidence. */
  saveAsExpense(input: TransactionInput, receipt: TransactionReceipt): Promise<Transaction>;
}

/** Monthly spending reports (Figma "08 / Insights & Reports"). Only a mock exists today. */
export interface InsightsService {
  /** Oldest first; the last one is the current month. */
  getMonths(): MonthlySpending[];
}

/** Egyptian stock, index and gold quotes (Figma "09 / Stocks & Gold"). Only a mock with sample prices exists today. */
export interface MarketsService {
  /** The last quotes received. */
  getSnapshot(): MarketSnapshot;
  /** Asks the feed for fresh quotes; throws when none are available, and the last quotes stay as they were. */
  refresh(): Promise<MarketSnapshot>;
  /** Sell quotes per gram for `karat` over `range`, oldest first, ending on the current quote. */
  getGoldHistory(karat: GoldKarat, range: HistoryRange): PriceHistory;
}
