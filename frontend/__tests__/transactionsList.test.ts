import { getTransaction, listTransactions } from '@/api/endpoints/transactions';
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

    // GET: the client's default method is POST, which would hit the create endpoint (405 / 400).
    expect(request).toHaveBeenNthCalledWith(1, '/transactions?limit=200', { method: 'GET' });
    expect(request).toHaveBeenNthCalledWith(2, '/transactions?limit=200&cursor=MjAyNi0xMi0wNF%2B%3D%2Fx', { method: 'GET' });
  });
});

describe('apiTransactionService.loadTransactions', () => {
  it('reads every page and maps each item, SMS and voice ones marked as such', async () => {
    request
      .mockResolvedValueOnce(page([row(), row({ id: 'tx-2', type: 'INCOME', title: 'Salary', category: { id: 'c-2', key: 'salary', name: 'Salary' }, signedAmount: '25000.00', time: '09:00', source: 'manual' })], 'next-1'))
      .mockResolvedValueOnce(page([row({ id: 'tx-3', date: '2026-11-15', note: 'IKEA desk', category: undefined, source: 'voice' })]));

    const loaded = await apiTransactionService.loadTransactions();

    expect(request).toHaveBeenNthCalledWith(1, '/transactions?limit=200', { method: 'GET' });
    expect(request).toHaveBeenNthCalledWith(2, '/transactions?limit=200&cursor=next-1', { method: 'GET' });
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
      recordedVia: 'sms',
    });
    expect(loaded[1]).toMatchObject({ amount: 25000, category: 'salary' });
    expect(loaded[1]).not.toHaveProperty('recordedVia');
    expect(loaded[2]).toMatchObject({ category: 'other', note: 'IKEA desk', recordedVia: 'voice' });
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

describe('getTransaction (by id)', () => {
  it('asks for the record with GET, its id encoded', async () => {
    request.mockResolvedValue(row());

    await getTransaction('tx/1 ?');

    expect(request).toHaveBeenCalledWith('/transactions/tx%2F1%20%3F', { method: 'GET' });
  });
});

describe('apiTransactionService.loadTransaction', () => {
  it('maps the record and puts it in the list in date order', async () => {
    request.mockResolvedValueOnce(page([row({ id: 'old', date: '2026-11-01', source: 'manual' })]));
    await apiTransactionService.loadTransactions();

    request.mockResolvedValueOnce(row({ note: 'Weekly shop' }));
    const loaded = await apiTransactionService.loadTransaction('tx-1');

    expect(request).toHaveBeenLastCalledWith('/transactions/tx-1', { method: 'GET' });
    expect(loaded).toEqual({
      id: 'tx-1',
      title: 'CARREFOUR',
      category: 'groceries',
      date: '2026-12-04',
      time: '14:32',
      amount: -850,
      accountId: 'acc-1',
      note: 'Weekly shop',
      recordedVia: 'sms',
    });
    expect(apiTransactionService.getTransaction('tx-1')).toBe(loaded);
    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['tx-1', 'old']);
  });

  it('replaces a record already in the list with the fresh one', async () => {
    request.mockResolvedValueOnce(page([row({ title: 'Old title' })]));
    await apiTransactionService.loadTransactions();

    request.mockResolvedValueOnce(row({ title: 'New title' }));
    await apiTransactionService.loadTransaction('tx-1');

    expect(apiTransactionService.getTransactions().map(({ title }) => title)).toEqual(['New title']);
  });

  it.each([
    ['404 NOT_FOUND', new ApiError('NOT_FOUND', 404)],
    ['an id that is not a UUID', new ApiError('VALIDATION_FAILED', 400, 'VALIDATION_FAILED', [{ field: 'id', code: 'TypeMismatch' }])],
  ])('%s: undefined, and the record leaves the list', async (_, error) => {
    request.mockResolvedValueOnce(page([row(), row({ id: 'tx-2' })]));
    await apiTransactionService.loadTransactions();

    request.mockRejectedValueOnce(error);
    await expect(apiTransactionService.loadTransaction('tx-1')).resolves.toBeUndefined();

    expect(apiTransactionService.getTransaction('tx-1')).toBeUndefined();
    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['tx-2']);
  });

  it('a record that was never known keeps the same list when it is not found', async () => {
    request.mockResolvedValueOnce(page([row()]));
    const before = await apiTransactionService.loadTransactions();

    request.mockRejectedValueOnce(new ApiError('NOT_FOUND', 404));
    await apiTransactionService.loadTransaction('tx-other');

    expect(apiTransactionService.getTransactions()).toBe(before);
  });

  it('throws any other error and keeps the list', async () => {
    request.mockResolvedValueOnce(page([row()]));
    await apiTransactionService.loadTransactions();

    request.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0));
    await expect(apiTransactionService.loadTransaction('tx-1')).rejects.toMatchObject({ code: 'NETWORK_ERROR' });
    request.mockRejectedValueOnce(new ApiError('VALIDATION_FAILED', 400, 'VALIDATION_FAILED', [{ field: 'limit', code: 'Invalid' }]));
    await expect(apiTransactionService.loadTransaction('tx-1')).rejects.toBeInstanceOf(ApiError);

    expect(apiTransactionService.getTransactions().map(({ id }) => id)).toEqual(['tx-1']);
  });

  it('keeps nothing when the user signed out while it loaded', async () => {
    const slow = later<TransactionResponse>();
    request.mockReturnValueOnce(slow.promise);
    const loading = apiTransactionService.loadTransaction('tx-1');
    useSessionStore.getState().signOut();

    slow.resolve(row({ id: 'previous-user' }));
    await loading;
    expect(apiTransactionService.getTransactions()).toEqual([]);
  });
});

describe('mockTransactionService', () => {
  it('loadTransactions returns the in-memory list', async () => {
    await expect(mockTransactionService.loadTransactions()).resolves.toBe(mockTransactionService.getTransactions());
  });

  it('loadTransaction returns the in-memory record, or undefined', async () => {
    const [first] = mockTransactionService.getTransactions();
    await expect(mockTransactionService.loadTransaction(first.id)).resolves.toBe(first);
    await expect(mockTransactionService.loadTransaction('no-such-id')).resolves.toBeUndefined();
  });
});
