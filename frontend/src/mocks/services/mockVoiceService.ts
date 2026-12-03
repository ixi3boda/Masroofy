import { MOCK_SPEECH_AFTER_SECONDS, mockVoiceLevels, mockVoiceMerchants, mockVoiceSample } from '@/mocks/data/voice';
import { MOCK_TODAY } from '@/mocks/data/transactions';
import { VoiceService } from '@/services/types';
import { VoiceInterpretation } from '@/types/voice';
import { addDays } from '@/utils/dates';

/**
 * Stand-in for speech recognition: it never opens the microphone. Recording
 * "hears" the sample phrase once it has run long enough, and interpreting reads
 * the amount, a known merchant and "today"/"yesterday" from the words, in
 * English or Egyptian Arabic. Screens use `@/services/voiceService`, never this file.
 */

const INTERPRET_DELAY_MS = 1200;
const RESPONSE_DELAY_MS = 300;

/** Western or Arabic-Indic digits, with thousands separators. */
const AMOUNT = /([\d٠-٩][\d٠-٩,٬]*(?:[.٫][\d٠-٩]+)?)/;
const YESTERDAY = /yesterday|امبارح|أمس/i;
const ARABIC_ZERO = '٠'.charCodeAt(0);

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const toWesternDigits = (text: string) =>
  text
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - ARABIC_ZERO))
    .replace(/[,٬]/g, '')
    .replace('٫', '.');

const interpretWords = (transcript: string): VoiceInterpretation | null => {
  const amountText = transcript.match(AMOUNT)?.[1];
  const amount = amountText ? Number(toWesternDigits(amountText)) : 0;
  if (!(amount > 0)) return null;

  const known = mockVoiceMerchants.find(({ pattern }) => pattern.test(transcript));
  return {
    amount,
    merchant: known?.merchant ?? '',
    category: known?.category ?? 'other',
    date: YESTERDAY.test(transcript) ? addDays(MOCK_TODAY, -1) : MOCK_TODAY,
    accountId: known?.accountId,
  };
};

export const mockVoiceService: VoiceService = {
  getExample: () => mockVoiceSample,

  listen(seconds) {
    const shift = seconds % mockVoiceLevels.length;
    return {
      transcript: seconds >= MOCK_SPEECH_AFTER_SECONDS ? mockVoiceSample : '',
      levels: [...mockVoiceLevels.slice(shift), ...mockVoiceLevels.slice(0, shift)],
    };
  },

  async interpret(transcript) {
    await wait(INTERPRET_DELAY_MS);
    return interpretWords(transcript.trim());
  },

  async linkToExisting() {
    await wait(RESPONSE_DELAY_MS);
  },
};
