import { fireEvent, screen } from 'expo-router/testing-library';
import { getAccounts } from '@/api/endpoints/accounts';
import { getTransaction, listTransactions } from '@/api/endpoints/transactions';
import { confirmVoiceTransaction, parseVoice } from '@/api/endpoints/voice';
import { CreateTransactionRequest, TransactionResponse, VoiceParseItem, VoiceParseResponse } from '@/api/types';
import { ROUTES } from '@/navigation/routes';
import { transactionService } from '@/services/transactionService';
import { useSessionStore } from '@/store/sessionStore';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { ApiError } from '@/utils/errors';
import { expectScreen, open, press, signIn, startsWith, tap, wait } from './support/router';

/**
 * Voice entry on the backend's voice model (06-01 → 06-04/06-08 → saved), with only the HTTP endpoints mocked:
 * the user types or dictates the words, the model's draft is reviewed, and what is saved goes to the voice confirm.
 */

jest.mock('@/config/env', () => {
  const actual = jest.requireActual('@/config/env');
  const onApi = ['voice', 'transactions'];
  return {
    ...actual,
    getDataSource: (service: string) => (onApi.includes(service) ? 'api' : actual.getDataSource(service)),
    isMockSource: (service: string) => !onApi.includes(service) && actual.isMockSource(service),
  };
});
jest.mock('@/api/endpoints/voice');
jest.mock('@/api/endpoints/transactions');
jest.mock('@/api/endpoints/accounts');
jest.mock('expo-crypto', () => {
  let mockCount = 0;
  return { randomUUID: () => `request-${(mockCount += 1)}` };
});

const parse = jest.mocked(parseVoice);
const confirm = jest.mocked(confirmVoiceTransaction);
const list = jest.mocked(listTransactions);
const byId = jest.mocked(getTransaction);
jest.mocked(getAccounts).mockResolvedValue([
  { id: 'acc-1', name: 'CIB Account', type: 'card', currency: 'EGP', cardLast4: '4821' },
  { id: 'acc-2', name: 'Cash', type: 'cash', currency: 'EGP' },
]);

const voice = strings.voice;
const entry = voice.entry;
const today = transactionService.getToday();

const item = (changes: Partial<VoiceParseItem> = {}): VoiceParseItem => ({
  type: 'EXPENSE',
  amount: '120.00',
  currency: 'EGP',
  merchant: 'Uber',
  categoryKey: 'transport',
  date: today,
  needsReview: [],
  confidence: 0.95,
  ...changes,
});

const answer = (changes: Partial<VoiceParseResponse> = {}): VoiceParseResponse => ({ ...item(), expenseCount: 1, ...changes });

/** What the backend saves: the confirmed body, recorded as a voice entry. */
const savedFrom = (id: string, body: CreateTransactionRequest): TransactionResponse => ({
  id,
  type: body.type,
  title: body.title,
  category: { id: `c-${body.categoryKey}`, key: body.categoryKey, name: body.categoryKey },
  account: { id: body.accountId, name: body.accountId === 'acc-2' ? 'Cash' : 'CIB Account' },
  amount: body.amount,
  signedAmount: body.type === 'EXPENSE' ? `-${body.amount}` : body.amount,
  currency: 'EGP',
  amountInBase: body.amount,
  date: body.date,
  time: '10:00',
  source: 'voice',
});

const wordsField = () => screen.getByPlaceholderText(entry.example(entry.typedExample));
/** Every Voice Entry in the stack, those under the current screen included: going back must not add another. */
const wordsScreens = () => screen.queryAllByPlaceholderText(entry.example(entry.typedExample), { includeHiddenElements: true });

/** Types (or dictates) the words on Voice Entry and reads them. */
const say = async (words: string) => {
  await open(ROUTES.voice.entry);
  await expectScreen(ROUTES.voice.entry, entry.typedHeading);
  fireEvent.changeText(wordsField(), words);
  await tap(entry.read);
};

const chooseAccount = async (label: string) => {
  await tap(voice.review.accountPlaceholder);
  await tap(label);
};

beforeEach(() => {
  jest.clearAllMocks();
  list.mockResolvedValue({ items: [] });
  let saved = 0;
  confirm.mockImplementation(async (body) => savedFrom(`tx-voice-${(saved += 1)}`, body));
  signIn();
  useVoiceEntryStore.getState().clearEntry();
});

afterEach(() => useSessionStore.getState().signOut());

describe('Voice entry on the backend', () => {
  it('asks for the words, not a recording', async () => {
    await open(ROUTES.voice.entry);

    expect(await screen.findByText(entry.typedHeading)).toBeTruthy();
    expect(screen.getByText(entry.typedLabel)).toBeTruthy();
    expect(screen.queryByText(entry.start)).toBeNull();
    expect(screen.queryByText(entry.consentTitle)).toBeNull();
    expect(screen.queryByText(entry.previewNote)).toBeNull();

    // Nothing typed: nothing is sent.
    await tap(entry.read);
    expect(await screen.findByText(entry.typedRequired)).toBeTruthy();
    expect(parse).not.toHaveBeenCalled();
    expect(screen).toHavePathname('/voice/entry');
  });

  it('typed words → review filled in → account → saved as a voice entry', async () => {
    parse.mockResolvedValueOnce(answer());
    byId.mockImplementation(async (id) => savedFrom(id, confirm.mock.calls[0][0]));

    await say('  I spent 120 pounds on Uber today ');

    expect(parse).toHaveBeenCalledWith({ text: 'I spent 120 pounds on Uber today', source: 'typed' });
    // The user's transactions are loaded so the review can tell one already recorded.
    expect(list).toHaveBeenCalled();
    await expectScreen(ROUTES.voice.review, voice.review.title);
    expect(screen.getByDisplayValue('120')).toBeTruthy();
    expect(screen.getByDisplayValue('Uber')).toBeTruthy();
    expect(screen.getByText(strings.categories.transport)).toBeTruthy();
    expect(screen.getByText(voice.review.date(true))).toBeTruthy();

    await chooseAccount('Cash');
    await tap(voice.review.save);

    expect(confirm).toHaveBeenCalledTimes(1);
    expect(confirm).toHaveBeenCalledWith({
      clientRequestId: expect.stringMatching(/^request-/),
      type: 'EXPENSE',
      amount: '120.00',
      title: 'Uber',
      categoryKey: 'transport',
      date: today,
      accountId: 'acc-2',
    });
    await expectScreen(ROUTES.transactions.saved, strings.transactions.saved.expense.heading);
    expect(useVoiceEntryStore.getState().drafts).toEqual([]);
    expect(transactionService.getTransaction('tx-voice-1')).toMatchObject({ amount: -120, recordedVia: 'voice' });

    await open(ROUTES.transactions.details, '?id=tx-voice-1');
    expect(await screen.findByText(strings.transactions.details.sources.voice)).toBeTruthy();
  });

  it('several in one sentence → each completed → all saved through the voice confirm', async () => {
    parse.mockResolvedValueOnce(
      answer({
        merchant: 'Carrefour',
        expenseCount: 2,
        items: [
          item({ merchant: 'Carrefour', amount: '100.00', categoryKey: 'groceries' }),
          item({ type: 'INCOME', merchant: undefined, note: 'freelance work', amount: '200.00', categoryKey: 'otherIncome' }),
        ],
      }),
    );

    await say('صرفت 100 في كارفور وقبضت 200 من شغل فريلانس');

    await expectScreen(ROUTES.voice.reviewAll, voice.reviewAll.chip(2));
    expect(screen.getByText('Carrefour')).toBeTruthy();
    expect(screen.getByText('freelance work')).toBeTruthy();
    expect(screen.getByText(voice.reviewAll.expenses(1))).toBeTruthy();
    expect(screen.getByText(voice.reviewAll.income(1))).toBeTruthy();

    // No account was heard: nothing is saved until each has one.
    await tap(startsWith(voice.reviewAll.save(2)));
    expect(await screen.findByText(voice.reviewAll.incompleteTitle(2))).toBeTruthy();
    expect(confirm).not.toHaveBeenCalled();

    for (const [title, account] of [['Carrefour', 'CIB Account •4821'], ['freelance work', 'Cash']]) {
      await tap(title);
      await chooseAccount(account);
      await tap(voice.review.done);
      await expectScreen(ROUTES.voice.reviewAll, voice.reviewAll.chip(2));
    }

    await press((await screen.findAllByText(startsWith(voice.reviewAll.save(2))))[0]);

    expect(confirm.mock.calls.map(([body]) => [body.type, body.amount, body.title, body.categoryKey, body.accountId])).toEqual([
      ['EXPENSE', '100.00', 'Carrefour', 'groceries', 'acc-1'],
      ['INCOME', '200.00', 'freelance work', 'otherIncome', 'acc-2'],
    ]);
    await expectScreen(ROUTES.voice.saved, voice.saved.heading(2));
  });

  it('one already recorded is linked, not saved again', async () => {
    list.mockResolvedValue({ items: [savedFrom('tx-old', { clientRequestId: 'x', type: 'EXPENSE', amount: '120.00', title: 'UBER', categoryKey: 'transport', date: today, accountId: 'acc-2' })] });
    parse.mockResolvedValueOnce(answer());

    await say('I spent 120 on uber');
    await expectScreen(ROUTES.voice.review, voice.review.title);
    await chooseAccount('Cash');
    await tap(voice.review.save);

    await expectScreen(ROUTES.voice.match, voice.match.heading('UBER'));
    await tap(voice.match.link);
    await expectScreen(ROUTES.app.home, strings.dashboard.title);
    expect(confirm).not.toHaveBeenCalled();
  });

  it('an amount in another currency is left for the user to enter in pounds', async () => {
    parse.mockResolvedValueOnce(answer({ amount: '20.00', currency: 'USD', merchant: 'Netflix', categoryKey: 'bills' }));

    await say('spent 20 dollars on netflix');
    await expectScreen(ROUTES.voice.review, voice.review.title);
    expect(screen.getByDisplayValue('Netflix')).toBeTruthy();
    expect(screen.queryByDisplayValue('20')).toBeNull();

    await chooseAccount('CIB Account •4821');
    await tap(voice.review.save);
    expect(await screen.findByText(voice.review.errorTitle)).toBeTruthy();
    expect(confirm).not.toHaveBeenCalled();
  });

  it('words with no amount → nothing to review → edit the same words', async () => {
    parse.mockResolvedValueOnce(answer({ amount: undefined, merchant: undefined, categoryKey: 'other', needsReview: ['amount'] }));

    await say('hello how are you');

    await expectScreen(ROUTES.voice.error, voice.error.typedHeading);
    expect(screen.getByText(voice.error.typedChip)).toBeTruthy();
    await tap(voice.error.editWords);
    await expectScreen(ROUTES.voice.entry, entry.typedHeading);
    expect(wordsField().props.value).toBe('hello how are you');
    expect(wordsScreens()).toHaveLength(1);
  });

  it('the voice model being down is explained, and nothing is saved', async () => {
    parse.mockRejectedValueOnce(new ApiError('VOICE_MODEL_UNAVAILABLE', 503));

    await say('I spent 120 on Uber');

    await expectScreen(ROUTES.voice.error, voice.error.failedHeading);
    expect(screen.getByText(strings.errors.codes.VOICE_MODEL_UNAVAILABLE)).toBeTruthy();
    expect(confirm).not.toHaveBeenCalled();
  });

  it('a failed save keeps the review, and Save again sends the same request id', async () => {
    parse.mockResolvedValueOnce(answer());
    confirm.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0));

    await say('I spent 120 on Uber');
    await expectScreen(ROUTES.voice.review, voice.review.title);
    await chooseAccount('Cash');
    await tap(voice.review.save);
    expect(await screen.findByText(strings.errors.codes.NETWORK_ERROR)).toBeTruthy();
    expect(screen).toHavePathname('/voice/review');

    await tap(voice.review.save);
    await expectScreen(ROUTES.transactions.saved, strings.transactions.saved.expense.heading);
    const [first, second] = confirm.mock.calls.map(([body]) => body.clientRequestId);
    expect(second).toBe(first);
  });

  it('there is no recording screen: it opens the words instead', async () => {
    await open(ROUTES.voice.capture);
    await expectScreen(ROUTES.voice.entry, entry.typedHeading);
  });

  it('Try again on the review goes back to the words', async () => {
    parse.mockResolvedValueOnce(answer({ amount: undefined, items: [item(), item({ merchant: 'Talabat' })] }));

    await say('I spent 120 on Uber and 120 on Talabat');
    await expectScreen(ROUTES.voice.reviewAll, voice.reviewAll.chip(2));
    await tap(voice.reviewAll.tryAgain);
    await wait(0);
    await expectScreen(ROUTES.voice.entry, entry.typedHeading);
    expect(wordsField().props.value).toBe('I spent 120 on Uber and 120 on Talabat');
    expect(wordsScreens()).toHaveLength(1);
  });
});
