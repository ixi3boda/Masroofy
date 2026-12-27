import { TransactionReceipt } from './transaction';

/** One printed line of a receipt, e.g. "Fresh produce · 185.00". */
export interface ReceiptLine {
  label: string;
  amount: number;
}

/** What text recognition read from a receipt image: the evidence fields plus its printed lines. */
export interface ScannedReceipt extends TransactionReceipt {
  lines: ReceiptLine[];
  /** e.g. "Thank you for shopping with us" */
  closingNote?: string;
}

/** A receipt image the user captured or picked. */
export interface ReceiptPhoto {
  id: string;
  /** e.g. "Carrefour receipt" */
  label: string;
  /** What the image shows; unset when it is too blurry to read. */
  receipt?: ScannedReceipt;
}
