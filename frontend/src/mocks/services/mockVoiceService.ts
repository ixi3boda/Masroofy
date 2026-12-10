import {
  MOCK_SEVERAL_AFTER_SECONDS,
  MOCK_SPEECH_AFTER_SECONDS,
  mockVoiceLevels,
  mockVoiceMerchants,
  mockVoiceSample,
  mockVoiceSeveralSample,
} from '@/mocks/data/voice';
import { MOCK_TODAY } from '@/mocks/data/transactions';
import { CATEGORIES } from '@/constants/categories';
import { VoiceService } from '@/services/types';
import { TransactionType } from '@/types/transaction';
import { VoiceHeard, VoiceInterpretation } from '@/types/voice';
import { addDays } from '@/utils/dates';

/**
 * Stand-in for speech recognition: it never opens the microphone. Recording "hears" a sample phrase
 * once it has run long enough. Interpreting splits the words into one transaction per amount said
 * ("…paid 100, got 200 and spent another 500" → three), and reads each one's type, a known merchant
 * and "today"/"yesterday", in English or Egyptian Arabic. Screens use `@/services/voiceService`.
 */

const INTERPRET_DELAY_MS = 1200;
const RESPONSE_DELAY_MS = 300;

/** Western or Arabic-Indic digits, with thousands separators. */
const AMOUNT = /([\d٠-٩][\d٠-٩,٬]*(?:[.٫][\d٠-٩]+)?)/;
const YESTERDAY = /yesterday|امبارح|أمس/i;
const TODAY = /today|النهارده|النهاردة|اليوم/i;
/** Money coming in; anything else said with an amount is an expense. */
const INCOME = /\b(?:got|get|gets|received?|earned?|salary|income|refunded|paid me|sent me)\b|استلمت|قبضت|جالي|جاتلي|اخدت|كسبت|مرتب|راتب/i;
/**
 * Where one transaction ends and the next begins: a comma, semicolon or full stop followed by a space
 * (not a thousands separator or a decimal point), "and", "then", "also", or the Arabic "و" / "ثم" / "بعدين".
 */
const SEPARATOR = /[,،;]\s+|\.\s+|\s+(?:and then|and|then|also|plus)\s+|\s+(?:و|ثم|بعدين)\s*(?=\S)/i;
const ARABIC_ZERO = '٠'.charCodeAt(0);

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const toWesternDigits = (text: string) =>
  text
    .replace(/[٠-٩]/g, (digit) => String(digit.charCodeAt(0) - ARABIC_ZERO))
    .replace(/[,٬]/g, '')
    .replace('٫', '.');

const amountOf = (words: string) => {
  const amountText = words.match(AMOUNT)?.[1];
  return amountText ? Number(toWesternDigits(amountText)) : 0;
};

/** One phrase per amount: words without one ("bread and milk for 50") join the phrase that has it. */
const splitPhrases = (transcript: string): string[] => {
  const phrases: string[] = [];
  let carried = '';
  for (const part of transcript.split(SEPARATOR)) {
    const words = carried ? `${carried} ${part}` : part;
    if (amountOf(part) > 0) {
      phrases.push(words);
      carried = '';
    } else {
      carried = words;
    }
  }
  if (carried && phrases.length) phrases[phrases.length - 1] += ` ${carried}`;
  return phrases;
};

const interpretPhrase = (phrase: string, transcript: string): VoiceInterpretation => {
  const type: TransactionType = INCOME.test(phrase) ? 'income' : 'expense';
  const known = mockVoiceMerchants.find(({ pattern }) => pattern.test(phrase));
  // A merchant's usual category only applies when it fits what was said ("got a refund from Carrefour").
  const fits = known && CATEGORIES[type].includes(known.category);
  const yesterday = YESTERDAY.test(phrase) || (YESTERDAY.test(transcript) && !TODAY.test(phrase));
  return {
    type,
    amount: amountOf(phrase),
    merchant: known?.merchant ?? '',
    category: fits ? known.category : type === 'income' ? 'otherIncome' : 'other',
    date: yesterday ? addDays(MOCK_TODAY, -1) : MOCK_TODAY,
    accountId: fits ? known.accountId : undefined,
  };
};

export const mockVoiceService: VoiceService = {
  getExample: () => mockVoiceSample,

  canRecord: () => true,

  // Hears the sample (whatever the language) once recording has run long enough: one tick a second.
  async record(_language, onUpdate) {
    let seconds = 0;
    let transcript = '';
    let finish: (words: string) => void = () => {};
    const finished = new Promise<VoiceHeard>((resolve) => (finish = (words) => resolve({ transcript: words, alternatives: [] })));
    const tick = setInterval(() => {
      seconds += 1;
      transcript =
        seconds >= MOCK_SEVERAL_AFTER_SECONDS ? mockVoiceSeveralSample : seconds >= MOCK_SPEECH_AFTER_SECONDS ? mockVoiceSample : '';
      const shift = seconds % mockVoiceLevels.length;
      onUpdate({ transcript, levels: [...mockVoiceLevels.slice(shift), ...mockVoiceLevels.slice(0, shift)] });
    }, 1000);
    const end = (words: string) => {
      clearInterval(tick);
      finish(words);
    };
    return { finished, stop: () => end(transcript), cancel: () => end('') };
  },

  async interpret(transcript) {
    await wait(INTERPRET_DELAY_MS);
    const words = transcript.trim();
    return splitPhrases(words).map((phrase) => interpretPhrase(phrase, words));
  },

  async linkToExisting() {
    await wait(RESPONSE_DELAY_MS);
  },
};
