import Constants from 'expo-constants';
import { followDevHost } from '@/utils/apiUrl';

/**
 * The only place that reads `process.env`. Expo inlines `EXPO_PUBLIC_*` values
 * at bundle time, so each one is read by its literal name and changes need
 * `npx expo start -c`. Values come from `frontend/.env.local` (template:
 * `frontend/.env.example`). With nothing set, every service runs on its mock.
 */

export type DataSource = 'mock' | 'api';
export type ServiceName =
  | 'auth'
  | 'dashboard'
  | 'sms'
  | 'transactions'
  | 'voice'
  | 'planning'
  | 'receipts'
  | 'insights'
  | 'markets';

/** Services that have a backend API today. `api` for any other one falls back to `mock`. */
const HAS_API: Record<ServiceName, boolean> = {
  auth: true,
  dashboard: true,
  sms: true,
  transactions: true,
  voice: true,
  planning: false,
  receipts: false,
  insights: false,
  markets: false,
};

const warn = (message: string) => {
  if (__DEV__) console.warn(`[config] ${message}`);
};

const parseSource = (name: string, value: string | undefined): DataSource | undefined => {
  if (!value?.trim()) return undefined;
  const normalized = value.trim().toLowerCase();
  if (normalized === 'mock' || normalized === 'api') return normalized;
  warn(`${name}="${value}" is not "mock" or "api"; using "mock".`);
  return 'mock';
};

const API_MODE = parseSource('EXPO_PUBLIC_API_MODE', process.env.EXPO_PUBLIC_API_MODE) ?? 'mock';

const requested: Record<ServiceName, DataSource> = {
  auth: parseSource('EXPO_PUBLIC_AUTH_SOURCE', process.env.EXPO_PUBLIC_AUTH_SOURCE) ?? API_MODE,
  dashboard: parseSource('EXPO_PUBLIC_DASHBOARD_SOURCE', process.env.EXPO_PUBLIC_DASHBOARD_SOURCE) ?? API_MODE,
  sms: parseSource('EXPO_PUBLIC_SMS_SOURCE', process.env.EXPO_PUBLIC_SMS_SOURCE) ?? API_MODE,
  voice: parseSource('EXPO_PUBLIC_VOICE_SOURCE', process.env.EXPO_PUBLIC_VOICE_SOURCE) ?? API_MODE,
  planning: parseSource('EXPO_PUBLIC_PLANNING_SOURCE', process.env.EXPO_PUBLIC_PLANNING_SOURCE) ?? API_MODE,
  receipts: parseSource('EXPO_PUBLIC_RECEIPTS_SOURCE', process.env.EXPO_PUBLIC_RECEIPTS_SOURCE) ?? API_MODE,
  insights: parseSource('EXPO_PUBLIC_INSIGHTS_SOURCE', process.env.EXPO_PUBLIC_INSIGHTS_SOURCE) ?? API_MODE,
  markets: parseSource('EXPO_PUBLIC_MARKETS_SOURCE', process.env.EXPO_PUBLIC_MARKETS_SOURCE) ?? API_MODE,
  transactions:
    parseSource('EXPO_PUBLIC_TRANSACTIONS_SOURCE', process.env.EXPO_PUBLIC_TRANSACTIONS_SOURCE) ?? API_MODE,
};

const resolveSource = (service: ServiceName): DataSource => {
  if (requested[service] === 'api' && !HAS_API[service]) {
    warn(`the backend has no ${service} API yet; ${service} uses "mock".`);
    return 'mock';
  }
  return requested[service];
};

const AUTH_SOURCE = resolveSource('auth');
const DASHBOARD_SOURCE = resolveSource('dashboard');

/** Transactions are saved for the signed-in user, so `api` needs the real auth; Home should read the same data. */
const resolveTransactionsSource = (): DataSource => {
  const source = resolveSource('transactions');
  if (source !== 'api') return source;
  if (AUTH_SOURCE !== 'api') {
    warn('transactions on "api" need EXPO_PUBLIC_AUTH_SOURCE=api; transactions use "mock".');
    return 'mock';
  }
  if (DASHBOARD_SOURCE !== 'api') {
    warn('transactions are on "api" but the dashboard is on "mock": Home won\'t show saved transactions.');
  }
  return source;
};

/** SMS are saved for the signed-in user too; Home's SMS dot and totals should read the same data. */
const resolveSmsSource = (): DataSource => {
  const source = resolveSource('sms');
  if (source !== 'api') return source;
  if (AUTH_SOURCE !== 'api') {
    warn('SMS on "api" need EXPO_PUBLIC_AUTH_SOURCE=api; SMS use "mock".');
    return 'mock';
  }
  if (DASHBOARD_SOURCE !== 'api') {
    warn('SMS are on "api" but the dashboard is on "mock": Home won\'t show saved SMS transactions.');
  }
  return source;
};

/** The voice model reads the words for the signed-in user, and what is confirmed is one of their transactions. */
const resolveVoiceSource = (): DataSource => {
  const source = resolveSource('voice');
  if (source !== 'api') return source;
  if (AUTH_SOURCE !== 'api') {
    warn('voice on "api" needs EXPO_PUBLIC_AUTH_SOURCE=api; voice uses "mock".');
    return 'mock';
  }
  if (resolveSource('transactions') !== 'api') {
    warn('voice is on "api" but transactions are on "mock": reviewed voice entries are saved in the mock.');
  }
  return source;
};

const SOURCES: Record<ServiceName, DataSource> = {
  auth: AUTH_SOURCE,
  dashboard: DASHBOARD_SOURCE,
  sms: resolveSmsSource(),
  transactions: resolveTransactionsSource(),
  voice: resolveVoiceSource(),
  planning: resolveSource('planning'),
  receipts: resolveSource('receipts'),
  insights: resolveSource('insights'),
  markets: resolveSource('markets'),
};

/** Where a service gets its data: its in-memory mock or the real backend. */
export const getDataSource = (service: ServiceName): DataSource => SOURCES[service];

/** True when `service` runs on its mock (screens use this only for mock-only QA hints). */
export const isMockSource = (service: ServiceName): boolean => SOURCES[service] === 'mock';

const CONFIGURED_API_URL = (process.env.EXPO_PUBLIC_API_URL?.trim() || 'http://localhost:8080/api/v1').replace(/\/+$/, '');

/**
 * Backend base URL, without a trailing slash, e.g. `http://192.168.1.40:8080/api/v1`. In development a Wi-Fi IP
 * in `EXPO_PUBLIC_API_URL` follows the PC's current one, read from where Metro served the app (`followDevHost`).
 */
export const API_URL = __DEV__ ? followDevHost(CONFIGURED_API_URL, Constants.expoConfig?.hostUri) : CONFIGURED_API_URL;

if (__DEV__ && API_URL !== CONFIGURED_API_URL) {
  console.info(`[config] The PC's IP changed: using ${API_URL} instead of ${CONFIGURED_API_URL}.`);
}

/** Request timeout in milliseconds. */
export const API_TIMEOUT_MS = Number(process.env.EXPO_PUBLIC_API_TIMEOUT_MS) || 15000;
