import type { ReceiptPreviewProps } from '@components/molecules/ReceiptPreview';
import { strings } from '@/strings';
import { ScannedReceipt } from '@/types/receipt';
import { TransactionReceipt } from '@/types/transaction';
import { formatDate, formatExactNumber } from './formatters';

/** How a receipt prints on its slip; the itemised lines only when `withLines` (full capture and selection views). */
export const toReceiptPreview = (
  receipt: TransactionReceipt | ScannedReceipt,
  withLines = false,
): ReceiptPreviewProps => ({
  merchant: receipt.merchant,
  subtitle: receipt.subtitle,
  date: formatDate(receipt.date),
  time: receipt.time,
  totalLabel: strings.receipts.totalLabel,
  total: formatExactNumber(receipt.total),
  footnote: receipt.footnote,
  ...(withLines && 'lines' in receipt
    ? {
        items: receipt.lines.map(({ label, amount }) => ({ label, amount: formatExactNumber(amount) })),
        closingNote: receipt.closingNote,
      }
    : null),
});

/** The evidence kept with a transaction: the receipt as read, with the user's corrections, without its lines. */
export const toTransactionReceipt = ({ merchant, subtitle, date, time, total, footnote }: TransactionReceipt): TransactionReceipt => ({
  merchant,
  subtitle,
  date,
  time,
  total,
  footnote,
});
