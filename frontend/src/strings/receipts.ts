import { CURRENCY } from '@/constants/app';

/** Copy for the "05 / Receipt Scanning" screens. Notes marked "mock only" are shown only while receipts run on mock data. */
export const receiptStrings = {
  totalLabel: `TOTAL · ${CURRENCY}`,
  account: 'Account',
  recordMeta: (category: string, date: string) => `${category} · ${date}`,
  cancel: 'Cancel',
  /** A picked image whose text can't be read: shown in place of its receipt. */
  blurry: {
    title: 'Text out of focus',
    message: 'The merchant, date and total on this image are blurred.',
  },

  scan: {
    title: 'Scan Receipt',
    intro: 'Keep all four edges inside the frame.',
    caption: 'Camera preview',
    /** Mock only. */
    previewCaption: 'Static capture preview',
    flashOn: 'Flash on',
    upload: 'Upload from photos',
    permissionTitle: 'Camera permission needed',
    permissionMessage: 'Allow access only when you choose to scan, or upload a receipt instead.',
    /** Mock only. */
    previewNote: 'This preview does not use your camera: the shutter captures the sample Carrefour receipt.',
  },

  upload: {
    title: 'Choose Receipt',
    /** Mock only. */
    previewChip: 'Photo selection · Static preview',
    intro: 'Only your selected receipt is shared. The rest of your photo library is never read.',
    caption: 'Selected receipt',
    footnote: 'Keep the date, total and all four edges visible.',
    selectedSummary: (date: string, total: string) => `${date} · ${total} · Selected`,
    blurrySummary: 'Text out of focus · Selected',
    bannerTitle: 'Selected photo only',
    bannerMessage: 'Your recorded expenses are checked for a match before the receipt is attached as evidence.',
    /** Mock only. */
    previewNote: 'Sample photos stand in for your library: “Choose another photo” moves to the next one.',
    use: 'Use selected receipt',
    another: 'Choose another photo',
  },

  processing: {
    title: 'Reading Receipt',
    /** Mock only. */
    previewChip: 'OCR processing · Simulated',
    heading: 'Reading receipt details',
    description: 'Locating the merchant, date and total on the selected receipt.',
    steps: [
      { label: 'Selected receipt', status: 'Ready' },
      { label: 'Extract text', status: 'In progress' },
      { label: 'Review & match', status: 'Next' },
    ],
    footnote: 'No percentage or completion time is estimated.',
    bannerTitle: 'Review comes first',
    bannerMessage: 'You check the extracted text before any attachment or expense is saved.',
  },

  review: {
    title: 'Review Receipt',
    ocrTitle: 'OCR complete · Check every field',
    ocrMessage: 'Text recognition can make mistakes. Edit the extracted details before confirming.',
    merchant: 'Merchant',
    total: `Total · ${CURRENCY}`,
    date: 'Date',
    category: 'Category',
    merchantError: 'Enter the merchant on the receipt.',
    totalError: 'Enter a positive amount.',
    matchTitle: 'Matching transaction found',
    matchMessage: (amount: string, merchant: string) =>
      `This receipt will be attached to the existing ${amount} ${merchant} expense. No new expense will be added.`,
    noMatchTitle: 'No matching transaction',
    noMatchMessage: 'No recorded expense has this total on this date. Review it as a new expense instead.',
    footnote: 'The receipt image stays as captured. You choose what to keep.',
    confirm: 'Confirm & attach receipt',
    reviewNew: 'Review as new expense',
    retake: 'Retake receipt',
  },

  reviewNew: {
    title: 'Review New Receipt',
    chip: 'No matching record',
    bannerTitle: 'New receipt',
    bannerMessage: 'No recorded expense matches this receipt. Check every required field; nothing is saved until you confirm.',
    cardTitle: 'Receipt details',
    cardSubtitle: 'Editable fields · Not yet recorded',
    required: (label: string) => `${label} · Required`,
    merchantPlaceholder: 'Enter receipt merchant',
    totalPlaceholder: 'Enter a positive amount',
    datePlaceholder: 'Choose receipt date',
    categoryPlaceholder: 'Choose and verify category',
    accountPlaceholder: 'Choose and verify tracking account',
    checkTitle: 'I checked the receipt details',
    checkDescription: 'Amount, merchant, date, category and account',
    checkRequired: 'Confirm that you checked the receipt details.',
    existingTitle: 'Check for an existing transaction',
    existingMessage: 'Only create a new expense if it is not already recorded.',
    matchTitle: (merchant: string) => `Already recorded: ${merchant}`,
    matchMessage: (amount: string, date: string) =>
      `An expense of ${amount} on ${date} is already recorded. Attach the receipt to it instead of adding a duplicate.`,
    attachInstead: 'Attach to existing expense',
    saveFailed: 'Couldn’t save the expense',
    save: 'Save new expense',
    retake: 'Retake or upload',
  },

  attached: {
    title: 'Receipt Saved',
    heading: 'Receipt attached',
    description: (merchant: string) => `Your ${merchant} receipt is safely kept with the existing transaction.`,
    chip: 'Attached to existing record',
    status: 'Status',
    recorded: 'Recorded',
    footnote: (month: string, spending: string) => `Included in ${month} spending of ${spending}.`,
    bannerTitle: 'No duplicate expense added',
    bannerMessage: (month: string, spending: string) =>
      `Only the receipt attachment changed. ${month} spending remains ${spending}.`,
    viewTransaction: 'View transaction',
    backHome: 'Back to Home',
  },

  saved: {
    title: 'Receipt Expense Saved',
    heading: 'New expense saved',
    description: (merchant: string) => `Your ${merchant} receipt is kept with the new expense you confirmed.`,
    cardTitle: 'Confirmed receipt fields',
    merchant: 'Merchant',
    amount: 'Amount',
    date: 'Date',
    category: 'Category',
    chip: 'Receipt kept with the new expense',
    bannerTitle: (month: string) => `Added once to ${month} spending`,
    bannerMessage: (amount: string, month: string, spending: string) =>
      `The ${amount} expense was saved once. ${month} spending is now ${spending}.`,
    viewTransaction: 'View transaction',
    backHome: 'Back to Home',
  },

  unreadable: {
    title: 'Couldn’t Read Receipt',
    heading: 'Receipt text isn’t clear',
    description: 'The receipt could not provide reliable fields. No merchant or amount has been guessed.',
    tipsTitle: 'Try a clearer image',
    tips: [
      'Place the receipt flat in even light.',
      'Include all four edges and keep the total in focus.',
      'If camera access is unavailable, upload a selected image or type the details manually.',
    ],
    bannerTitle: 'Nothing saved',
    bannerMessage: 'No expense or attachment has been created.',
    retake: 'Retake receipt',
    upload: 'Upload another receipt',
    manual: 'Enter manually',
  },

  attachFailed: {
    title: 'Receipt Not Attached',
    heading: 'Couldn’t attach receipt',
    description: 'The attachment save attempt failed. Your reviewed details and receipt evidence are retained.',
    recordTitle: (merchant: string) => `Existing ${merchant} record`,
    attachment: 'Attachment',
    notSaved: 'Not saved',
    bannerTitle: 'Retry attachment only',
    bannerMessage: (merchant: string, amount: string, month: string, spending: string) =>
      `Keep this receipt with the same ${merchant} record. Do not create another ${amount} expense. ${month} spending remains ${spending}.`,
    stillFailing: 'Still couldn’t attach the receipt. Try again in a moment.',
    /** Mock only. */
    previewNote: 'Simulated failure: no file has been uploaded or saved.',
    retry: 'Retry',
    backToReview: 'Back to review',
  },
};
