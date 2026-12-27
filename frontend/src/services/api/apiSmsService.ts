import { getAccounts } from '@/api/endpoints/accounts';
import { confirmPendingSms, ignorePendingSms, listPendingSms, parseSms } from '@/api/endpoints/sms';
import { AccountResponse, PendingTransactionResponse, PendingTransactionStatus, SmsParseResponse } from '@/api/types';
import { strings } from '@/strings';
import { BankMessage, BankMessageKind, BankMessageStatus, TrackingAccount } from '@/types/sms';
import { AppError } from '@/utils/errors';
import { guessBank, reviewTypeOf } from '@/utils/sms';
import { SmsService } from '../types';
import { forgetAtSignOut, startedInSession } from './sessionCache';

/**
 * The real backend behind `SmsService` (used when the SMS source is `api`): APIs 16, 17 and 20,
 * docs/frontend-api/13-sms.md. The backend reads each SMS with the SMS model and keeps a
 * transaction as "pending" until it is reviewed or ignored.
 *
 * Not on the backend yet, so not here either: matching a message with a transaction the user
 * already entered (`match` is never set, so `confirmMatch` is never reached), transfers between
 * the user's accounts (no message is a `withdrawal`), a category suggestion, and reading the
 * phone's share sheet.
 */

const LIST_LIMIT = 200;

const STATUS: Record<PendingTransactionStatus, BankMessageStatus> = {
  pending: 'new',
  confirmed: 'reviewed',
  ignored: 'ignored',
};

const pad = (value: number) => String(value).padStart(2, '0');

/** An ISO instant as the device's local `YYYY-MM-DDTHH:mm`. */
const localDateTime = (iso: string) => {
  const at = new Date(iso);
  return `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}T${pad(at.getHours())}:${pad(at.getMinutes())}`;
};

/**
 * Money in → income; everything else (card payments, bills, cash withdrawals, transfers out) is reviewed and saved
 * as an expense. The backend has no transfers yet, so the API never sends a message to the withdrawal review.
 */
const kindOf = (type: SmsParseResponse['type']): BankMessageKind =>
  type === 'credit' || type === 'transfer_in' ? 'income' : 'purchase';

const toTrackingAccount = ({ id, name, cardLast4 }: AccountResponse): TrackingAccount => {
  const label = cardLast4 ? `${name} •${cardLast4}` : name;
  return { id, label, shortLabel: label, cardLast4 };
};

/** What the model read from a stored SMS: the parse answer and the list items share these fields. */
type Reading = Omit<SmsParseResponse, 'transaction' | 'reason'> & { id: string; status: PendingTransactionStatus };

/** One stored SMS as the screens show it. `body` and `receivedAt` come from the list, or from the import. */
const toMessage = (
  reading: Reading,
  { body, receivedAt, sender, resolvedAt }: Pick<PendingTransactionResponse, 'body' | 'receivedAt'> &
    Partial<PendingTransactionResponse>,
): BankMessage => ({
  id: reading.id,
  bank: sender ?? guessBank(body) ?? strings.sms.unknownBank,
  // The date and time written in the SMS; without them, when it reached the backend.
  receivedAt: reading.date ? `${reading.date}T${reading.time ?? localDateTime(receivedAt).slice(11)}` : localDateTime(receivedAt),
  body,
  amount: Number(reading.amount ?? 0),
  kind: kindOf(reading.type),
  status: STATUS[reading.status],
  ...(reading.merchant ? { merchant: reading.merchant } : {}),
  ...(reading.accountLast4 ? { cardLast4: reading.accountLast4 } : {}),
  ...(resolvedAt && reading.status === 'confirmed' ? { reviewedAt: resolvedAt } : {}),
});

const fromList = (item: PendingTransactionResponse) => toMessage(item, item);

let messages: BankMessage[] = [];
let accounts: TrackingAccount[] = [];

forgetAtSignOut(() => {
  messages = [];
  accounts = [];
});

/** Puts a message first, replacing the stored copy if there is one. */
const remember = (message: BankMessage) => {
  messages = [message, ...messages.filter(({ id }) => id !== message.id)];
  return message;
};

const findMessage = (id: string) => {
  const message = messages.find((candidate) => candidate.id === id);
  if (!message) throw new AppError(strings.common.genericError);
  return message;
};

export const apiSmsService: SmsService = {
  getMessages: () => messages,

  getMessage: (id) => messages.find((message) => message.id === id),

  async loadMessages() {
    const request = startedInSession();
    const [list, accountList] = await Promise.all([listPendingSms('all', LIST_LIMIT), getAccounts()]);
    if (!request.isCurrent()) return messages;
    messages = list.map(fromList);
    accounts = accountList.map(toTrackingAccount);
    return messages;
  },

  getTrackingAccounts: () => accounts,

  // The phone's share sheet is not connected yet: there is no shared text to paste.
  getSharedText: () => '',

  async importMessage(text) {
    const body = text.trim();
    if (!body) return null;
    const sender = guessBank(body);
    const reading = await parseSms({ body, ...(sender ? { sender } : {}) });
    if (!reading.transaction || !reading.id || !reading.status) return null;

    // Sent before: the copy from the list already has what the parse answer lacks.
    const known = messages.find(({ id }) => id === reading.id);
    return known
      ? remember({ ...known, status: STATUS[reading.status] })
      : remember(toMessage(reading as Reading, { body, receivedAt: new Date().toISOString(), sender }));
  },

  // The backend read the details when the message was imported.
  extractDetails: async (id) => reviewTypeOf(findMessage(id)),

  async saveReviewed(id, { type, category, amount, title, accountId, date }) {
    const request = startedInSession();
    const { pending } = await confirmPendingSms(id, {
      categoryKey: category,
      type: type === 'income' ? 'INCOME' : 'EXPENSE',
      amount: amount.toFixed(2),
      title,
      accountId,
      date,
    });
    const saved = fromList(pending);
    return request.isCurrent() ? remember(saved) : saved;
  },

  async confirmMatch() {
    throw new AppError(strings.common.genericError);
  },

  async ignoreMessage(id) {
    remember(fromList(await ignorePendingSms(id)));
  },
};
