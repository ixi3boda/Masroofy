import { authorizedRequest } from '../session';
import {
  ConfirmPendingSmsRequest,
  ConfirmPendingSmsResponse,
  PendingTransactionResponse,
  PendingTransactionStatus,
  SmsParseRequest,
  SmsParseResponse,
} from '../types';

/** API 16 — `201` stored as pending, `200` not a transaction or already stored (docs/frontend-api/13-sms.md). */
export const parseSms = (body: SmsParseRequest) =>
  authorizedRequest<SmsParseResponse>('/sms/parse', { method: 'POST', body });

/** API 17 — `200`, newest first. */
export const listPendingSms = (status: PendingTransactionStatus | 'all', limit: number) =>
  authorizedRequest<PendingTransactionResponse[]>(`/sms/pending?status=${status}&limit=${limit}`, { method: 'GET' });

/** API 19 — `201` the transaction is saved, `200` it was saved before; `409` the SMS was ignored. */
export const confirmPendingSms = (id: string, body: ConfirmPendingSmsRequest) =>
  authorizedRequest<ConfirmPendingSmsResponse>(`/sms/pending/${encodeURIComponent(id)}/confirm`, { method: 'POST', body });

/** API 20 — `200`, also when already ignored. */
export const ignorePendingSms = (id: string) =>
  authorizedRequest<PendingTransactionResponse>(`/sms/pending/${encodeURIComponent(id)}/ignore`, { method: 'POST' });
