import { act, screen } from 'expo-router/testing-library';
import { getAccounts } from '@/api/endpoints/accounts';
import { listTransactions } from '@/api/endpoints/transactions';
import { parseVoice } from '@/api/endpoints/voice';
import { ROUTES } from '@/navigation/routes';
import { transactionService } from '@/services/transactionService';
import { useSessionStore } from '@/store/sessionStore';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { expectScreen, open, signIn, tap, wait } from './support/router';

/**
 * Voice entry on the backend with the phone's speech recognizer (a development build): the user speaks instead
 * of typing. The native module is faked; what it hears goes to the backend's voice model like typed words do.
 */

type Listener = (event: unknown) => void;

const mockRecognizer = {
  available: true,
  granted: true,
  listeners: new Map<string, Set<Listener>>(),
  addListener(name: string, listener: Listener) {
    const set = this.listeners.get(name) ?? new Set<Listener>();
    set.add(listener);
    this.listeners.set(name, set);
    return { remove: () => set.delete(listener) };
  },
  emit(name: string, event: unknown = null) {
    this.listeners.get(name)?.forEach((listener) => listener(event));
  },
  isRecognitionAvailable() {
    return this.available;
  },
  requestPermissionsAsync() {
    return Promise.resolve({ granted: this.granted });
  },
  start: jest.fn(),
  stop: jest.fn(),
  abort: jest.fn(),
};
// Like the phone: stopping (or aborting) ends the session.
mockRecognizer.stop.mockImplementation(() => mockRecognizer.emit('end'));
mockRecognizer.abort.mockImplementation(() => {
  mockRecognizer.emit('error', { error: 'aborted', message: '' });
  mockRecognizer.emit('end');
});

jest.mock('expo', () => {
  const actual = jest.requireActual('expo');
  return {
    ...actual,
    requireOptionalNativeModule: (name: string) =>
      name === 'ExpoSpeechRecognition' ? mockRecognizer : actual.requireOptionalNativeModule(name),
  };
});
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

const parse = jest.mocked(parseVoice);
jest.mocked(listTransactions).mockResolvedValue({ items: [] });
jest.mocked(getAccounts).mockResolvedValue([{ id: 'acc-2', name: 'Cash', type: 'cash', currency: 'EGP' }]);

const voice = strings.voice;
const entry = voice.entry;

/** One recognizer result: its best guess first, then its other guesses. */
const result = (isFinal: boolean, ...guesses: string[]) =>
  act(async () =>
    mockRecognizer.emit('result', {
      isFinal,
      results: guesses.map((transcript, index) => ({ transcript, confidence: index ? 0 : 0.62, segments: [] })),
    }),
  );

/** Ticks consent and taps Start recording, as the user would. */
const tapStart = async () => {
  await open(ROUTES.voice.entry);
  await expectScreen(ROUTES.voice.entry, entry.heading);
  await tap(entry.consentTitle);
  await tap(entry.start);
};

const startRecording = async () => {
  await tapStart();
  await expectScreen(ROUTES.voice.capture, voice.capture.heading);
};

beforeEach(() => {
  jest.clearAllMocks();
  mockRecognizer.available = true;
  mockRecognizer.granted = true;
  mockRecognizer.listeners.clear();
  signIn();
  useVoiceEntryStore.setState({ consented: false, language: 'ar', transcript: '', drafts: [] });
});

afterEach(() => useSessionStore.getState().signOut());

describe('recording with the phone’s speech recognizer', () => {
  it('Voice Entry offers the microphone, not a text box', async () => {
    await open(ROUTES.voice.entry);

    await expectScreen(ROUTES.voice.entry, entry.heading);
    expect(screen.getByText(entry.start)).toBeTruthy();
    expect(screen.queryByText(entry.typedLabel)).toBeNull();
    expect(screen.queryByText(entry.read)).toBeNull();
  });

  it('shows the words as they are heard and reads them when stopped', async () => {
    parse.mockResolvedValue({
      type: 'EXPENSE',
      amount: '120.00',
      currency: 'EGP',
      merchant: 'Uber',
      categoryKey: 'transport',
      date: transactionService.getToday(),
      needsReview: [],
      confidence: 0.95,
      expenseCount: 1,
    });
    await startRecording();
    expect(mockRecognizer.start).toHaveBeenCalledWith(expect.objectContaining({ lang: 'ar-EG', continuous: true }));
    // Shop names are hinted in both scripts, since Arabic speakers mix in English names.
    const { contextualStrings } = mockRecognizer.start.mock.calls[0][0];
    expect(contextualStrings).toEqual(expect.arrayContaining(['كارفور', 'Carrefour']));

    // Android hears in segments: a finished one is kept and the next follows it.
    await result(true, 'صرفت 120');
    await result(false, 'على اوبر', 'على اوبير');
    expect(await screen.findByText('“صرفت 120 على اوبر”')).toBeTruthy();

    await tap(voice.capture.review);
    expect(mockRecognizer.stop).toHaveBeenCalled();
    await wait(500);

    // The last words were still partial: no confidence; the other guess follows the earlier, finished words.
    expect(parse).toHaveBeenCalledWith({ text: 'صرفت 120 على اوبر', source: 'speech', alternatives: ['صرفت 120 على اوبير'] });
    await expectScreen(ROUTES.voice.review, voice.review.title);
  });

  it('English speakers switch the recognizer to English, and it stays chosen', async () => {
    await open(ROUTES.voice.entry);
    await tap(entry.languages.en);
    await tap(entry.consentTitle);
    await tap(entry.start);
    await expectScreen(ROUTES.voice.capture, voice.capture.heading);

    expect(mockRecognizer.start).toHaveBeenCalledWith(expect.objectContaining({ lang: 'en-US' }));
    expect(mockRecognizer.start.mock.calls[0][0].contextualStrings).not.toContain('كارفور');
    expect(useVoiceEntryStore.getState().language).toBe('en');
    await tap(voice.capture.cancel);
    expect(useVoiceEntryStore.getState().language).toBe('en');
  });

  it('a shop name misheard: the other guesses and the confidence go to the voice model, which picks the best', async () => {
    parse.mockResolvedValue({ type: 'EXPENSE', amount: '450.00', currency: 'EGP', merchant: 'Carrefour', categoryKey: 'groceries', date: transactionService.getToday(), needsReview: [], confidence: 0.75, expenseCount: 1 });
    await open(ROUTES.voice.entry);
    await tap(entry.languages.en);
    await tap(entry.consentTitle);
    await tap(entry.start);

    await result(true, 'I paid 450 at care four', 'I paid 450 at Carrefour', 'I paid 450 at care four');
    await tap(voice.capture.review);
    await wait(500);

    expect(parse).toHaveBeenCalledWith({
      text: 'I paid 450 at care four',
      source: 'speech',
      alternatives: ['I paid 450 at Carrefour'],
      speechConfidence: 0.62,
    });
    await expectScreen(ROUTES.voice.review, voice.review.title);
    expect(screen.getByDisplayValue('Carrefour')).toBeTruthy();
  });

  it('words corrected on the review are sent as typed', async () => {
    useVoiceEntryStore.getState().setHeard({ transcript: 'I paid 450 at care four', alternatives: ['x'], confidence: 0.4 });
    useVoiceEntryStore.getState().setTranscript('I paid 450 at Carrefour');

    expect(useVoiceEntryStore.getState().speech).toBeNull();
  });

  it('nothing said: the no-speech screen, with Record again', async () => {
    await startRecording();

    await act(async () => {
      mockRecognizer.emit('error', { error: 'no-speech', message: '' });
      mockRecognizer.emit('end');
    });

    await expectScreen(ROUTES.voice.error, voice.error.heading);
    expect(screen.getByText(voice.error.description)).toBeTruthy();
    expect(parse).not.toHaveBeenCalled();
    await tap(voice.error.retry);
    await expectScreen(ROUTES.voice.capture, voice.capture.heading);
  });

  it('permission refused: says how to allow it, and nothing is recorded', async () => {
    mockRecognizer.granted = false;

    await tapStart();

    await expectScreen(ROUTES.voice.error, voice.recognizer.notAllowed);
    expect(mockRecognizer.start).not.toHaveBeenCalled();
  });

  it('a recognizer failure is explained', async () => {
    await startRecording();

    await act(async () => {
      mockRecognizer.emit('error', { error: 'network', message: 'offline' });
      mockRecognizer.emit('end');
    });

    await expectScreen(ROUTES.voice.error, voice.recognizer.network);
  });

  it('Cancel stops listening and drops the words', async () => {
    await startRecording();
    await result(false, 'صرفت 120');

    await tap(voice.capture.cancel);

    expect(mockRecognizer.abort).toHaveBeenCalled();
    await expectScreen(ROUTES.voice.entry, entry.heading);
    expect(useVoiceEntryStore.getState().transcript).toBe('');
    expect(parse).not.toHaveBeenCalled();
  });

  it('without a speech recognizer (e.g. Expo Go) the words are typed instead', async () => {
    mockRecognizer.available = false;

    await open(ROUTES.voice.entry);

    await expectScreen(ROUTES.voice.entry, entry.typedHeading);
    expect(screen.getByText(entry.typedLabel)).toBeTruthy();
  });
});
