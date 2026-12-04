import { TRANSACTION_AMOUNT_MAX, TRANSACTION_NOTE_MAX_LENGTH, TRANSACTION_TITLE_MAX_LENGTH } from '@/constants/app';
import { CATEGORY_ICONS } from '@/constants/categories';
import { strings } from '@/strings';
import { TrackingAccount } from '@/types/sms';
import {
  Transaction,
  TransactionDraft,
  TransactionDraftErrors,
  TransactionFilters,
  TransactionInput,
  TransactionType,
} from '@/types/transaction';
import {
  formatCurrency,
  formatDate,
  formatExactNumber,
  formatLongDate,
  formatSignedCurrency,
  parseDate,
} from '@/utils/formatters';
import { FieldError } from '@/utils/errors';
import { parseAmount } from '@/utils/validators';

const copy = strings.transactions;

export const getTransactionType = ({ amount }: Pick<Transaction, 'amount'>): TransactionType =>
  amount < 0 ? 'expense' : 'income';

/** Title, category icon and amount, as every transaction row and record card shows them. */
export const toTransactionRow = (transaction: Transaction) => ({
  id: transaction.id,
  title: transaction.title,
  icon: CATEGORY_ICONS[transaction.category],
  amount: formatSignedCurrency(transaction.amount),
});

/** The history list: one section per date, with that date's expenses and income on separate cards. */
export const groupByDay = (transactions: Transaction[], accounts: TrackingAccount[]) => {
  const byDate = new Map<string, Transaction[]>();
  for (const transaction of transactions) {
    byDate.set(transaction.date, [...(byDate.get(transaction.date) ?? []), transaction]);
  }

  const toRow = (transaction: Transaction) => {
    const account = accounts.find(({ id }) => id === transaction.accountId)?.shortLabel;
    const type = getTransactionType(transaction) === 'expense' ? copy.types.expense : undefined;
    const meta = [type, strings.categories[transaction.category], account].filter(Boolean).join(' · ');
    return { ...toTransactionRow(transaction), meta };
  };

  return Array.from(byDate, ([date, entries]) => ({
    date,
    title: formatLongDate(date),
    expenses: entries.filter(({ amount }) => amount < 0).map(toRow),
    income: entries.filter(({ amount }) => amount > 0).map(toRow),
  }));
};

export const filterTransactions = (
  transactions: Transaction[],
  { from, to, type, category, accountId }: TransactionFilters,
) =>
  transactions.filter(
    (transaction) =>
      transaction.date >= from &&
      transaction.date <= to &&
      (type === 'all' || getTransactionType(transaction) === type) &&
      (category === 'all' || transaction.category === category) &&
      (accountId === 'all' || transaction.accountId === accountId),
  );

/** The form fields that can show an error. */
type FormField = 'amount' | 'title' | 'category' | 'date' | 'accountId' | 'note';

/** Server `fieldErrors[].field` → the form field it belongs to. */
const SERVER_FIELDS: Partial<Record<string, FormField>> = {
  amount: 'amount',
  title: 'title',
  categoryKey: 'category',
  categoryId: 'category',
  date: 'date',
  time: 'date',
  accountId: 'accountId',
  note: 'note',
};

/** Bean Validation codes the backend sends when a value is too long or too large. */
const TOO_BIG = new Set(['Size', 'Digits', 'DecimalMax', 'Max']);

/**
 * The backend's field errors (`VALIDATION_FAILED`) as the form's own messages, or
 * `null` when one of them has no form field (then the save simply failed).
 */
export const toDraftErrors = (fieldErrors: FieldError[], type: TransactionType): TransactionDraftErrors | null => {
  const { validation } = copy.form;
  const messages: Record<FormField, (code: string) => string> = {
    amount: (code) => (TOO_BIG.has(code) ? validation.amountTooLarge : copy.form[type].amountError),
    title: (code) =>
      TOO_BIG.has(code) ? validation.tooLong(TRANSACTION_TITLE_MAX_LENGTH) : copy.form[type].titleError,
    category: () => validation.category,
    date: (code) => (code === 'InFuture' ? validation.dateInFuture : validation.date),
    accountId: () => validation.account,
    note: () => validation.tooLong(TRANSACTION_NOTE_MAX_LENGTH),
  };
  const errors: TransactionDraftErrors = {};
  for (const { field, code } of fieldErrors) {
    const target = SERVER_FIELDS[field];
    if (!target) return null;
    errors[target] ??= messages[target](code);
  }
  return Object.keys(errors).length > 0 ? errors : null;
};

/** Matches merchant / title and note, or the amount with or without separators. */
export const searchTransactions = (transactions: Transaction[], query: string) => {
  const term = query.trim().toLowerCase();
  if (!term) return [];
  return transactions.filter(({ title, note = '', amount }) => {
    const value = Math.abs(amount);
    return [title, note, String(value), formatExactNumber(value), formatCurrency(value)].some((text) =>
      text.toLowerCase().includes(term),
    );
  });
};

export const toTransactionDraft = (transaction: Transaction): TransactionDraft => ({
  amount: formatExactNumber(Math.abs(transaction.amount)),
  title: transaction.title,
  category: transaction.category,
  date: formatDate(transaction.date),
  accountId: transaction.accountId ?? null,
  note: transaction.note ?? '',
});

/**
 * The input to save, or the message for each field that stops it being saved.
 * `today` (`YYYY-MM-DD`) is the latest date allowed, and the limits are the server's.
 */
export const parseTransactionDraft = (
  draft: TransactionDraft,
  type: TransactionType,
  accountRequired: boolean,
  today: string,
): { input: TransactionInput } | { errors: TransactionDraftErrors } => {
  const { validation } = copy.form;
  const amount = parseAmount(draft.amount);
  const amountTooLarge = amount !== null && amount > TRANSACTION_AMOUNT_MAX;
  const title = draft.title.trim();
  const titleTooLong = title.length > TRANSACTION_TITLE_MAX_LENGTH;
  const note = draft.note.trim();
  const noteTooLong = note.length > TRANSACTION_NOTE_MAX_LENGTH;
  const date = parseDate(draft.date);
  const inFuture = date !== null && date > today;
  const accountMissing = accountRequired && !draft.accountId;

  if (
    amount !== null &&
    !amountTooLarge &&
    title &&
    !titleTooLong &&
    !noteTooLong &&
    draft.category &&
    date &&
    !inFuture &&
    !accountMissing
  ) {
    return {
      input: {
        amount: type === 'expense' ? -amount : amount,
        title,
        category: draft.category,
        date,
        accountId: draft.accountId ?? undefined,
        note: note || undefined,
      },
    };
  }

  return {
    errors: {
      amount:
        amount === null ? copy.form[type].amountError : amountTooLarge ? validation.amountTooLarge : undefined,
      title: !title
        ? copy.form[type].titleError
        : titleTooLong
          ? validation.tooLong(TRANSACTION_TITLE_MAX_LENGTH)
          : undefined,
      category: draft.category ? undefined : validation.category,
      date: !date ? validation.date : inFuture ? validation.dateInFuture : undefined,
      accountId: accountMissing ? validation.account : undefined,
      note: noteTooLong ? validation.tooLong(TRANSACTION_NOTE_MAX_LENGTH) : undefined,
    },
  };
};

/** A recorded transaction with the same amount, title and day: saving the input as well would duplicate it. */
export const findSameTransaction = (transactions: Transaction[], { amount, title, date }: TransactionInput) =>
  transactions.find(
    (candidate) =>
      candidate.amount === amount && candidate.date === date && candidate.title.toLowerCase() === title.toLowerCase(),
  );
