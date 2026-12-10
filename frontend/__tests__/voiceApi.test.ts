import { confirmVoiceTransaction, parseVoice } from '@/api/endpoints/voice';
import { authorizedRequest } from '@/api/session';
import { TransactionResponse, VoiceParseItem, VoiceParseResponse } from '@/api/types';
import { mockTransactionService } from '@/mocks/services/mockTransactionService';
import { apiTransactionService } from '@/services/api/apiTransactionService';
import { apiVoiceService } from '@/services/api/apiVoiceService';
import { transactionService } from '@/services/transactionService';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';
import { TransactionInput } from '@/types/transaction';
import { ApiError, getErrorMessage } from '@/utils/errors';
import { toVoiceDraft } from '@/utils/voice';

jest.mock('@/api/session');
// expo-crypto has no native module under Jest: number the request ids instead.
let mockRequestCount = 0;
jest.mock('expo-crypto', () => ({ randomUUID: () => `request-${(mockRequestCount += 1)}` }));

const request = jest.mocked(authorizedRequest);

const item = (changes: Partial<VoiceParseItem> = {}): VoiceParseItem => ({
  type: 'EXPENSE',
  amount: '120.00',
  currency: 'EGP',
  merchant: 'Uber',
  categoryKey: 'transport',
  date: '2026-12-09',
  needsReview: [],
  confidence: 0.95,
  ...changes,
});

const answer = (changes: Partial<VoiceParseResponse> = {}): VoiceParseResponse => ({
  ...item(),
  transcript: 'I spent 120 pounds on Uber yesterday',
  expenseCount: 1,
  ...changes,
});

const saved = (changes: Partial<TransactionResponse> = {}): TransactionResponse => ({
  id: 'tx-9',
  type: 'EXPENSE',
  title: 'Uber',
  category: { id: 'c-3', key: 'transport', name: 'Transport' },
  account: { id: 'acc-2', name: 'Cash' },
  amount: '120.00',
  signedAmount: '-120.00',
  currency: 'EGP',
  amountInBase: '120.00',
  date: '2026-12-09',
  time: '10:00',
  source: 'voice',
  ...changes,
});

const uber: TransactionInput = {
  title: 'Uber',
  category: 'transport',
  date: '2026-12-09',
  amount: -120,
  accountId: 'acc-2',
  note: '',
};

beforeEach(() => {
  jest.clearAllMocks();
  useSessionStore.setState({ user: { fullName: 'User One', email: 'one@masroofy.app' } });
});

afterEach(() => useSessionStore.getState().signOut());

describe('voice endpoints', () => {
  it('parses the words with POST /voice/parse', async () => {
    request.mockResolvedValueOnce(answer());

    await parseVoice({ text: 'I spent 120 pounds on Uber yesterday', source: 'typed' });

    expect(request).toHaveBeenCalledWith('/voice/parse', {
      method: 'POST',
      body: { text: 'I spent 120 pounds on Uber yesterday', source: 'typed' },
    });
  });

  it('confirms the reviewed entry with POST /voice/confirm', async () => {
    request.mockResolvedValueOnce(saved());
    const body = {
      clientRequestId: 'id-1',
      type: 'EXPENSE' as const,
      amount: '120.00',
      title: 'Uber',
      categoryKey: 'transport',
      date: '2026-12-09',
      accountId: 'acc-2',
    };

    await confirmVoiceTransaction(body);

    expect(request).toHaveBeenCalledWith('/voice/confirm', { method: 'POST', body });
  });
});

describe('apiVoiceService.interpret', () => {
  const today = transactionService.getToday();

  it('sends the trimmed words as typed and maps the one transaction heard', async () => {
    request.mockResolvedValueOnce(answer());

    const heard = await apiVoiceService.interpret('  I spent 120 pounds on Uber yesterday \n');

    expect(request).toHaveBeenCalledWith('/voice/parse', {
      method: 'POST',
      body: { text: 'I spent 120 pounds on Uber yesterday', source: 'typed' },
    });
    expect(heard).toEqual([{ type: 'expense', amount: 120, merchant: 'Uber', category: 'transport', date: '2026-12-09' }]);
  });

  it('returns every item of a sentence with several, in order, incomes included', async () => {
    request.mockResolvedValueOnce(
      answer({
        expenseCount: 3,
        items: [
          item({ merchant: 'Carrefour', amount: '100.00', categoryKey: 'groceries' }),
          item({ type: 'INCOME', merchant: undefined, note: 'freelance work', amount: '200.00', categoryKey: 'otherIncome' }),
          item({ merchant: 'Talabat', amount: '500.50', categoryKey: 'dining', note: 'another' }),
        ],
      }),
    );

    const heard = await apiVoiceService.interpret('I paid 100 at Carrefour, got 200 from freelance work and 500.50 on Talabat');

    expect(heard).toEqual([
      { type: 'expense', amount: 100, merchant: 'Carrefour', category: 'groceries', date: '2026-12-09' },
      // No merchant: the words the model kept are the title.
      { type: 'income', amount: 200, merchant: 'freelance work', category: 'otherIncome', date: '2026-12-09' },
      { type: 'expense', amount: 500.5, merchant: 'Talabat', category: 'dining', date: '2026-12-09' },
    ]);
  });

  it('offers nothing for words with no amount', async () => {
    request.mockResolvedValueOnce(
      answer({ amount: undefined, merchant: undefined, categoryKey: 'other', note: 'hello how', needsReview: ['amount', 'categoryKey'] }),
    );

    await expect(apiVoiceService.interpret('hello how are you')).resolves.toEqual([]);
  });

  it('leaves out only the items without an amount', async () => {
    request.mockResolvedValueOnce(answer({ items: [item({ amount: undefined }), item({ amount: '0.00' }), item({ merchant: 'Vodafone' })] }));

    const heard = await apiVoiceService.interpret('words');

    expect(heard.map(({ merchant }) => merchant)).toEqual(['Vodafone']);
  });

  it('leaves the amount for the user when it was said in another currency', async () => {
    request.mockResolvedValueOnce(answer({ amount: '20.00', currency: 'USD', merchant: 'Netflix', categoryKey: 'bills' }));

    const [heard] = await apiVoiceService.interpret('spent 20 dollars on netflix');

    expect(heard).toEqual({ type: 'expense', merchant: 'Netflix', category: 'bills', date: '2026-12-09' });
    expect(heard).not.toHaveProperty('amount');
    expect(toVoiceDraft(heard).amount).toBe('');
  });

  it('starts on today when no date (or a future one) was said', async () => {
    request.mockResolvedValueOnce(answer({ date: undefined, needsReview: ['date'] }));

    const [heard] = await apiVoiceService.interpret('paid 120 for uber tomorrow');

    expect(heard.date).toBe(today);
  });

  it('keeps only a category of the transaction’s own type', async () => {
    request.mockResolvedValueOnce(
      answer({
        items: [
          item({ type: 'INCOME', categoryKey: 'groceries' }),
          item({ categoryKey: 'salary' }),
          item({ categoryKey: 'somethingNew' }),
          item({ categoryKey: undefined }),
          item({ type: 'INCOME', categoryKey: 'salary' }),
        ],
      }),
    );

    const heard = await apiVoiceService.interpret('words');

    expect(heard.map(({ category }) => category)).toEqual(['otherIncome', 'other', 'other', 'other', 'salary']);
  });

  it('uses an empty title when neither a merchant nor other words were kept', async () => {
    request.mockResolvedValueOnce(answer({ merchant: undefined, note: undefined }));

    const [heard] = await apiVoiceService.interpret('صرفت 120');

    expect(heard.merchant).toBe('');
  });

  it('throws the backend’s error when the voice model is down', async () => {
    request.mockRejectedValueOnce(new ApiError('VOICE_MODEL_UNAVAILABLE', 503));

    const failure = apiVoiceService.interpret('I spent 120 on Uber').catch((error: unknown) => error);

    expect(getErrorMessage(await failure)).toBe(strings.errors.codes.VOICE_MODEL_UNAVAILABLE);
  });

  it('cannot record: the words are typed or dictated', () => {
    expect(apiVoiceService.canRecord()).toBe(false);
    expect(apiVoiceService.getExample()).toBe(strings.voice.entry.typedExample);
  });

  it('links to an existing record without calling the backend', async () => {
    await apiVoiceService.linkToExisting('tx-1');

    expect(request).not.toHaveBeenCalled();
  });
});

describe('apiTransactionService.createTransaction for a voice entry', () => {
  it('saves through the voice confirm, and the record is marked as a voice entry', async () => {
    request.mockResolvedValueOnce(saved());

    const transaction = await apiTransactionService.createTransaction(uber, 'voice');

    expect(request).toHaveBeenCalledWith('/voice/confirm', {
      method: 'POST',
      body: {
        clientRequestId: expect.any(String),
        type: 'EXPENSE',
        amount: '120.00',
        title: 'Uber',
        categoryKey: 'transport',
        date: '2026-12-09',
        accountId: 'acc-2',
      },
    });
    expect(transaction).toMatchObject({ id: 'tx-9', amount: -120, recordedVia: 'voice' });
    expect(apiTransactionService.getTransaction('tx-9')).toBe(transaction);
  });

  it('keeps the request id on a retry, so a retry never saves twice', async () => {
    request.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0)).mockResolvedValueOnce(saved());

    await expect(apiTransactionService.createTransaction(uber, 'voice')).rejects.toBeInstanceOf(ApiError);
    await apiTransactionService.createTransaction(uber, 'voice');

    const [first, second] = request.mock.calls.map(([, init]) => (init?.body as { clientRequestId: string }).clientRequestId);
    expect(second).toBe(first);
  });

  it('never reuses a voice entry’s request id for the same form saved manually', async () => {
    request.mockRejectedValueOnce(new ApiError('NETWORK_ERROR', 0)).mockResolvedValueOnce(saved({ source: 'manual' }));

    await expect(apiTransactionService.createTransaction(uber, 'voice')).rejects.toBeInstanceOf(ApiError);
    const transaction = await apiTransactionService.createTransaction(uber);

    expect(request.mock.calls.map(([path]) => path)).toEqual(['/voice/confirm', '/transactions']);
    const [first, second] = request.mock.calls.map(([, init]) => (init?.body as { clientRequestId: string }).clientRequestId);
    expect(second).not.toBe(first);
    expect(transaction).not.toHaveProperty('recordedVia');
  });

  it('a manual save still goes to Add Transaction', async () => {
    request.mockResolvedValueOnce(saved({ source: 'manual' }));

    await apiTransactionService.createTransaction(uber);

    expect(request).toHaveBeenCalledWith('/transactions', expect.objectContaining({ method: 'POST' }));
    expect(request).toHaveBeenCalledTimes(1);
  });
});

describe('mockTransactionService', () => {
  it('marks a reviewed voice entry as one', async () => {
    jest.useFakeTimers();
    const saving = mockTransactionService.createTransaction({ ...uber, accountId: 'cash' }, 'voice');
    await jest.runAllTimersAsync();
    const transaction = await saving;
    jest.useRealTimers();

    expect(transaction.recordedVia).toBe('voice');
    expect(mockTransactionService.getTransaction(transaction.id)?.recordedVia).toBe('voice');
  });
});
