import { getAccounts } from '@/api/endpoints/accounts';
import { getDashboard } from '@/api/endpoints/dashboard';
import { AccountResponse, DashboardResponse } from '@/api/types';
import { apiDashboardService } from '@/services/api/apiDashboardService';
import { apiTransactionService } from '@/services/api/apiTransactionService';
import { useSessionStore } from '@/store/sessionStore';

jest.mock('@/api/endpoints/accounts');
jest.mock('@/api/endpoints/dashboard');
jest.mock('@/api/endpoints/transactions');

const accounts = jest.mocked(getAccounts);
const dashboard = jest.mocked(getDashboard);

const signIn = () => useSessionStore.setState({ user: { fullName: 'User One', email: 'one@masroofy.app' } });
const signOut = () => useSessionStore.getState().signOut();

/** A promise the test resolves later: a request still on its way at sign-out. */
const later = <T,>() => {
  let resolve: (value: T) => void = () => {};
  const promise = new Promise<T>((done) => (resolve = done));
  return { promise, resolve };
};

const summary = (total: string): DashboardResponse => ({
  period: { month: '2026-12', label: 'December 2026', timezone: 'Africa/Cairo', asOf: '', currentMonth: true },
  baseCurrency: 'EGP',
  summary: { totalIncome: '30000.00', totalExpense: '850.00', net: '29150.00' },
  balance: {
    total,
    accounts: [{ id: 'acc-1', name: 'Cash', type: 'cash', currency: 'EGP', balance: total, balanceInBase: total }],
    unconvertedCurrencies: [],
  },
  recentTransactions: [],
  badges: { pendingReview: 2 },
});

const cash: AccountResponse = { id: 'acc-1', name: 'Cash', type: 'cash', currency: 'EGP' };

describe('the next user never sees the previous user’s data', () => {
  beforeEach(signIn);

  it('Home summary', async () => {
    dashboard.mockResolvedValueOnce(summary('29150.00'));
    await apiDashboardService.loadSummary();
    expect(apiDashboardService.getSummary().currentBalance).toBe(29150);

    const slow = later<DashboardResponse>();
    dashboard.mockReturnValueOnce(slow.promise);
    const loading = apiDashboardService.loadSummary();
    signOut();
    expect(apiDashboardService.getSummary()).toMatchObject({ currentBalance: 0, pendingReview: 0, recentTransactions: [] });

    slow.resolve(summary('99.00'));
    await loading;
    expect(apiDashboardService.getSummary().currentBalance).toBe(0);
  });

  it('accounts and recent searches', async () => {
    accounts.mockResolvedValueOnce([cash]);
    await apiTransactionService.loadAccounts();
    apiTransactionService.addRecentSearch('carrefour');
    expect(apiTransactionService.getAccounts()).toHaveLength(1);

    const slow = later<AccountResponse[]>();
    accounts.mockReturnValueOnce(slow.promise);
    const loading = apiTransactionService.loadAccounts();
    signOut();
    expect(apiTransactionService.getAccounts()).toEqual([]);
    expect(apiTransactionService.getRecentSearches()).toEqual([]);

    slow.resolve([cash]);
    await loading;
    expect(apiTransactionService.getAccounts()).toEqual([]);
  });
});
