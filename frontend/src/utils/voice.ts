import { Transaction, TransactionInput } from '@/types/transaction';
import { VoiceDraft, VoiceInterpretation } from '@/types/voice';
import { formatDate, formatExactNumber } from './formatters';
import { findSameTransaction, parseTransactionDraft } from './transactions';

/** The review form filled in from what was understood; the user checks it before anything is saved. */
export const toVoiceDraft = ({ type, amount, merchant, category, date, accountId }: VoiceInterpretation): VoiceDraft => ({
  type,
  // No amount (said in another currency): the user enters what was charged in pounds.
  amount: amount === undefined ? '' : formatExactNumber(amount).replace(/\.00$/, ''),
  title: merchant,
  category,
  date: formatDate(date),
  accountId: accountId ?? null,
  note: '',
  keepSeparate: false,
});

export type VoiceDraftStatus =
  | { kind: 'incomplete' }
  /** Already recorded: confirming links to it instead of adding it again. */
  | { kind: 'recorded'; input: TransactionInput; existing: Transaction }
  | { kind: 'ready'; input: TransactionInput };

/** Whether a heard transaction can be saved, and whether it is one already recorded. */
export const getVoiceDraftStatus = (draft: VoiceDraft, transactions: Transaction[], today: string): VoiceDraftStatus => {
  const parsed = parseTransactionDraft(draft, draft.type, true, today);
  if ('errors' in parsed) return { kind: 'incomplete' };
  const existing = draft.keepSeparate ? undefined : findSameTransaction(transactions, parsed.input);
  return existing ? { kind: 'recorded', input: parsed.input, existing } : { kind: 'ready', input: parsed.input };
};
