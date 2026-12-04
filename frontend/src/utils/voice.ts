import { TransactionDraft } from '@/types/transaction';
import { VoiceInterpretation } from '@/types/voice';
import { formatDate, formatExactNumber } from './formatters';

/** The review form filled in from what was understood; the user checks it before anything is saved. */
export const toVoiceDraft = ({ amount, merchant, category, date, accountId }: VoiceInterpretation): TransactionDraft => ({
  amount: formatExactNumber(amount).replace(/\.00$/, ''),
  title: merchant,
  category,
  date: formatDate(date),
  accountId: accountId ?? null,
  note: '',
});
