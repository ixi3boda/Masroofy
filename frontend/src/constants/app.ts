/** Currency code shown before every amount. */
export const CURRENCY = 'EGP';

/** Transaction limits, the same as the backend's CreateTransactionRequest. */
export const TRANSACTION_TITLE_MAX_LENGTH = 120;
export const TRANSACTION_NOTE_MAX_LENGTH = 1000;
/** At most 12 digits before the decimal point. */
export const TRANSACTION_AMOUNT_MAX = 999_999_999_999.99;

/** The longest sentence the voice model reads (POST /voice/parse `text`). */
export const VOICE_TEXT_MAX_LENGTH = 1000;

/** Length of every emailed verification / password-reset code. */
export const VERIFICATION_CODE_LENGTH = 6;

/** Seconds before "Resend code" becomes available again, when the server does not say (it uses 60). */
export const RESEND_COOLDOWN_SECONDS = 60;

/** New-password length limits, the same as the backend's PasswordPolicy. */
export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;

/** Paydays a salary plan can fall on; capped at 28 so every month has one. */
export const SALARY_PAYDAYS = [1, 5, 10, 15, 20, 25, 28];

/** First day of the calendar week: Saturday (6), as in Egypt. 0 = Sunday. */
export const WEEK_STARTS_ON = 6;
