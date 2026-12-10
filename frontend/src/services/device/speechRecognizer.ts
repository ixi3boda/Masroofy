import type { ExpoSpeechRecognitionErrorCode, ExpoSpeechRecognitionResult } from 'expo-speech-recognition';
import { VOICE_MERCHANT_HINTS } from '@/constants/voice';
import { strings } from '@/strings';
import { VoiceHeard, VoiceLanguage } from '@/types/voice';
import { AppError } from '@/utils/errors';
import { VoiceRecording, VoiceRecordingUpdate } from '../types';
import { recognizerModule } from './recognizerModule';

/**
 * The phone's own speech recognizer (iOS Speech, Android SpeechRecognizer, or the browser's Web Speech API) through
 * `expo-speech-recognition`. Its native module exists only in a development build: in Expo Go (and Jest) it is
 * missing, `isAvailable()` is false and the words are typed instead. Only this file uses the module.
 */

/** Egyptian Arabic also writes the English words people mix in ("Uber", "Carrefour"). */
const LOCALES: Record<VoiceLanguage, string> = { ar: 'ar-EG', en: 'en-US' };
const LEVEL_INTERVAL_MS = 150;
/** The best guess and up to 4 others: the backend reads at most 5 alternatives. */
const MAX_ALTERNATIVES = 5;
/** Bars in the live waveform. */
const LEVEL_COUNT = 24;
/** The recognizer's volume runs from -2 to 10; 0 and below is silence. */
const MAX_VOLUME = 10;

/** Errors that only mean nothing clear was said: the words so far (maybe none) are the result. */
const NOTHING_HEARD: ExpoSpeechRecognitionErrorCode[] = ['no-speech', 'speech-timeout', 'aborted'];

const copy = strings.voice.recognizer;

const toError = (code: ExpoSpeechRecognitionErrorCode) => {
  switch (code) {
    case 'not-allowed':
      return new AppError(copy.notAllowed);
    case 'network':
      return new AppError(copy.network);
    case 'language-not-supported':
    case 'service-not-allowed':
      return new AppError(copy.unavailable);
    default:
      return new AppError(copy.failed);
  }
};

const join = (...parts: string[]) => parts.filter(Boolean).join(' ');

export const speechRecognizer = {
  isAvailable: () => !!recognizerModule?.isRecognitionAvailable(),

  /** Asks for the microphone and speech permissions, then listens until stopped, cancelled or silent. */
  async record(language: VoiceLanguage, onUpdate: (update: VoiceRecordingUpdate) => void): Promise<VoiceRecording> {
    const recognizer = recognizerModule;
    if (!recognizer) throw new AppError(copy.unavailable);
    const { granted } = await recognizer.requestPermissionsAsync();
    if (!granted) throw new AppError(copy.notAllowed);

    // Android's continuous mode hears in segments: a finished one is kept and the next one follows it. Only the
    // latest segment has other guesses, so each alternative is the earlier words plus one guess for it.
    let done = '';
    let segment: ExpoSpeechRecognitionResult[] = [];
    let segmentFinal = false;
    let levels: number[] = Array(LEVEL_COUNT).fill(0);
    let failure: AppError | null = null;
    const guesses = () => segment.map(({ transcript }) => join(done, transcript.trim()));
    const update = () => onUpdate({ transcript: guesses()[0] ?? done, levels });

    const finished = new Promise<VoiceHeard>((resolve, reject) => {
      const subscriptions = [
        recognizer.addListener('result', ({ isFinal, results }) => {
          if (segmentFinal) done = guesses()[0] ?? done;
          segment = results;
          segmentFinal = isFinal;
          update();
        }),
        recognizer.addListener('volumechange', ({ value }) => {
          levels = [...levels.slice(1), Math.min(Math.max(value, 0), MAX_VOLUME) / MAX_VOLUME];
          update();
        }),
        recognizer.addListener('error', ({ error }) => {
          if (!NOTHING_HEARD.includes(error)) failure = toError(error);
        }),
        // Always the last event, after an error too.
        recognizer.addListener('end', () => {
          subscriptions.forEach((subscription) => subscription.remove());
          if (failure) return reject(failure);
          const [transcript = done, ...alternatives] = guesses();
          // iOS gives 0 on partial results and Android 0 or -1 when it has none: only a real figure is kept.
          const confidence = segment[0]?.confidence;
          resolve({ transcript, alternatives, ...(segmentFinal && confidence > 0 ? { confidence } : {}) });
        }),
      ];
    });

    recognizer.start({
      lang: LOCALES[language],
      interimResults: true,
      continuous: true,
      addsPunctuation: true,
      maxAlternatives: MAX_ALTERNATIVES,
      contextualStrings: language === 'ar' ? [...VOICE_MERCHANT_HINTS.ar, ...VOICE_MERCHANT_HINTS.en] : VOICE_MERCHANT_HINTS.en,
      volumeChangeEventOptions: { enabled: true, intervalMillis: LEVEL_INTERVAL_MS },
    });

    return {
      finished,
      stop: () => recognizer.stop(),
      cancel: () => recognizer.abort(),
    };
  },
};
