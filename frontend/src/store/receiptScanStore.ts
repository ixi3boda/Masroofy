import { create } from 'zustand';
import { ReceiptPhoto, ScannedReceipt } from '@/types/receipt';

interface ReceiptScanState {
  /** The image being read; `null` until one is captured or picked. */
  photo: ReceiptPhoto | null;
  /** What was read, with the corrections made on the review; `null` until read. */
  receipt: ScannedReceipt | null;
  /** Starts reading `photo`, dropping anything read from the previous one. */
  startScan: (photo: ReceiptPhoto) => void;
  setReceipt: (receipt: ScannedReceipt) => void;
  clear: () => void;
}

/** The receipt scan in progress, from capture or upload to its attachment or new expense. */
export const useReceiptScanStore = create<ReceiptScanState>((set) => ({
  photo: null,
  receipt: null,
  startScan: (photo) => set({ photo, receipt: null }),
  setReceipt: (receipt) => set({ receipt }),
  clear: () => set({ photo: null, receipt: null }),
}));
