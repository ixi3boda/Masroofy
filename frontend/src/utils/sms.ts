import { BankMessage, BankMessageReview } from '@/types/sms';

const KNOWN_BANKS = ['CIB', 'NBE', 'Banque Misr', 'QNB', 'HSBC'];

/** Which review a bank message needs: withdrawals are classified, purchases are linked to their match or verified by hand. */
export const reviewTypeOf = (message: BankMessage): BankMessageReview => {
  if (message.kind === 'withdrawal') return 'withdrawal';
  return message.match ? 'match' : 'unmatched';
};

/** The bank named in the SMS text, e.g. "CIB"; `undefined` when it names none the app knows. */
export const guessBank = (body: string): string | undefined =>
  KNOWN_BANKS.find((bank) => body.toLowerCase().includes(bank.toLowerCase()));
