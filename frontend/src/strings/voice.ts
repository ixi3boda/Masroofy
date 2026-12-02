/** Copy for the "06 / Voice Transactions" screens. Notes marked "mock only" are shown only while voice runs on mock data. */
export const voiceStrings = {
  languages: {
    en: 'English',
    'ar-EG': 'Arabic (Egypt)',
  },

  entry: {
    title: 'Voice Entry',
    heading: 'Start with your own words',
    description: 'Choose a language, then review microphone consent before recording in the app.',
    idleTitle: 'Ready when you are',
    idleStatus: 'Not listening · No recording has started',
    example: (sample: string) => `Example: “${sample}”`,
    permissionTitle: 'Microphone permission not granted',
    permissionMessage:
      'The app would need your consent and device microphone permission before recording. You can choose manual entry instead.',
    consentTitle: 'I consent to recording this voice entry',
    consentIdle: 'Not selected · Required before recording',
    consentGiven: 'Selected · You can start recording',
    consentRequired: 'Tick the consent box to start recording.',
    /** Mock only. */
    previewNote: 'Static start and consent design only. This preview never listens or requests device permission.',
    start: 'Start recording preview',
    typeManually: 'Type manually',
    cancel: 'Cancel',
  },

  capture: {
    title: 'Voice Entry',
    heading: 'Say it. Review it. Save it.',
    description: 'A simple way to note an expense in your own words.',
    status: (time: string) => `Recording preview · ${time}`,
    listening: 'Listening…',
    caption: 'Tap the microphone to stop · Illustrative only',
    privacyTitle: 'Your voice, your choice',
    privacyMessage:
      'Recording requires your consent and microphone permission. This static preview is not listening. You can edit everything before saving.',
    review: 'Review transcript',
    cancel: 'Cancel',
  },

  processing: {
    title: 'Interpreting Voice',
    /** Mock only. */
    previewChip: 'Processing preview · Simulated',
    heading: 'Preparing your review',
    description: 'Interpreting the recorded words. Nothing is saved automatically.',
    transcriptTitle: (language: string) => `Transcript · ${language}`,
    steps: [
      { label: 'Recording', value: 'Ended' },
      { label: 'Interpret details', value: 'In progress' },
      { label: 'Check existing record', value: 'Next' },
    ],
    bannerTitle: 'Review before confirmation',
    bannerMessage:
      'You confirm every detail before anything is saved. If the expense is already recorded, confirming links to it instead of adding another.',
    cancel: 'Cancel',
  },

  review: {
    title: 'Review Voice Entry',
    correctTitle: 'Correct Voice Entry',
    chip: (language: string) => `${language} · Review before saving`,
    correctChip: (language: string) => `${language} · Correction required`,
    transcriptCaption: 'Edit words here before confirming the details below.',
    correctCaption: 'Edit the words, then verify every required field below.',
    amount: 'Amount · EGP',
    merchant: 'Merchant',
    category: 'Category',
    date: (isToday: boolean) => (isToday ? 'Date · Today' : 'Date'),
    account: 'Account',
    required: (label: string) => `${label} · Required`,
    categoryPlaceholder: 'Select a category',
    datePlaceholder: 'e.g. 28 Oct 2026',
    accountPlaceholder: 'Select an account',
    checkTitle: 'Check the account and date',
    checkMessage: 'Voice entries are easy to mishear. Confirm the account and date before saving.',
    errorTitle: 'Confirm the required details',
    errorMessage:
      'Amount must be positive. Category, account and date must be verified before continuing. Nothing is saved from unconfirmed words.',
    verifyTitle: 'I verified amount, category, date & account',
    verifyIdle: 'Required · Not yet confirmed',
    verifyDone: 'Confirmed',
    existingTitle: 'Existing record retained',
    existingMessage: (merchant: string, amount: string, month: string) =>
      `These are the details of the same ${merchant} ${amount} record already included in ${month} spending. Confirmation links to it; no duplicate is added.`,
    save: 'Save reviewed expense',
    reviewCorrections: 'Review corrections',
    tryAgain: 'Try again',
    cancel: 'Cancel',
  },

  match: {
    title: 'Voice Entry Confirmed',
    heading: (merchant: string) => `Existing ${merchant} record confirmed`,
    description: (merchant: string, month: string) =>
      `The reviewed voice entry refers to the ${merchant} expense already in your ${month} records.`,
    chip: 'No duplicate added',
    warningTitle: (month: string) => `Matching transaction found in ${month} spending`,
    warningMessage: (merchant: string, amount: string, date: string) => `(${merchant} — ${amount} on ${date}).`,
    recordMeta: (category: string, date: string) => `${category} · ${date}`,
    account: 'Account',
    status: 'Status',
    existingRecord: 'Existing record',
    transcript: (transcript: string) => `Transcript: ${transcript}`,
    outcomeTitle: 'Outcome depends on your choice',
    outcomeMessage: (month: string, spending: string, balance: string, amount: string) =>
      `If you link to the existing transaction, ${month} spending stays ${spending} and tracked balance stays ${balance}.\nIf you save as a new expense, a separate second ${amount} expense is created.`,
    /** Mock only. */
    previewNote: 'Static outcome of the existing review; no speech recognition or ledger save is performed.',
    link: 'LINK TO EXISTING TRANSACTION',
    saveNew: 'SAVE AS NEW EXPENSE',
    discard: 'CANCEL / DISCARD',
  },

  error: {
    title: 'Voice Entry',
    chip: 'Recognition error',
    /** Mock only. */
    previewChip: 'Recognition error · Static preview',
    heading: 'We couldn’t make that out',
    description: 'No clear speech or reliable transcript was available. No transaction details have been guessed.',
    tryTitle: 'Try again in the app',
    tryMessage: 'Check microphone permission, choose English or Arabic (Egypt), and speak clearly in a quiet place.',
    manualMessage: 'You can always enter the details manually instead.',
    bannerTitle: 'Nothing recorded',
    bannerMessage: 'No expense was saved and no balance changed.',
    retry: 'Retry recording preview',
    typeManually: 'Type manually',
    cancel: 'Cancel',
  },
};
