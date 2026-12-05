import { act, fireEvent, renderRouter, screen } from 'expo-router/testing-library';
import { NAVIGATION_COOLDOWN_MS as GUARD_MS } from '@/navigation/router';
import { ROUTES } from '@/navigation/routes';
import { smsService } from '@/services/smsService';
import { transactionService } from '@/services/transactionService';
import { BankMessage } from '@/types/sms';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';
import { ApiError } from '@/utils/errors';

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
const voice = strings.voice;
const salary = strings.planning.salary;
const budgets = strings.planning.budgets;
const savings = strings.planning.savings;

/** Lets the mock recording, interpretation and saves run for `ms` of fake time. */
const wait = (ms: number) =>
  act(async () => {
    await jest.advanceTimersByTimeAsync(ms);
  });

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
  [ROUTES.voice.entry, '', voice.entry.heading],
  [ROUTES.voice.capture, '', voice.capture.heading],
  [ROUTES.voice.error, '', voice.error.heading],
  [ROUTES.salary.setup, '', salary.setup.title],
  [ROUTES.salary.schedule, '', salary.schedule.title],
  [ROUTES.salary.saved, '', salary.saved.heading],
  [ROUTES.budgets.overview, '', budgets.overview.title],
  [ROUTES.budgets.edit, '?category=groceries', budgets.edit.title],
  [ROUTES.budgets.saved, '?category=groceries', budgets.saved.heading('Groceries')],
  [ROUTES.budgets.thresholdAlert, '?category=groceries', budgets.thresholdPreview.heading('Groceries')],
  [ROUTES.budgets.exceededLimit, '?category=rent', budgets.exceededPreview.heading],
  [ROUTES.budgets.create, '', budgets.create.title],
  [ROUTES.budgets.created, '?category=rent', budgets.created.heading('Rent')],
  [ROUTES.savings.goals, '', savings.goals.title],
  [ROUTES.savings.goal, '?id=goal-emergency', 'Emergency fund'],
  [ROUTES.savings.form, '', savings.form.createTitle],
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

  it('Details → Edit → Delete goes back to the list, not to a blank Details', async () => {
    // Answers like the mock but keeps its data: the other tests still need this transaction.
    const deleting = jest
      .spyOn(transactionService, 'deleteTransaction')
      .mockImplementation(() => new Promise((resolve) => setTimeout(resolve, 300)));
    const app = await renderRouter(APP_DIR, { initialUrl: toUrl(ROUTES.app.home) });
    await tap(dashboard.recentTransactions.viewAll);
    await expectScreen(ROUTES.transactions.list, tx.list.title);
    await tap('Carrefour');
    await tap(tx.details.edit);
    await expectScreen(ROUTES.transactions.edit, tx.edit.title);

    await tap(tx.edit.delete);
    await pause();
    const pressing = fireEvent.press((await screen.findAllByText(tx.deleteDialog.confirm))[0]);
    // Step through the delete and the navigation after it: the deleted transaction's Details must never
    // show again. (Going back to it, then back again, can leave it blank: the router drops the second back.)
    const visited = new Set<string>();
    for (let step = 0; step < 100; step += 1) {
      await jest.advanceTimersByTimeAsync(10);
      visited.add(app.getPathname());
    }
    await pressing;
    await pause();
    expect(visited).not.toContain(toUrl(ROUTES.transactions.details));

    await expectScreen(ROUTES.transactions.list, tx.list.title);
    expect(deleting).toHaveBeenCalledTimes(1);
    deleting.mockRestore();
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

  it('the date is picked from a calendar, never typed', async () => {
    await open(ROUTES.transactions.add);
    await tap('28 Oct 2026');
    await tapLabel('27 October 2026');
    expect(await screen.findByText('27 Oct 2026')).toBeTruthy();
    // Today (28 Oct in mock mode) is the latest day a transaction can have.
    await tap('27 Oct 2026');
    expect(screen.getByLabelText('29 October 2026')).toBeDisabled();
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

  it('an import answered instantly (the API) still hands off from Reviewing Message to its review', async () => {
    // The API has no artificial delays: the import answers and the details are read at once.
    const message = smsService.getMessage('sms-bm-1') ?? null;
    const importing = jest.spyOn(smsService, 'importMessage').mockResolvedValue(message);
    const extracting = jest.spyOn(smsService, 'extractDetails').mockResolvedValue('unmatched');
    await open(ROUTES.sms.import);
    await fireEvent.changeText(await screen.findByLabelText(sms.import.fieldLabel), message?.body ?? '');
    await tap(sms.import.consentTitle);
    await pause();
    // Import answers, Reviewing Message opens and reads the details, all without the clock moving.
    await fireEvent.press((await screen.findAllByText(sms.import.submit))[0]);
    await act(async () => {});
    await wait(GUARD_MS * 2);
    await expectScreen(ROUTES.sms.reviewUnmatched, sms.review.title);
    importing.mockRestore();
    extracting.mockRestore();
  });

  it('Bank Messages: a reviewed SMS without a match is listed, and each bank is named once', async () => {
    const base = { body: 'CIB: Purchase', kind: 'purchase', cardLast4: '4821' } as const;
    const messages: BankMessage[] = [
      { ...base, id: 'n-1', bank: 'CIB', receivedAt: '2026-10-30T21:10', amount: 75, status: 'new', merchant: 'UBER' },
      { ...base, id: 'n-2', bank: 'CIB', receivedAt: '2026-10-28T14:32', amount: 850, status: 'new' },
      {
        ...base,
        id: 'r-1',
        bank: 'NBE',
        receivedAt: '2026-10-29T10:05',
        amount: 120.5,
        status: 'reviewed',
        merchant: 'METRO',
        reviewedAt: '2026-10-29T12:00:00Z',
      },
    ];
    const listing = jest.spyOn(smsService, 'getMessages').mockReturnValue(messages);
    const loading = jest.spyOn(smsService, 'loadMessages').mockResolvedValue(messages);

    await open(ROUTES.sms.messages);
    expect(await screen.findByText(sms.messages.newFootnote('CIB'))).toBeTruthy();

    await open(ROUTES.sms.messages, '?tab=reviewed');
    expect(await screen.findByText(sms.messages.reviewedRowTitle('NBE', 'METRO'))).toBeTruthy();
    expect(screen.getByText(sms.messages.reviewedSavedChip)).toBeTruthy();
    expect(screen.queryByText(sms.messages.emptyReviewedTitle)).toBeNull();

    listing.mockRestore();
    loading.mockRestore();
  });

  it('Review Bank SMS saves the verified details → SMS Confirmation says it was saved', async () => {
    await open(ROUTES.sms.reviewUnmatched, '?id=sms-bm-1');
    await tap(sms.review.unmatched.submit);
    expect(await screen.findByText(sms.review.unmatched.checksRequired)).toBeTruthy();
    expect(smsService.getMessage('sms-bm-1')?.status).toBe('new');

    await tap(sms.review.unmatched.accountPlaceholder);
    await tap('Cash');
    await tap(sms.review.unmatched.checkDetails);
    await tap(sms.review.unmatched.checkAccount);
    await tap(sms.review.unmatched.submit);

    await expectScreen(ROUTES.sms.reviewedPreview, sms.reviewedPreview.savedHeading);
    expect(screen.queryByText(sms.reviewedPreview.notSavedChip)).toBeNull();
    expect(screen.queryByText(sms.reviewedPreview.bannerTitle)).toBeNull();
    expect(smsService.getMessage('sms-bm-1')?.status).toBe('reviewed');
  });

  describe('saving from Review Bank SMS', () => {
    const copy = sms.review.unmatched;
    const reviewed = (message: BankMessage): BankMessage => ({ ...message, status: 'reviewed' });

    /** Opens 04-06 for a message and fills in what the save needs: Cash and both checks. */
    const openFilled = async (id: string) => {
      await open(ROUTES.sms.reviewUnmatched, `?id=${id}`);
      await tap(copy.accountPlaceholder);
      await tap('Cash');
      await tap(copy.checkDetails);
      await tap(copy.checkAccount);
    };
    const submit = () => screen.findByLabelText(copy.submit);

    afterEach(() => jest.restoreAllMocks());

    it('a double tap saves once: the button is off until the save answers', async () => {
      const message = smsService.getMessage('sms-bm-1')!;
      let answer: (saved: BankMessage) => void = () => {};
      const save = jest
        .spyOn(smsService, 'saveReviewed')
        .mockReturnValue(new Promise((resolve) => (answer = resolve)));
      await openFilled('sms-bm-1');
      await pause();

      await act(async () => {
        fireEvent.press(await submit());
      });
      await act(async () => {
        fireEvent.press(await submit());
      });
      await act(async () => {
        fireEvent.press(await submit());
      });
      expect(save).toHaveBeenCalledTimes(1);
      expect(await submit()).toBeDisabled();
      expect(screen).toHavePathname(toUrl(ROUTES.sms.reviewUnmatched));

      await act(async () => answer(reviewed(message)));
      await wait(GUARD_MS * 2);
      await expectScreen(ROUTES.sms.reviewedPreview, sms.reviewedPreview.savedHeading);
      expect(save).toHaveBeenCalledTimes(1);
    });

    it.each([
      [
        'a field the server rejects',
        new ApiError('VALIDATION_FAILED', 400, 'Invalid', [{ field: 'accountId', code: 'NotNull' }]),
        strings.errors.fields.NotNull!,
      ],
      [
        'a message already reviewed on another device',
        new ApiError('PENDING_TRANSACTION_RESOLVED', 409),
        strings.errors.codes.PENDING_TRANSACTION_RESOLVED,
      ],
      ['no connection', new ApiError('NETWORK_ERROR', 0), strings.errors.codes.NETWORK_ERROR],
    ])('%s: stays on the form with the reason, and a retry saves', async (_case, error, reason) => {
      const message = smsService.getMessage('sms-bm-1')!;
      const save = jest
        .spyOn(smsService, 'saveReviewed')
        .mockRejectedValueOnce(error)
        .mockResolvedValueOnce(reviewed(message));
      await openFilled('sms-bm-1');

      await press(await submit());
      expect(await screen.findByText(copy.saveFailed)).toBeTruthy();
      expect(screen.getByText(reason)).toBeTruthy();
      expect(screen).toHavePathname(toUrl(ROUTES.sms.reviewUnmatched));
      expect(await submit()).toBeEnabled();

      await press(await submit());
      await expectScreen(ROUTES.sms.reviewedPreview, sms.reviewedPreview.savedHeading);
      expect(save).toHaveBeenCalledTimes(2);
    });

    it('nothing is sent until the form is complete', async () => {
      const save = jest.spyOn(smsService, 'saveReviewed');
      await open(ROUTES.sms.reviewUnmatched, '?id=sms-bm-1');
      await press(await submit());
      expect(await screen.findByText(sms.review.errors.account)).toBeTruthy();
      expect(screen.getByText(copy.checksRequired)).toBeTruthy();
      expect(save).not.toHaveBeenCalled();
    });

    it('money received is reviewed and saved as an income', async () => {
      const income: BankMessage = {
        id: 'in-1',
        bank: 'CIB',
        receivedAt: '2026-10-27T07:43',
        body: 'CIB: You received EGP 100.00 from AHMED via InstaPay on 27/10/2026 07:43',
        amount: 100,
        kind: 'income',
        status: 'new',
        merchant: 'AHMED',
      };
      const getMessage = smsService.getMessage.bind(smsService);
      jest.spyOn(smsService, 'getMessage').mockImplementation((id) => (id === 'in-1' ? income : getMessage(id)));
      const save = jest.spyOn(smsService, 'saveReviewed').mockResolvedValue(reviewed(income));

      await open(ROUTES.sms.reviewUnmatched, '?id=in-1');
      expect(await screen.findByText(copy.senderLabel)).toBeTruthy();
      expect(screen.queryByText(copy.merchantLabel)).toBeNull();

      await tap(copy.categoryPlaceholder);
      expect(screen.queryByText(strings.categories.groceries)).toBeNull();
      await tap(strings.categories.gift);
      await tap(copy.accountPlaceholder);
      await tap('Cash');
      await tap(copy.checkDetails);
      await tap(copy.checkAccount);
      await press(await submit());

      expect(save).toHaveBeenCalledWith('in-1', {
        type: 'income',
        category: 'gift',
        amount: 100,
        title: 'AHMED',
        accountId: 'cash',
        date: '2026-10-27',
      });
      await expectScreen(ROUTES.sms.reviewedPreview, sms.reviewedPreview.savedHeading);
    });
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

describe('Voice entry', () => {
  beforeEach(signIn);

  it('Home → consent → record → review → existing Uber record → link, no duplicate', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.quickActions.voiceEntry);
    await expectScreen(ROUTES.voice.entry, voice.entry.heading);

    // Recording needs consent first.
    await tap(voice.entry.start);
    await screen.findByText(voice.entry.consentRequired);
    await tap(voice.entry.consentTitle);
    await tap(voice.entry.start);
    await expectScreen(ROUTES.voice.capture, voice.capture.heading);

    await wait(2500);
    await tap(voice.capture.review);
    await expectScreen(ROUTES.voice.processing, voice.processing.heading);

    await wait(1500);
    await expectScreen(ROUTES.voice.review, voice.review.title);
    await tap(voice.review.save);
    await expectScreen(ROUTES.voice.match, voice.match.heading('Uber'));

    await tap(voice.match.link);
    await expectScreen(ROUTES.app.home, dashboard.title);
  });

  it('stopping before any speech → no speech screen → retry', async () => {
    await open(ROUTES.voice.capture);
    await tap(voice.capture.review);
    await expectScreen(ROUTES.voice.error, voice.error.heading);

    await tap(voice.error.retry);
    await expectScreen(ROUTES.voice.capture, voice.capture.heading);
  });
});

describe('Budgets & Planning', () => {
  beforeEach(signIn);

  it('Home → Budgets → Edit Groceries → Save → Budget Saved → threshold alert preview', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.moreActions.budgets);
    await expectScreen(ROUTES.budgets.overview, budgets.overview.title);

    // Most used first: Rent (100%), then Groceries (75%).
    const edits = await screen.findAllByText(startsWith(budgets.card.edit));
    await press(edits[1]);
    await expectScreen(ROUTES.budgets.edit, budgets.edit.title);

    await tap(budgets.edit.save);
    await expectScreen(ROUTES.budgets.saved, budgets.saved.heading('Groceries'));

    await tap(budgets.saved.review);
    await expectScreen(ROUTES.budgets.thresholdAlert, budgets.thresholdPreview.heading('Groceries'));
  });

  it('a fully used budget previews the exceeded-limit alert', async () => {
    await open(ROUTES.budgets.saved, '?category=rent');
    await tap(budgets.saved.review);
    await expectScreen(ROUTES.budgets.exceededLimit, budgets.exceededPreview.heading);
  });

  it('an invalid budget is not saved', async () => {
    await open(ROUTES.budgets.edit, '?category=groceries');
    await fireEvent.changeText(await screen.findByLabelText(budgets.edit.limit), '');
    await tap(budgets.edit.save);
    await screen.findByText(budgets.edit.errorTitle);
    expect(screen).toHavePathname(toUrl(ROUTES.budgets.edit));
  });

  it('Create budget → Entertainment → Budget Saved → View budgets', async () => {
    await open(ROUTES.budgets.overview);
    await tap(budgets.overview.create);
    await expectScreen(ROUTES.budgets.create, budgets.create.title);

    await tap(budgets.create.categoryPlaceholder);
    await tap(strings.categories.entertainment);
    await fireEvent.changeText(await screen.findByLabelText(budgets.create.limit), '2,000');
    await tap(budgets.create.submit);
    await expectScreen(ROUTES.budgets.created, budgets.created.heading('Entertainment'));

    await tap(budgets.created.viewBudgets);
    await expectScreen(ROUTES.budgets.overview, strings.categories.entertainment);
  });

  it('Home → Salary Setup → Schedule → Done → Save → Plan saved', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.moreActions.salarySetup);
    await expectScreen(ROUTES.salary.setup, salary.setup.title);

    await tap(salary.frequencies.monthly);
    await expectScreen(ROUTES.salary.schedule, salary.schedule.title);
    await tap(salary.schedule.done);
    await expectScreen(ROUTES.salary.setup, salary.setup.title);

    await tap(salary.setup.save);
    await expectScreen(ROUTES.salary.saved, salary.saved.heading);
  });

  it('Home → Savings → goal detail → Edit goal; Add a goal → its detail', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.moreActions.savings);
    await expectScreen(ROUTES.savings.goals, savings.goals.title);

    await tap('Emergency fund');
    await expectScreen(ROUTES.savings.goal, savings.detail.guideTitle);
    await tap(savings.detail.edit);
    await expectScreen(ROUTES.savings.form, savings.form.editTitle);

    await open(ROUTES.savings.goals);
    await tap(savings.goals.add);
    await fireEvent.changeText(await screen.findByLabelText(savings.form.name), 'New car');
    await fireEvent.changeText(screen.getByLabelText(savings.form.target), '60,000');
    await fireEvent.changeText(screen.getByLabelText(savings.form.monthly), '5,000');
    await tap(savings.form.save);
    await expectScreen(ROUTES.savings.goal, 'New car');
  });
});
