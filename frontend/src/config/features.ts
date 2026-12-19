import type { IconName } from '@components/atoms/Icon';
import { isMockSource } from './env';

/** Features the app shows but that cannot be used yet everywhere: they open the "coming soon" sheet instead. */
export type ComingSoonFeature =
  | 'budgets'
  | 'savings'
  | 'salary'
  | 'insights'
  | 'markets'
  | 'receipts'
  | 'editTransaction'
  | 'deleteTransaction'
  | 'reminders'
  | 'accounts'
  | 'settings'
  | 'profile';

/**
 * Whether each feature can be used now.
 * - Built in the app but with no backend API yet (planning, insights, markets, receipts): only in the
 *   all-mock demo (auth on `mock`). With a real account their data would be fake, so they wait.
 * - Edit and delete of a transaction: the backend has no API for them, so they work only on the mock transactions.
 * - Not built at all yet (reminders, accounts, settings, profile): never.
 */
const READY: Record<ComingSoonFeature, () => boolean> = {
  budgets: () => isMockSource('auth'),
  savings: () => isMockSource('auth'),
  salary: () => isMockSource('auth'),
  insights: () => isMockSource('auth'),
  markets: () => isMockSource('auth'),
  receipts: () => isMockSource('auth'),
  editTransaction: () => isMockSource('transactions'),
  deleteTransaction: () => isMockSource('transactions'),
  reminders: () => false,
  accounts: () => false,
  settings: () => false,
  profile: () => false,
};

export const isFeatureReady = (feature: ComingSoonFeature): boolean => READY[feature]();

/** The mark shown on the sheet: the same icon as the button that opened it. */
export const COMING_SOON_ICONS: Record<ComingSoonFeature, IconName> = {
  budgets: 'wallet',
  savings: 'piggy-bank',
  salary: 'salary',
  insights: 'chart-column',
  markets: 'trending-up',
  receipts: 'scan',
  editTransaction: 'pencil',
  deleteTransaction: 'trash',
  reminders: 'bell',
  accounts: 'landmark',
  settings: 'settings',
  profile: 'user',
};
