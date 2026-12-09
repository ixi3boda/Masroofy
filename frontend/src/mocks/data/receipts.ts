import { ReceiptPhoto, ScannedReceipt } from '@/types/receipt';

/** The Carrefour receipt of the "05 / Receipt Scanning" frames: the same EGP 850 expense recorded on 28 Oct. QA-only. */
const carrefourReceipt: ScannedReceipt = {
  merchant: 'Carrefour',
  subtitle: 'Cairo, Egypt · Receipt 4821',
  date: '2026-10-28',
  time: '14:32',
  total: 850,
  footnote: 'Paid by card •4821 · VAT included',
  lines: [
    { label: 'Fresh produce', amount: 185 },
    { label: 'Dairy & eggs', amount: 215 },
    { label: 'Pantry essentials', amount: 320 },
    { label: 'Household items', amount: 130 },
  ],
  closingNote: 'Thank you for shopping with us',
};

/** A receipt no recorded expense matches, so it is reviewed as a new expense (05-06). QA-only. */
const spinneysReceipt: ScannedReceipt = {
  merchant: 'Spinneys',
  subtitle: 'New Cairo, Egypt · Receipt 1207',
  date: '2026-10-27',
  time: '19:05',
  total: 320,
  footnote: 'Paid in cash · VAT included',
  lines: [
    { label: 'Bakery', amount: 85 },
    { label: 'Fruit & vegetables', amount: 140 },
    { label: 'Beverages', amount: 95 },
  ],
  closingNote: 'Thank you for your visit',
};

/** What the camera "captures" in mock mode: the Carrefour receipt. QA-only. */
export const mockCameraPhoto: ReceiptPhoto = { id: 'photo-camera', label: 'Carrefour receipt', receipt: carrefourReceipt };

/**
 * The photos "Upload from photos" offers in mock mode, one per review path: an existing expense (05-04),
 * a new one (05-06) and an image too blurry to read (05-08). QA-only.
 */
export const mockReceiptPhotos: ReceiptPhoto[] = [
  { id: 'photo-carrefour', label: 'Carrefour receipt', receipt: carrefourReceipt },
  { id: 'photo-spinneys', label: 'Spinneys receipt', receipt: spinneysReceipt },
  { id: 'photo-blurry', label: 'Blurry receipt photo' },
];
