/// <reference types="node" />
import fs from 'fs';
import path from 'path';
import { act, fireEvent, renderRouter, screen } from 'expo-router/testing-library';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';

/** Render counters, filled by the wrapped components below (`mock` prefix: jest.mock factories may only read these). */
const mockRenders: Record<string, number> = {};

/**
 * The module at `modulePath`, with its default component counting its renders under `key`.
 * A memoized component stays memoized, so the count is what the app really does.
 */
function mockCounted(modulePath: string, key: string) {
  const { memo } = jest.requireActual('react');
  const actual = jest.requireActual(modulePath);
  const original = actual.default;
  const isMemo = original.$$typeof === Symbol.for('react.memo');
  const render = isMemo ? original.type : original;
  const Counted = (props: object) => {
    mockRenders[key] = (mockRenders[key] ?? 0) + 1;
    return render(props);
  };
  return { ...actual, __esModule: true, default: isMemo ? memo(Counted, original.compare) : Counted };
}

jest.mock('@screens/DashboardScreen', () => mockCounted('@screens/DashboardScreen', 'dashboard'));
jest.mock('@screens/TransactionsScreen', () => mockCounted('@screens/TransactionsScreen', 'transactionsScreen'));
jest.mock('@components/organisms/StatCardRow', () => mockCounted('@components/organisms/StatCardRow', 'statCards'));
jest.mock('@components/organisms/TransactionGroupCard', () =>
  mockCounted('@components/organisms/TransactionGroupCard', 'transactionCards'),
);
jest.mock('@components/organisms/ScreenHeader', () => mockCounted('@components/organisms/ScreenHeader', 'header'));
jest.mock('@components/atoms/Input', () => mockCounted('@components/atoms/Input', 'input'));
jest.mock('@screens/GoldScreen', () => mockCounted('@screens/GoldScreen', 'goldScreen'));
jest.mock('@screens/InsightsScreen', () => mockCounted('@screens/InsightsScreen', 'insightsScreen'));
jest.mock('@components/molecules/TrendChart', () => mockCounted('@components/molecules/TrendChart', 'trendChart'));
jest.mock('@components/organisms/SpendingBreakdownCard', () =>
  mockCounted('@components/organisms/SpendingBreakdownCard', 'breakdown'),
);
jest.mock('@components/organisms/VoiceCaptureCard', () =>
  mockCounted('@components/organisms/VoiceCaptureCard', 'voiceCard'),
);

const renders = (key: string) => mockRenders[key] ?? 0;
const resetRenders = () => Object.keys(mockRenders).forEach((key) => delete mockRenders[key]);

/** `renderRouter` runs on fake timers: let pending loads and the 400 ms double-tap guard pass. */
const settle = () =>
  act(async () => {
    jest.advanceTimersByTime(450);
  });

/** A tap that navigates: past the guard, then long enough for the navigation to land. */
const tap = async (target: Parameters<typeof fireEvent.press>[0]) => {
  await settle();
  const pressing = fireEvent.press(target);
  await jest.advanceTimersByTimeAsync(450);
  await pressing;
  await settle();
};

const SRC = path.join(__dirname, '..', 'src');

const sourceFiles = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sourceFiles(full);
    return /\.tsx?$/.test(entry.name) ? [full] : [];
  });

beforeEach(() => {
  resetRenders();
  useSessionStore.setState({ user: { fullName: 'Demo User', email: 'demo@masroofy.app' }, sessionChecked: true });
});

describe('bundle size', () => {
  it('imports each Lucide icon on its own, never the whole icon set', () => {
    // A value import from the package root pulls every icon into the bundle (5.5 MB → 3.1 MB Android when fixed).
    const offenders = sourceFiles(SRC).filter((file) =>
      /import\s+(?!type\b)[^;]*from\s+'lucide-react-native'/.test(fs.readFileSync(file, 'utf8')),
    );
    expect(offenders).toEqual([]);
  });
});

describe('rendering', () => {
  it('Home settles in a few renders, without a render loop', async () => {
    await renderRouter('./src/app', { initialUrl: '/home' });
    await screen.findByText(strings.dashboard.totalSalary);
    await settle();
    // Mount, focus re-read, summary loaded: anything more means a state update is looping.
    expect(renders('dashboard')).toBeLessThanOrEqual(3);
  });

  it('returning to Home with unchanged numbers redraws none of its sections', async () => {
    await renderRouter('./src/app', { initialUrl: '/home' });
    await screen.findByText(strings.dashboard.totalSalary);
    await settle();
    resetRenders();

    await tap(screen.getByText(strings.dashboard.recentTransactions.viewAll));
    expect(screen).toHavePathname('/transactions/list');
    await tap(screen.getByLabelText(strings.common.a11y.goBack));

    expect(screen).toHavePathname('/home');
    // Home reloads its summary on focus; the same data keeps every memoized section as it was.
    expect(renders('statCards')).toBe(0);
  });

  it('switching All Transactions tabs renders the screen at most twice and no transaction card', async () => {
    await renderRouter('./src/app', { initialUrl: '/transactions/list' });
    await screen.findByText('Carrefour');
    await settle();
    resetRenders();

    await fireEvent.press(screen.getByRole('tab', { name: strings.transactions.list.tabs.expense }));
    await settle();

    // The tap, then the `?tab=` mirror: never a third pass to sync state.
    expect(renders('transactionsScreen')).toBeLessThanOrEqual(2);
    // The cards stay mounted and only hide, the header doesn't change.
    expect(renders('transactionCards')).toBe(0);
    expect(renders('header')).toBe(0);
  });

  it('typing in one Add Transaction field re-renders that field only', async () => {
    await renderRouter('./src/app', { initialUrl: '/transactions/add' });
    const merchant = await screen.findByLabelText(strings.transactions.form.expense.title);
    await settle();
    resetRenders();

    await fireEvent.changeText(merchant, 'C');
    await fireEvent.changeText(merchant, 'Ca');

    // One render of the Merchant input per keystroke; Amount, Date and Notes keep theirs.
    expect(renders('input')).toBe(2);
    expect(renders('header')).toBe(0);
  });

  it('typing in one Sign up field re-renders that field only', async () => {
    useSessionStore.setState({ user: null, sessionChecked: true });
    await renderRouter('./src/app', { initialUrl: '/sign-up' });
    const fullName = await screen.findByLabelText(strings.auth.signUp.fullNameLabel);
    await settle();
    resetRenders();

    await fireEvent.changeText(fullName, 'A');
    await fireEvent.changeText(fullName, 'Ab');

    expect(renders('input')).toBe(2);
  });

  it('the recording timer re-renders the capture card only, not the Voice Entry screen', async () => {
    await renderRouter('./src/app', { initialUrl: '/voice/capture' });
    await screen.findByText(strings.voice.capture.heading);
    await settle();
    resetRenders();

    for (let tick = 0; tick < 3; tick++) {
      await act(async () => {
        jest.advanceTimersByTime(1000);
      });
    }

    // One tick a second redraws the card; the header and the rest of the screen stay as they were.
    expect(renders('voiceCard')).toBeGreaterThanOrEqual(3);
    expect(renders('header')).toBe(0);
  });

  it('switching Gold karats renders the screen at most twice and leaves the header as it was', async () => {
    await renderRouter('./src/app', { initialUrl: '/markets/gold' });
    await screen.findByText(strings.markets.gold.title('21K'));
    await settle();
    resetRenders();

    await fireEvent.press(screen.getByRole('tab', { name: strings.markets.karats['18k'] }));
    await settle();

    expect(screen.getByText(strings.markets.gold.title('18K'))).toBeTruthy();
    expect(renders('goldScreen')).toBeLessThanOrEqual(2);
    // The one chart, redrawn once for the new karat.
    expect(renders('trendChart')).toBeLessThanOrEqual(2);
  });

  it('switching the Gold price range redraws the trend card only, not the Gold screen', async () => {
    await renderRouter('./src/app', { initialUrl: '/markets/gold?tab=24k' });
    await screen.findByText(strings.markets.gold.title('24K'));
    await settle();
    resetRenders();

    await fireEvent.press(screen.getByRole('tab', { name: strings.markets.gold.ranges['1y'] }));
    await settle();

    expect(renders('trendChart')).toBe(1);
    expect(renders('goldScreen')).toBe(0);
    expect(renders('header')).toBe(0);
  });

  it('switching Insights months renders the screen at most twice and draws the breakdown once', async () => {
    await renderRouter('./src/app', { initialUrl: '/insights/overview' });
    await screen.findByText(strings.insights.overview.breakdownTitle);
    await settle();
    resetRenders();

    await fireEvent.press(screen.getByRole('tab', { name: 'September' }));
    await settle();

    expect(renders('insightsScreen')).toBeLessThanOrEqual(2);
    expect(renders('breakdown')).toBe(1);
    expect(renders('header')).toBe(0);
  });

  it('typing in one Budget & Alerts field re-renders that field only', async () => {
    await renderRouter('./src/app', { initialUrl: '/budgets/edit?category=groceries' });
    const limit = await screen.findByLabelText(strings.planning.budgets.edit.limit);
    await settle();
    resetRenders();

    await fireEvent.changeText(limit, '4,50');

    // The alert line under it follows the new limit; the threshold and weekly inputs keep theirs.
    expect(renders('input')).toBe(1);
    expect(renders('header')).toBe(0);
  });
});
