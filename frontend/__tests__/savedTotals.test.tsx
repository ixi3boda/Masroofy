import { act, renderRouter, screen } from 'expo-router/testing-library';
import { getDashboard } from '@/api/endpoints/dashboard';
import { DashboardResponse } from '@/api/types';
import { ROUTES } from '@/navigation/routes';
import { dashboardService } from '@/services/dashboardService';
import { useSessionStore } from '@/store/sessionStore';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { formatCurrency } from '@/utils/formatters';
import { toVoiceDraft } from '@/utils/voice';

/**
 * The screens shown right after a save, with the dashboard on the real backend: the month's totals
 * they show are loaded when they open, so they include the save, not the summary Home cached before it.
 */

jest.mock('@/config/env', () => {
  const actual = jest.requireActual('@/config/env');
  return {
    ...actual,
    getDataSource: (service: string) => (service === 'dashboard' ? 'api' : actual.getDataSource(service)),
    isMockSource: (service: string) => service !== 'dashboard' && actual.isMockSource(service),
  };
});
jest.mock('@/api/endpoints/dashboard');

const dashboard = jest.mocked(getDashboard);

const APP_DIR = './src/app';
const toUrl = (route: string) => route.replace(/\/\([^)]+\)/g, '');

const response = (totalExpense: string, total: string): DashboardResponse => ({
  period: { month: '2026-10', label: 'October 2026', timezone: 'Africa/Cairo', asOf: '2026-10-28T12:00:00Z', currentMonth: true },
  baseCurrency: 'EGP',
  summary: { totalIncome: '25000.00', totalExpense, net: '0.00' },
  balance: {
    total,
    accounts: [{ id: 'acc-1', name: 'CIB Account', type: 'card', currency: 'EGP', balance: total, balanceInBase: total }],
    unconvertedCurrencies: [],
  },
  recentTransactions: [],
  badges: { pendingReview: 0 },
});

/** What Home cached before the save, and what the backend has after it. */
const BEFORE = response('10065.00', '14935.00');
const AFTER = response('10315.00', '14685.00');
const [stale, fresh] = [formatCurrency(10065), formatCurrency(10315)];
const balance = formatCurrency(14685);

const settle = () =>
  act(async () => {
    await jest.advanceTimersByTimeAsync(450);
  });

const open = async (route: string, params: string) => {
  await renderRouter(APP_DIR, { initialUrl: `${toUrl(route)}${params}` });
  await settle();
};

beforeEach(async () => {
  useSessionStore.setState({ user: { fullName: 'Demo User', email: 'demo@masroofy.app' }, sessionChecked: true });
  // Home loaded the summary before the save.
  dashboard.mockReset().mockResolvedValueOnce(BEFORE);
  await dashboardService.loadSummary();
  dashboard.mockResolvedValue(AFTER);
});

afterEach(() => {
  useSessionStore.getState().signOut();
});

describe('totals after a save, dashboard on the backend', () => {
  it('Transaction Saved shows the month spending with the new expense in it', async () => {
    // txn-3: Vodafone, an expense of this month.
    await open(ROUTES.transactions.saved, '?id=txn-3');

    const copy = strings.transactions.saved.expense;
    expect(await screen.findByText(copy.included('October', fresh))).toBeTruthy();
    expect(screen.queryByText(copy.included('October', stale))).toBeNull();
    expect(dashboard).toHaveBeenCalledTimes(2);
  });

  it('Transaction Saved shows no total until it has loaded', async () => {
    dashboard.mockReturnValueOnce(new Promise(() => {}));

    await open(ROUTES.transactions.saved, '?id=txn-3');

    expect(await screen.findByText(strings.transactions.saved.expense.heading)).toBeTruthy();
    expect(screen.queryByText(strings.transactions.saved.expense.included('October', stale))).toBeNull();
  });

  it('Voice Entries Saved says where spending and balance now stand', async () => {
    await open(ROUTES.voice.saved, '?added=txn-3');

    expect(await screen.findByText(strings.voice.saved.bannerMessage('October', fresh, balance))).toBeTruthy();
    expect(screen.queryByText(strings.voice.saved.bannerMessage('October', stale, formatCurrency(14935)))).toBeNull();
  });

  it('Voice Entry Confirmed shows the current totals', async () => {
    useVoiceEntryStore.setState({
      transcript: 'I spent 120 on Uber',
      drafts: [toVoiceDraft({ type: 'expense', amount: 120, merchant: 'Uber', category: 'transport', date: '2026-10-28', accountId: 'cash' })],
    });

    // txn-2: the Uber expense already recorded.
    await open(ROUTES.voice.match, '?id=txn-2');

    const copy = strings.voice.match;
    expect(await screen.findByText(copy.outcomeMessage('October', fresh, balance, formatCurrency(120)))).toBeTruthy();
  });
});
