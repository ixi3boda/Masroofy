import { act, fireEvent, renderRouter, screen } from 'expo-router/testing-library';
import { ROUTES } from '@/navigation/routes';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';

const APP_DIR = './src/app';

/** `/(app)/transactions/list` → `/transactions/list`: groups never show in the URL. */
const toUrl = (route: string) => route.replace(/\/\([^)]+\)/g, '');

/**
 * `renderRouter` runs on Jest's fake timers, so the clock only moves when a test moves it. Moving it
 * past the router's 400 ms double-tap guard (`navigation/router.ts`) also finishes the mock services' delays.
 */
const NAVIGATION_COOLDOWN_MS = 450;
const pause = () =>
  act(async () => {
    jest.advanceTimersByTime(NAVIGATION_COOLDOWN_MS);
  });

/** Presses, letting an async handler (a mock save, then a navigation) finish before the next step. */
const press = async (target: Parameters<typeof fireEvent.press>[0]) => {
  await pause();
  const pressing = fireEvent.press(target);
  await jest.advanceTimersByTimeAsync(NAVIGATION_COOLDOWN_MS);
  await pressing;
  await pause();
};

/** Buttons may end in an arrow, e.g. "Review message →". */
const startsWith = (text: string) => new RegExp(`^${text}`);

const signIn = () =>
  useSessionStore.setState({ user: { fullName: 'Demo User', email: 'demo@masroofy.app' }, sessionChecked: true });
const signOut = () => useSessionStore.setState({ user: null, sessionChecked: true });

const open = async (route: string, params = '') => {
  await renderRouter(APP_DIR, { initialUrl: `${toUrl(route)}${params}` });
};

const tap = async (text: string | RegExp) => press((await screen.findAllByText(text))[0]);

const tapLabel = async (label: string) => press(await screen.findByLabelText(label));

const expectScreen = async (route: string, title: string | RegExp) => {
  expect((await screen.findAllByText(title)).length).toBeGreaterThan(0);
  expect(screen).toHavePathname(toUrl(route));
};

const auth = strings.auth;
const tx = strings.transactions;
const sms = strings.sms;
const dashboard = strings.dashboard;

/** Every screen of the app, the params it needs and a line of copy that proves it rendered. */
const AUTH_SCREENS: [route: string, params: string, title: string][] = [
  [ROUTES.auth.welcome, '', auth.welcome.heading],
  [ROUTES.auth.signUp, '', auth.signUp.heading],
  [ROUTES.auth.login, '', auth.login.heading],
  [ROUTES.auth.forgotPassword, '', auth.forgotPassword.heading],
];

const APP_SCREENS: [route: string, params: string, title: string][] = [
  [ROUTES.app.home, '', dashboard.title],
  [ROUTES.transactions.list, '', tx.list.title],
  [ROUTES.transactions.filters, '', tx.filters.title],
  [ROUTES.transactions.filtered, '?type=expense&categories=groceries', tx.filtered.title],
  [ROUTES.transactions.search, '', tx.search.title],
  [ROUTES.transactions.details, '?id=txn-1', tx.details.title],
  [ROUTES.transactions.add, '', tx.form.expense.screenTitle],
  [ROUTES.transactions.add, '?tab=income', tx.form.income.screenTitle],
  [ROUTES.transactions.edit, '?id=txn-1', tx.edit.title],
  [ROUTES.sms.messages, '', sms.messages.title],
  [ROUTES.sms.messages, '?tab=reviewed', sms.messages.title],
  [ROUTES.sms.import, '', sms.import.title],
  [ROUTES.sms.importFailed, '', sms.importFailed.title],
  [ROUTES.sms.reviewMatch, '?id=sms-cib-1', sms.review.title],
  [ROUTES.sms.reviewUnmatched, '?id=sms-bm-1', sms.review.title],
  [ROUTES.sms.classifyWithdrawal, '?id=sms-nbe-1', sms.review.withdrawal.title],
];

describe('every screen opens', () => {
  describe('signed out', () => {
    beforeEach(signOut);
    it.each(AUTH_SCREENS)('%s%s', async (route, params, title) => {
      await open(route, params);
      await expectScreen(route, title);
    });
  });

  describe('signed in', () => {
    beforeEach(signIn);
    it.each(APP_SCREENS)('%s%s', async (route, params, title) => {
      await open(route, params);
      await expectScreen(route, title);
    });
  });
});

describe('Home buttons reach every Transactions and SMS screen', () => {
  beforeEach(signIn);

  it('View All → All Transactions → Filters → Filtered result', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.recentTransactions.viewAll);
    await expectScreen(ROUTES.transactions.list, tx.list.title);

    await tap(tx.list.filters);
    await expectScreen(ROUTES.transactions.filters, tx.filters.title);

    await tap(strings.categories.groceries);
    await tap(tx.filters.apply);
    await expectScreen(ROUTES.transactions.filtered, tx.filtered.title);
  });

  it('All Transactions → Search', async () => {
    await open(ROUTES.transactions.list);
    await tap(tx.list.searchPlaceholder);
    await expectScreen(ROUTES.transactions.search, tx.search.title);
  });

  it('recent transaction → Details → Edit', async () => {
    await open(ROUTES.app.home);
    await tap('Carrefour');
    await expectScreen(ROUTES.transactions.details, tx.details.title);

    await tap(tx.details.edit);
    await expectScreen(ROUTES.transactions.edit, tx.edit.title);
  });

  it('Add Transaction (quick action and + button) → Category picker', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.quickActions.addTransaction);
    await expectScreen(ROUTES.transactions.add, tx.form.expense.screenTitle);

    await open(ROUTES.app.home);
    await tapLabel(strings.common.tabs.add);
    await expectScreen(ROUTES.transactions.add, tx.form.expense.screenTitle);

    await tap(tx.form.categoryPlaceholder);
    await expectScreen(ROUTES.transactions.category, tx.categoryPicker.expense.title);
  });

  it('SMS Detection → Bank Messages → Import', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.quickActions.smsDetection);
    await expectScreen(ROUTES.sms.messages, sms.messages.title);

    await tap(sms.messages.importButton);
    await expectScreen(ROUTES.sms.import, sms.import.title);
  });

  it('Bank Messages → each review screen', async () => {
    const reviews: [route: string, title: string][] = [
      [ROUTES.sms.reviewMatch, sms.review.title],
      [ROUTES.sms.classifyWithdrawal, sms.review.withdrawal.title],
      [ROUTES.sms.reviewUnmatched, sms.review.title],
    ];
    for (const [index, [route, title]] of reviews.entries()) {
      await open(ROUTES.sms.messages);
      const buttons = await screen.findAllByText(startsWith(sms.messages.reviewMessage));
      await press(buttons[index]);
      await expectScreen(route, title);
    }
  });

  it('confirming a match → SMS Confirmed → reviewed list → View transaction', async () => {
    await open(ROUTES.sms.reviewMatch, '?id=sms-cib-1');
    await tap(sms.review.match.confirm);
    await expectScreen(ROUTES.sms.matchConfirmed, sms.matchConfirmed.title);

    await tap(sms.matchConfirmed.viewDetails);
    await expectScreen(ROUTES.sms.messages, sms.messages.title);

    await tap(startsWith(sms.messages.viewTransaction));
    await expectScreen(ROUTES.transactions.details, tx.details.title);
  });
});
