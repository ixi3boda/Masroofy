import { parseVoice } from '@/api/endpoints/voice';
import { VoiceParseItem } from '@/api/types';
import { CATEGORIES } from '@/constants/categories';
import { CURRENCY } from '@/constants/app';
import { strings } from '@/strings';
import { TransactionCategory, TransactionType } from '@/types/transaction';
import { VoiceInterpretation } from '@/types/voice';
import { transactionService } from '../transactionService';
import { VoiceService } from '../types';

/**
 * The backend's voice model behind `VoiceService` (used when the voice source is `api`). It reads text only, so
 * the app sends the words the user typed or dictated with the keyboard's microphone (`source: typed`); there is
 * no recording here. Reviewed entries are saved by `transactionService.createTransaction(input, 'voice')`.
 */

const toType = (type: VoiceParseItem['type']): TransactionType => (type === 'INCOME' ? 'income' : 'expense');

/** The model's category when it is one of this type's; else the type's "other". */
const toCategory = (type: TransactionType, key: string | undefined): TransactionCategory => {
  const known = CATEGORIES[type].find((category) => category === key);
  return known ?? (type === 'income' ? 'otherIncome' : 'other');
};

/**
 * The review needs an amount in pounds: one said in another currency is left for the user to enter as charged.
 * An item without any amount was not a transaction (e.g. "hello"), so it is not offered for review.
 */
const toInterpretation = (item: VoiceParseItem, today: string): VoiceInterpretation | null => {
  const amount = item.amount === undefined ? undefined : Number(item.amount);
  if (amount === undefined || !(amount > 0)) return null;
  const type = toType(item.type);
  const inPounds = !item.currency || item.currency === CURRENCY;
  return {
    type,
    ...(inPounds ? { amount } : {}),
    // Without a merchant, the words the model kept ("freelance work", "السوبر ماركت") are the best title.
    merchant: (item.merchant ?? item.note ?? '').trim(),
    category: toCategory(type, item.categoryKey),
    // The model drops a date in the future; the review then starts on today.
    date: item.date ?? today,
  };
};

export const apiVoiceService: VoiceService = {
  getExample: () => strings.voice.entry.typedExample,

  canRecord: () => false,

  listen: () => ({ transcript: '', levels: [] }),

  async interpret(transcript) {
    const answer = await parseVoice({ text: transcript.trim(), source: 'typed' });
    const today = transactionService.getToday();
    const items = answer.items?.length ? answer.items : [answer];
    return items.map((item) => toInterpretation(item, today)).filter((item) => item !== null);
  },

  // Linking only means "don't add it again": the backend has nothing to record.
  linkToExisting: async () => {},
};
