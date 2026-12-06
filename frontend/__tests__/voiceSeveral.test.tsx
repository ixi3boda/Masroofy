import { screen } from 'expo-router/testing-library';
import { mockVoiceService } from '@/mocks/services/mockVoiceService';
import { ROUTES } from '@/navigation/routes';
import { transactionService } from '@/services/transactionService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { toVoiceDraft } from '@/utils/voice';
import { expectScreen, open, press, signIn, startsWith, tap, wait } from './support/router';

const voice = strings.voice;
const reviewAll = voice.reviewAll;

/** Interpreting takes 1.2 s in the mock. */
const INTERPRET_MS = 1500;
/** Saving several transactions waits on the mock for each one. */
const SAVE_ALL_MS = 3000;

const saveAll = async (count: number) => press((await screen.findAllByText(startsWith(reviewAll.save(count))))[0], SAVE_ALL_MS);

const interpret = async (transcript: string) => {
  jest.useFakeTimers();
  const reading = mockVoiceService.interpret(transcript);
  await jest.advanceTimersByTimeAsync(INTERPRET_MS);
  const result = await reading;
  jest.useRealTimers();
  return result.map(({ type, amount, merchant, category }) => ({ type, amount, merchant, category }));
};

describe('one recording, several transactions', () => {
  it('splits the words into one transaction per amount, each an expense or an income', async () => {
    expect(await interpret('I purchased with 100 and got 200 and bought another 500')).toEqual([
      { type: 'expense', amount: 100, merchant: '', category: 'other' },
      { type: 'income', amount: 200, merchant: '', category: 'otherIncome' },
      { type: 'expense', amount: 500, merchant: '', category: 'other' },
    ]);
  });

  it('reads Egyptian Arabic too', async () => {
    expect(await interpret('دفعت ١٠٠ في كارفور و قبضت ٢٠٠٠ مرتب')).toEqual([
      { type: 'expense', amount: 100, merchant: 'Carrefour', category: 'groceries' },
      { type: 'income', amount: 2000, merchant: 'Salary', category: 'salary' },
    ]);
  });

  it('keeps one transaction whole: words without an amount, thousands and decimals', async () => {
    expect(await interpret('bread and milk for 50 at Carrefour')).toEqual([
      { type: 'expense', amount: 50, merchant: 'Carrefour', category: 'groceries' },
    ]);
    expect(await interpret('I spent 1,200.50 on Vodafone')).toEqual([
      { type: 'expense', amount: 1200.5, merchant: 'Vodafone', category: 'bills' },
    ]);
    expect(await interpret('nothing to add')).toEqual([]);
  });
});

describe('Review Voice Entries (06-08 → 06-09)', () => {
  beforeEach(() => {
    signIn();
    useVoiceEntryStore.getState().clearEntry();
  });

  it('record → three heard → a missing account is required → fix it → all saved at once', async () => {
    const before = transactionService.getTransactions().length;
    useVoiceEntryStore.setState({ consented: true });
    await open(ROUTES.voice.capture);
    // Recording on past 6 s hears the three-transaction sample.
    await wait(6500);
    await tap(voice.capture.review);
    await wait(INTERPRET_MS);
    await expectScreen(ROUTES.voice.reviewAll, reviewAll.chip(3));
    expect(screen.getByText('Carrefour')).toBeTruthy();
    expect(screen.getByText('Freelance work')).toBeTruthy();
    expect(screen.getByText('Talabat')).toBeTruthy();
    expect(screen.getByText(reviewAll.expenses(2))).toBeTruthy();
    expect(screen.getByText(reviewAll.income(1))).toBeTruthy();

    // Talabat has no account yet: nothing is saved.
    await tap(startsWith(reviewAll.save(3)));
    expect(await screen.findByText(reviewAll.incompleteTitle(1))).toBeTruthy();
    expect(transactionService.getTransactions()).toHaveLength(before);

    await tap('Talabat');
    await expectScreen(ROUTES.voice.review, voice.review.itemTitle(3, 3));
    await tap(voice.review.accountPlaceholder);
    await tap('Cash');
    await tap(voice.review.done);
    await expectScreen(ROUTES.voice.reviewAll, reviewAll.chip(3));
    expect(screen.queryByText(reviewAll.incompleteTitle(1))).toBeNull();

    await saveAll(3);
    await expectScreen(ROUTES.voice.saved, voice.saved.heading(3));
    expect(transactionService.getTransactions()).toHaveLength(before + 3);
    expect(transactionService.getTransactions().find(({ title }) => title === 'Freelance work')?.amount).toBe(200);
    expect(useVoiceEntryStore.getState().drafts).toEqual([]);

    await tap(voice.saved.backHome);
    await expectScreen(ROUTES.app.home, strings.dashboard.title);
  });

  it('an item can switch to income or be removed', async () => {
    useVoiceEntryStore.setState({
      transcript: 'I paid 100 and got 200',
      drafts: [
        toVoiceDraft({ type: 'expense', amount: 100, merchant: 'Kiosk', category: 'other', date: '2026-10-28', accountId: 'cash' }),
        toVoiceDraft({ type: 'expense', amount: 200, merchant: 'Ahmed', category: 'other', date: '2026-10-28', accountId: 'cash' }),
      ],
    });
    await open(ROUTES.voice.reviewAll);
    expect(await screen.findByText(reviewAll.expenses(2))).toBeTruthy();

    await tap('Ahmed');
    await tap(strings.transactions.types.income);
    // A category of the other type doesn't carry over.
    await tap(voice.review.done);
    expect(await screen.findByText(voice.review.errorTitle)).toBeTruthy();
    await tap(voice.review.categoryPlaceholder);
    await tap(strings.categories.gift);
    await tap(voice.review.verifyTitle);
    await tap(voice.review.done);
    await expectScreen(ROUTES.voice.reviewAll, reviewAll.income(1));

    await tap('Kiosk');
    await tap(voice.review.remove);
    await expectScreen(ROUTES.voice.reviewAll, reviewAll.expenses(0));
    expect(useVoiceEntryStore.getState().drafts.map(({ title, type }) => [title, type])).toEqual([['Ahmed', 'income']]);
  });

  it('a transaction already recorded is linked, not added twice', async () => {
    const before = transactionService.getTransactions().length;
    useVoiceEntryStore.setState({
      transcript: 'I spent 120 on Uber and 90 at the kiosk',
      drafts: [
        toVoiceDraft({ type: 'expense', amount: 120, merchant: 'Uber', category: 'transport', date: '2026-10-28', accountId: 'cash' }),
        toVoiceDraft({ type: 'expense', amount: 90, merchant: 'Kiosk', category: 'other', date: '2026-10-28', accountId: 'cash' }),
      ],
    });
    await open(ROUTES.voice.reviewAll);
    expect(await screen.findByText(reviewAll.recorded)).toBeTruthy();

    await saveAll(2);
    await expectScreen(ROUTES.voice.saved, voice.saved.linked);
    expect(screen.getByText(voice.saved.added)).toBeTruthy();
    expect(transactionService.getTransactions()).toHaveLength(before + 1);
  });

  it('one transaction heard keeps the single review', async () => {
    useVoiceEntryStore.setState({ consented: true });
    await open(ROUTES.voice.capture);
    await wait(2500);
    await tap(voice.capture.review);
    await wait(INTERPRET_MS);
    await expectScreen(ROUTES.voice.review, voice.review.title);
  });
});
