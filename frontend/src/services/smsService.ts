import { getDataSource } from '@/config/env';
import { mockSmsService } from '@/mocks/services/mockSmsService';
import { apiSmsService } from './api/apiSmsService';
import { SmsService } from './types';

/**
 * Bank SMS import and review: the mock or the real backend (APIs 16, 17, 20), picked
 * by `EXPO_PUBLIC_SMS_SOURCE` (else `EXPO_PUBLIC_API_MODE`, else `mock`). The SMS
 * screens only call this.
 */
export const smsService: SmsService = getDataSource('sms') === 'api' ? apiSmsService : mockSmsService;
