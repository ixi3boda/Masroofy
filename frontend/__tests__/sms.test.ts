import { getAccounts } from '@/api/endpoints/accounts';
import { confirmPendingSms, ignorePendingSms, listPendingSms, parseSms } from '@/api/endpoints/sms';
import { PendingTransactionResponse } from '@/api/types';
import { apiSmsService } from '@/services/api/apiSmsService';
import { useSessionStore } from '@/store/sessionStore';
import { ApiError } from '@/utils/errors';
import { guessBank } from '@/utils/sms';

jest.mock('@/api/endpoints/sms');
jest.mock('@/api/endpoints/accounts');

const list = jest.mocked(listPendingSms);
const parse = jest.mocked(parseSms);
const ignore = jest.mocked(ignorePendingSms);
const confirm = jest.mocked(confirmPendingSms);
jest.mocked(getAccounts).mockResolvedValue([
  { id: 'acc-1', name: 'CIB Account', type: 'card', currency: 'EGP', cardLast4: '4821' },
  { id: 'acc-2', name: 'Cash', type: 'cash', currency: 'EGP' },
]);

const pending = (changes: Partial<PendingTransactionResponse> = {}): PendingTransactionResponse => ({
  id: 'p-1',
  status: 'pending',
  sender: 'CIB',
  body: 'CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821 on 28 Oct 2026 14:32',
  receivedAt: '2026-10-28T12:40:00Z',
  type: 'debit',
  direction: 'OUT',
  amount: '850.00',
  merchant: 'CARREFOUR',
  date: '2026-10-28',
  time: '14:32',
  accountLast4: '4821',
  confidence: 0.98,
  ...changes,
});

describe('guessBank', () => {
  it('names the bank in the text', () => {
    expect(guessBank('nbe: cash withdrawal of EGP 500')).toBe('NBE');
    expect(guessBank('Vodafone Cash: you received EGP 100')).toBeUndefined();
  });
});

describe('apiSmsService', () => {
  beforeEach(() => jest.clearAllMocks());

  it('maps the stored SMS to bank messages', async () => {
    list.mockResolvedValue([
      pending(),
      pending({ id: 'p-2', status: 'confirmed', resolvedAt: '2026-10-29T08:00:00Z' }),
      pending({ id: 'p-3', status: 'ignored', type: 'atm_withdrawal', merchant: undefined }),
      pending({ id: 'p-4', type: 'transfer_in', direction: 'IN', amount: '20.00', date: undefined }),
    ]);

    const messages = await apiSmsService.loadMessages();

    expect(list).toHaveBeenCalledWith('all', 200);
    expect(messages[0]).toEqual({
      id: 'p-1',
      bank: 'CIB',
      receivedAt: '2026-10-28T14:32',
      body: pending().body,
      amount: 850,
      kind: 'purchase',
      status: 'new',
      merchant: 'CARREFOUR',
      cardLast4: '4821',
    });
    expect(messages[1]).toMatchObject({ status: 'reviewed', reviewedAt: '2026-10-29T08:00:00Z' });
    expect(messages[2]).toMatchObject({ status: 'ignored', kind: 'purchase' });
    expect(messages[3]).toMatchObject({ kind: 'income', amount: 20 });
    expect(messages[3].receivedAt).toMatch(/^2026-10-28T\d{2}:\d{2}$/);
    expect(apiSmsService.getTrackingAccounts().map(({ label }) => label)).toEqual(['CIB Account •4821', 'Cash']);
  });

  it('imports a transaction, and returns null for anything else', async () => {
    list.mockResolvedValue([]);
    await apiSmsService.loadMessages();
    parse.mockResolvedValueOnce({ transaction: false, confidence: 0.99, reason: 'otp' });
    expect(await apiSmsService.importMessage('Your code is 123456')).toBeNull();

    parse.mockResolvedValueOnce({ ...pending({ id: 'p-5' }), transaction: true });
    const message = await apiSmsService.importMessage(`  ${pending().body}  `);
    expect(parse).toHaveBeenLastCalledWith({ body: pending().body, sender: 'CIB' });
    expect(message).toMatchObject({ id: 'p-5', status: 'new', kind: 'purchase' });
    expect(apiSmsService.getMessage('p-5')).toEqual(message);
    expect(await apiSmsService.extractDetails('p-5')).toBe('unmatched');
  });

  it('forgets the messages at sign-out, also a list still loading for that user', async () => {
    useSessionStore.setState({ user: { fullName: 'User One', email: 'one@masroofy.app' } });
    list.mockResolvedValue([pending()]);
    await apiSmsService.loadMessages();
    expect(apiSmsService.getMessages()).toHaveLength(1);

    let finish: (items: PendingTransactionResponse[]) => void = () => {};
    list.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    const stillLoading = apiSmsService.loadMessages();
    useSessionStore.getState().signOut();
    expect(apiSmsService.getMessages()).toEqual([]);
    expect(apiSmsService.getTrackingAccounts()).toEqual([]);

    finish([pending({ id: 'p-9' })]);
    await stillLoading;
    expect(apiSmsService.getMessages()).toEqual([]);
  });

  it('saves a reviewed message as an expense or an income, and marks it reviewed', async () => {
    list.mockResolvedValue([pending(), pending({ id: 'p-4', type: 'transfer_in', direction: 'IN', amount: '100.00' })]);
    await apiSmsService.loadMessages();
    confirm.mockImplementation(async (id) => ({
      pending: pending({ id, status: 'confirmed', resolvedAt: '2026-10-29T08:00:00Z' }),
      transaction: {} as never,
    }));

    const expense = await apiSmsService.saveReviewed('p-1', {
      type: 'expense', category: 'groceries', amount: 850, title: 'CARREFOUR', accountId: 'acc-1', date: '2026-10-28',
    });
    expect(confirm).toHaveBeenLastCalledWith('p-1', {
      categoryKey: 'groceries', type: 'EXPENSE', amount: '850.00', title: 'CARREFOUR', accountId: 'acc-1', date: '2026-10-28',
    });
    expect(expense.status).toBe('reviewed');

    await apiSmsService.saveReviewed('p-4', {
      type: 'income', category: 'gift', amount: 100.5, title: 'Ahmed', accountId: 'acc-2', date: '2026-10-28',
    });
    expect(confirm).toHaveBeenLastCalledWith('p-4', expect.objectContaining({ type: 'INCOME', categoryKey: 'gift', amount: '100.50' }));
    expect(apiSmsService.getMessages().map(({ status }) => status)).toEqual(['reviewed', 'reviewed']);
  });

  describe('saving twice, failing, signing out', () => {
    const input = {
      type: 'expense', category: 'groceries', amount: 850, title: 'CARREFOUR', accountId: 'acc-1', date: '2026-10-28',
    } as const;
    const saved = { pending: pending({ status: 'confirmed', resolvedAt: '2026-10-29T08:00:00Z' }), transaction: {} as never };

    beforeEach(async () => {
      useSessionStore.setState({ user: { fullName: 'User One', email: 'one@masroofy.app' } });
      list.mockResolvedValue([pending()]);
      await apiSmsService.loadMessages();
    });

    it('a save the backend already had (200, same transaction) still leaves one reviewed message', async () => {
      confirm.mockResolvedValue(saved);
      await apiSmsService.saveReviewed('p-1', input);
      await apiSmsService.saveReviewed('p-1', input);

      expect(confirm).toHaveBeenCalledTimes(2);
      expect(apiSmsService.getMessages()).toHaveLength(1);
      expect(apiSmsService.getMessage('p-1')?.status).toBe('reviewed');
    });

    it('a failed save throws the backend error and leaves the message new', async () => {
      confirm.mockRejectedValueOnce(new ApiError('PENDING_TRANSACTION_RESOLVED', 409));

      await expect(apiSmsService.saveReviewed('p-1', input)).rejects.toMatchObject({
        code: 'PENDING_TRANSACTION_RESOLVED',
      });
      expect(apiSmsService.getMessage('p-1')?.status).toBe('new');
    });

    it('a save still on its way at sign-out keeps nothing for the next user', async () => {
      let answer: (value: typeof saved) => void = () => {};
      confirm.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
      const saving = apiSmsService.saveReviewed('p-1', input);
      useSessionStore.getState().signOut();

      answer(saved);
      await expect(saving).resolves.toMatchObject({ id: 'p-1', status: 'reviewed' });
      expect(apiSmsService.getMessages()).toEqual([]);
    });
  });

  it('ignores a message', async () => {
    list.mockResolvedValue([pending()]);
    await apiSmsService.loadMessages();
    ignore.mockResolvedValue(pending({ status: 'ignored' }));

    await apiSmsService.ignoreMessage('p-1');

    expect(ignore).toHaveBeenCalledWith('p-1');
    expect(apiSmsService.getMessage('p-1')?.status).toBe('ignored');
  });
});
