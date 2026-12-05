import { listTransactions } from '@/api/endpoints/transactions';
import { authorizedRequest } from '@/api/session';
import { TransactionPageResponse, TransactionResponse } from '@/api/types';
import { mockTransactionService } from '@/mocks/services/mockTransactionService';
import { apiTransactionService } from '@/services/api/apiTransactionService';
import { useSessionStore } from '@/store/sessionStore';
import { ApiError } from '@/utils/errors';

jest.mock('@/api/session');

const request = jest.mocked(authorizedRequest);

const row = (changes: Partial<TransactionResponse> = {}): TransactionResponse => ({
  id: 'tx-1',
  type: 'EXPENSE',
  title: 'CARREFOUR',
  category: { id: 'c-1', key: 'groceries', name: 'Groceries' },
  account: { id: 'acc-1', name: 'CIB Account' },
  amount: '850.00',
  signedAmount: '-850.00',
  currency: 'EGP',
  amountInBase: '850.00',
  date: '2026-12-04',
  time: '14:32',
  source: 'sms',
  ...changes,
});

const page = (items: TransactionResponse[], nextCursor?: string): TransactionPageResponse => ({
  items,
  ...(nextCursor ? { nextCursor } : {}),
});

const later = <T,>() => {
  let resolve: (value: T) => void = () => {};
  const promise = new Promise<T>((done) => (resolve = done));
  return { promise, resolve };
};

beforeEach(() => {
  jest.clearAllMocks();
  useSessionStore.setState({ user: { fullName: 'User One', email: 'one@masroofy.app' } });
});

describe('listTransactions (API 15)', () => {
  it('asks for one page, and sends the cursor of the previous page encoded', async () => {
    request.mockResolvedValue(page([]));

    await listTransactions(200);
    await listTransactions(200, 'MjAyNi0xMi0wNF+=/x');

    expect(request).toHaveBeenNthCalledWith(1, '/transactions?limit=200');
    expect(request).toHaveBeenNthCalledWith(2, '/transactions?limit=200&cursor=MjAyNi0xMi0wNF%2B%3D%2Fx');
  });
});

describe('apiTransactionService.loadTransactions', () => {
  it('reads every page and maps each item, an SMS one marked as such', async () => {
    request
      .mockResolvedValueOnce(page([row(), row({ id: 'tx-2', type: 'INCOME', title: 'Salary', category: { id: 'c-2', key: 'salary', name: 'Salary' }, signedAmount: '25000.00', time: '09:00', source: 'manual' })], 'next-1'))
      .mockResolvedValueOnce(page([row({ id: 'tx-3', date: '2026-11-15', note: 'IKEA desk', category: undefined, source: 'manual' })]));

    const loaded = await apiTransactionService.loadTransactions();

    expect(request).toHaveBeenNthCalledWith(1, '/transactions?limit=200');
    expect(request).toHaveBeenNthCalledWith(2, '/transactions?limit=200&cursor=next-1');
    expect(request).toHaveBeenCalledTimes(2);
    expect(loaded.map(({ id }) => id)).toEqual(['tx-1', 'tx-2', 'tx-3']);
    expect(loaded[0]).toEqual({
      id: 'tx-1',
      title: 'CARREFOUR',
      category: 'groceries',
      date: '2026-12-04',
      time: '14:32',
      amount: -850,
      accountId: 'acc-1',
      note: undefined,
      fromSms: true,
    });
    expect(loaded[1]).toMatchObject({ amount: 25000, category: 'salary' });
    expect(loaded[1]).not.toHaveProperty('fromSms');
    expect(loaded[2]).toMatchObject({ category: 'other', note: 'IKEA desk' });
    expect(apiTransactionService.getTransactions()).toBe(loaded);
    expect(apiTransactionService.getTransaction('tx-3')?.title).toBe('CARREFOUR');
  });

  it('puts the latest date and time first', async () => {
    request.mockResolvedValueOnce(
      page([
        row({ id: 'morning', time: '08:00' }),
        row({ id: 'older', date: '2026-12-01', time: '23:59' }),
        row({ id: 'evening', time: '21:15' }),
      ]),
    );

    const loaded = await apiTransactionService.loadTransactions();

    expect(loaded.map(({ id }) => id)).toEqual(['evening', 'morning', 'older']);
  });

  it('keeps the last list when a load fails, and throws the backend error', async () => {
    request.mockResolvedValueOnce(page([row()]));
    await apiTransactionService.loadTransactions();

    request.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0));
    await expect(apiTransactionService.loadTransactions()).rejects.toMatchObject({ code: 'NETWORK_ERROR' });
    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['tx-1']);
  });

  it('a page that fails half way keeps nothing of the pages before it', async () => {
    request.mockResolvedValueOnce(page([row()]));
    await apiTransactionService.loadTransactions();

    request.mockResolvedValueOnce(page([row({ id: 'tx-new' })], 'next-1')).mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0));
    await expect(apiTransactionService.loadTransactions()).rejects.toBeInstanceOf(ApiError);
    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['tx-1']);
  });

  it('forgets the list at sign-out, also one still loading for that user', async () => {
    request.mockResolvedValueOnce(page([row()]));
    await apiTransactionService.loadTransactions();

    const slow = later<TransactionPageResponse>();
    request.mockReturnValueOnce(slow.promise);
    const loading = apiTransactionService.loadTransactions();
    useSessionStore.getState().signOut();
    expect(apiTransactionService.getTransactions()).toEqual([]);

    slow.resolve(page([row({ id: 'previous-user' })]));
    await loading;
    expect(apiTransactionService.getTransactions()).toEqual([]);
  });

  it('a transaction added after a load joins the list in date order', async () => {
    request.mockResolvedValueOnce(page([row({ id: 'old', date: '2026-11-01' })]));
    await apiTransactionService.loadTransactions();

    request.mockResolvedValueOnce(row({ id: 'added', source: 'manual' }));
    await apiTransactionService.createTransaction({
      title: 'CARREFOUR', category: 'groceries', date: '2026-12-04', amount: -850, accountId: 'acc-1',
    });

    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['added', 'old']);
  });
});

describe('mockTransactionService.loadTransactions', () => {
  it('returns the in-memory list', async () => {
    await expect(mockTransactionService.loadTransactions()).resolves.toBe(mockTransactionService.getTransactions());
  });
});
