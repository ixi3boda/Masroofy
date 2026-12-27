import * as Crypto from 'expo-crypto';
import { getAccounts } from '@/api/endpoints/accounts';
import { createTransaction, getTransaction, listTransactions } from '@/api/endpoints/transactions';
import { confirmVoiceTransaction } from '@/api/endpoints/voice';
import { AccountResponse, TransactionResponse } from '@/api/types';
import { strings } from '@/strings';
import { TrackingAccount } from '@/types/sms';
import { Transaction, TransactionCategory, TransactionInput } from '@/types/transaction';
import { ApiError, AppError } from '@/utils/errors';
import { TransactionService } from '../types';
import { forgetAtSignOut, startedInSession } from './sessionCache';

/**
 * The real backend behind `TransactionService` (used when the transactions source is `api`).
 * The backend lists, reads one and adds transactions (docs/frontend-api/12-add-transaction.md,
 * Masroofy/docs/view-all-integration.md), and saves reviewed voice entries (POST /voice/confirm),
 * but has no edit or delete API yet, so edit and delete fail with a generic error.
 */

const MAX_RECENT_SEARCHES = 5;
/** The backend's largest page: few requests even for a long history. */
const PAGE_SIZE = 200;

const pad = (value: number) => String(value).padStart(2, '0');

/** The device's local date, `YYYY-MM-DD`. */
const localToday = () => {
  const now = new Date();
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
};

const toTrackingAccount = ({ id, name, cardLast4 }: AccountResponse): TrackingAccount => {
  const label = cardLast4 ? `${name} •${cardLast4}` : name;
  return { id, label, shortLabel: label, cardLast4 };
};

/** The same mapping as the dashboard's recent items (`apiDashboardService`). */
const toTransaction = ({ id, title, category, date, time, signedAmount, account, note, source }: TransactionResponse): Transaction => ({
  id,
  title,
  category: (category?.key ?? 'other') as TransactionCategory,
  date,
  time,
  amount: Number(signedAmount),
  accountId: account.id,
  note,
  ...(source === 'sms' || source === 'voice' ? { recordedVia: source } : {}),
});

/** Latest date and time first; the sort is stable, so equal times keep the backend's order. */
const newestFirst = (list: Transaction[]) =>
  [...list].sort((a, b) => `${b.date} ${b.time ?? ''}`.localeCompare(`${a.date} ${a.time ?? ''}`));

/** Every page of API 15, in the backend's order. */
const fetchAll = async () => {
  const all: TransactionResponse[] = [];
  let cursor: string | undefined;
  do {
    const page = await listTransactions(PAGE_SIZE, cursor);
    all.push(...page.items);
    cursor = page.nextCursor;
  } while (cursor);
  return all;
};

/** The backend has no such record for this user: unknown, deleted, another user's, or not a UUID. */
const isMissing = (error: unknown) =>
  error instanceof ApiError &&
  (error.code === 'NOT_FOUND' ||
    (error.code === 'VALIDATION_FAILED' && error.fieldErrors.some(({ field }) => field === 'id')));

let accounts: TrackingAccount[] = [];
let transactions: Transaction[] = [];
let recentSearches: string[] = [];

/**
 * The request id of the save being attempted. The same form sent again (Retry) keeps it, so the
 * server returns the first save instead of a second one; a changed form gets a new one.
 */
let pending: { input: string; id: string } | null = null;

forgetAtSignOut(() => {
  accounts = [];
  transactions = [];
  recentSearches = [];
  pending = null;
});

const requestIdFor = (input: TransactionInput, recordedVia: 'voice' | undefined) => {
  const key = JSON.stringify([input, recordedVia ?? 'manual']);
  if (pending?.input !== key) pending = { input: key, id: Crypto.randomUUID() };
  return pending.id;
};

const notAvailable = async (): Promise<never> => {
  throw new AppError(strings.common.genericError);
};

export const apiTransactionService: TransactionService = {
  getTransactions: () => transactions,

  getTransaction: (id) => transactions.find((transaction) => transaction.id === id),

  async loadTransactions() {
    const request = startedInSession();
    const loaded = newestFirst((await fetchAll()).map(toTransaction));
    if (request.isCurrent()) transactions = loaded;
    return transactions;
  },

  async loadTransaction(id) {
    const request = startedInSession();
    try {
      const loaded = toTransaction(await getTransaction(id));
      if (request.isCurrent()) {
        transactions = newestFirst([loaded, ...transactions.filter((transaction) => transaction.id !== id)]);
      }
      return loaded;
    } catch (error) {
      if (!isMissing(error)) throw error;
      // Only a removal replaces the list: readers compare it by reference.
      if (request.isCurrent() && transactions.some((transaction) => transaction.id === id)) {
        transactions = transactions.filter((transaction) => transaction.id !== id);
      }
      return undefined;
    }
  },

  getAccounts: () => accounts,

  async loadAccounts() {
    const request = startedInSession();
    const loaded = (await getAccounts()).map(toTrackingAccount);
    if (request.isCurrent()) accounts = loaded;
    return accounts;
  },

  getToday: localToday,

  getRecentSearches: () => recentSearches,

  addRecentSearch(query) {
    const others = recentSearches.filter((recent) => recent.toLowerCase() !== query.toLowerCase());
    recentSearches = [query, ...others].slice(0, MAX_RECENT_SEARCHES);
  },

  async createTransaction(input, recordedVia) {
    if (!input.accountId) throw new AppError(strings.transactions.form.validation.account);
    const request = startedInSession();
    // A reviewed voice entry goes to the voice confirm: the same body and rules, saved with source voice.
    const save = recordedVia === 'voice' ? confirmVoiceTransaction : createTransaction;
    const saved = toTransaction(
      await save({
        clientRequestId: requestIdFor(input, recordedVia),
        type: input.amount < 0 ? 'EXPENSE' : 'INCOME',
        amount: Math.abs(input.amount).toFixed(2),
        title: input.title,
        categoryKey: input.category,
        date: input.date,
        accountId: input.accountId,
        ...(input.note ? { note: input.note } : {}),
      })
    );
    if (!request.isCurrent()) return saved;
    pending = null;
    transactions = newestFirst([saved, ...transactions.filter(({ id }) => id !== saved.id)]);
    return saved;
  },

  updateTransaction: notAvailable,

  deleteTransaction: notAvailable,
};
