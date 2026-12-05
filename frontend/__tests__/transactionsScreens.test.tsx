import { act, fireEvent, renderRouter, screen } from 'expo-router/testing-library';
import { getAccounts } from '@/api/endpoints/accounts';
import { getTransaction, listTransactions } from '@/api/endpoints/transactions';
import { TransactionPageResponse, TransactionResponse } from '@/api/types';
import { ROUTES } from '@/navigation/routes';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';
import { ApiError } from '@/utils/errors';

/**
 * View all (03-01) and Transaction Details (03-05) on the real backend's service, with only the HTTP
 * endpoints mocked: what the backend lists is what the screens show, loaded again on every visit.
 */

jest.mock('@/config/env', () => {
  const actual = jest.requireActual('@/config/env');
  return {
    ...actual,
    getDataSource: (service: string) => (service === 'transactions' ? 'api' : actual.getDataSource(service)),
    isMockSource: (service: string) => service !== 'transactions' && actual.isMockSource(service),
  };
});
jest.mock('@/api/endpoints/transactions');
jest.mock('@/api/endpoints/accounts');

const list = jest.mocked(listTransactions);
const byId = jest.mocked(getTransaction);
jest.mocked(getAccounts).mockResolvedValue([
  { id: 'acc-1', name: 'CIB Account', type: 'card', currency: 'EGP', cardLast4: '4821' },
  { id: 'acc-2', name: 'Cash', type: 'cash', currency: 'EGP' },
]);

const tx = strings.transactions;
const APP_DIR = './src/app';
const toUrl = (route: string) => route.replace(/\/\([^)]+\)/g, '');

const row = (changes: Partial<TransactionResponse>): TransactionResponse => ({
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

const page = (items: TransactionResponse[]): TransactionPageResponse => ({ items });

const carrefour = row({});
const uber = row({ id: 'tx-2', title: 'Uber ride', category: { id: 'c-3', key: 'transport', name: 'Transport' }, account: { id: 'acc-2', name: 'Cash' }, amount: '120.00', signedAmount: '-120.00', time: '09:10', source: 'manual' });
const salary = row({ id: 'tx-3', type: 'INCOME', title: 'Salary', category: { id: 'c-2', key: 'salary', name: 'Salary' }, amount: '25000.00', signedAmount: '25000.00', date: '2026-12-01', time: '08:00' });

const settle = () =>
  act(async () => {
    await jest.advanceTimersByTimeAsync(450);
  });

/** Presses the way the navigation tests do, so an async handler finishes inside one act. */
const press = async (target: Parameters<typeof fireEvent.press>[0]) => {
  await settle();
  const pressing = fireEvent.press(target);
  await jest.advanceTimersByTimeAsync(450);
  await pressing;
  await settle();
};

const open = async (route: string, params = '') => {
  await renderRouter(APP_DIR, { initialUrl: `${toUrl(route)}${params}` });
  await settle();
};

beforeEach(() => {
  list.mockReset();
  byId.mockReset();
  useSessionStore.setState({ user: { fullName: 'Demo User', email: 'demo@masroofy.app' }, sessionChecked: true });
});

afterEach(() => {
  // A fresh, empty cache for the next test.
  useSessionStore.getState().signOut();
});

describe('View all on the backend', () => {
  it('shows every transaction the backend lists, SMS-confirmed ones included', async () => {
    list.mockResolvedValue(page([carrefour, uber, salary]));

    await open(ROUTES.transactions.list);

    expect(list).toHaveBeenCalledWith(200, undefined);
    expect(await screen.findByText('CARREFOUR')).toBeTruthy();
    expect(screen.getByText('Uber ride')).toBeTruthy();
    expect(screen.getByText('Salary')).toBeTruthy();
    expect(screen.queryByText(tx.list.sampleTitle)).toBeNull();
  });

  it('shows a loader first, then the empty state when there is nothing yet', async () => {
    let answer: (value: TransactionPageResponse) => void = () => {};
    list.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));

    await renderRouter(APP_DIR, { initialUrl: toUrl(ROUTES.transactions.list) });
    expect(await screen.findByLabelText(tx.list.loading)).toBeTruthy();

    await act(async () => answer(page([])));
    await settle();
    expect(screen.queryByLabelText(tx.list.loading)).toBeNull();
    expect(screen.getByText(tx.list.emptyTitle)).toBeTruthy();
  });

  it('reports a failed load and loads again on Retry', async () => {
    list.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0)).mockResolvedValueOnce(page([carrefour]));

    await open(ROUTES.transactions.list);
    expect(await screen.findByText(tx.list.loadFailed)).toBeTruthy();
    expect(screen.getByText(strings.errors.codes.NETWORK_ERROR)).toBeTruthy();
    expect(screen.queryByText('CARREFOUR')).toBeNull();

    await press(screen.getByText(tx.list.retry));

    expect(list).toHaveBeenCalledTimes(2);
    expect(await screen.findByText('CARREFOUR')).toBeTruthy();
    expect(screen.queryByText(tx.list.loadFailed)).toBeNull();
  });

  it('opens the details of a listed transaction', async () => {
    list.mockResolvedValue(page([carrefour, uber]));
    byId.mockResolvedValue(uber);
    await open(ROUTES.transactions.list);

    await press(await screen.findByText('Uber ride'));

    expect(screen).toHavePathname(toUrl(ROUTES.transactions.details));
    expect(await screen.findByText(tx.details.title)).toBeTruthy();
    expect(screen.getByText(tx.details.sources.manual)).toBeTruthy();
  });
});

describe('Transaction details on the backend', () => {
  it('opened from Home before View all, it loads only that record and says it came from an SMS', async () => {
    byId.mockResolvedValue(carrefour);

    await open(ROUTES.transactions.details, '?id=tx-1');

    expect(screen).toHavePathname(toUrl(ROUTES.transactions.details));
    expect(await screen.findByText('CARREFOUR')).toBeTruthy();
    expect(byId).toHaveBeenCalledWith('tx-1');
    expect(list).not.toHaveBeenCalled();
    expect(screen.getByText(tx.details.sources.sms)).toBeTruthy();
    expect(screen.getByText('CIB Account •4821')).toBeTruthy();
  });

  it('steps back to View all when the record is not on the backend any more', async () => {
    byId.mockRejectedValue(new ApiError('NOT_FOUND', 404));
    list.mockResolvedValue(page([uber]));

    await open(ROUTES.transactions.details, '?id=tx-gone');

    expect(screen).toHavePathname(toUrl(ROUTES.transactions.list));
    expect(await screen.findByText('Uber ride')).toBeTruthy();
  });

  it('a record deleted since View all loaded it: the tap that opens it steps straight back', async () => {
    list.mockResolvedValue(page([carrefour, uber]));
    byId.mockRejectedValue(new ApiError('NOT_FOUND', 404));
    await open(ROUTES.transactions.list);

    // The 404 answers within the double-tap cooldown of the tap: the step back must not be dropped.
    await press(await screen.findByText('Uber ride'));

    expect(byId).toHaveBeenCalledWith('tx-2');
    expect(screen).toHavePathname(toUrl(ROUTES.transactions.list));
  });

  it('a failed load offers Retry instead of leaving', async () => {
    byId.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0)).mockResolvedValueOnce(carrefour);

    await open(ROUTES.transactions.details, '?id=tx-1');
    expect(await screen.findByText(tx.details.loadFailed)).toBeTruthy();
    expect(screen).toHavePathname(toUrl(ROUTES.transactions.details));

    await press(screen.getByText(tx.details.retry));

    expect(byId).toHaveBeenCalledTimes(2);
    expect(await screen.findByText('CARREFOUR')).toBeTruthy();
    expect(screen.getByText(tx.details.sources.sms)).toBeTruthy();
  });

  it('shows the fresh record when it changed since View all loaded it', async () => {
    list.mockResolvedValue(page([carrefour]));
    byId.mockResolvedValue({ ...carrefour, title: 'CARREFOUR MAADI' });
    await open(ROUTES.transactions.list);

    await press(await screen.findByText('CARREFOUR'));

    expect(await screen.findByText('CARREFOUR MAADI')).toBeTruthy();
  });
});
