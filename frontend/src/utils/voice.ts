import { VOICE_LANGUAGES } from '@/constants/app';
import { strings } from '@/strings';
import { TransactionDraft } from '@/types/transaction';
import { VoiceInterpretation } from '@/types/voice';
import { formatDate, formatExactNumber } from './formatters';

/** The language switch of the voice screens. */
export const VOICE_LANGUAGE_OPTIONS = VOICE_LANGUAGES.map((value) => ({ value, label: strings.voice.languages[value] }));

/** The review form filled in from what was understood; the user checks it before anything is saved. */
export const toVoiceDraft = ({ amount, merchant, category, date, accountId }: VoiceInterpretation): TransactionDraft => ({
  amount: formatExactNumber(amount).replace(/\.00$/, ''),
  title: merchant,
  category,
  date: formatDate(date),
  accountId: accountId ?? null,
  note: '',
});
