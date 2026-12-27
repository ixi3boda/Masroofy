import { authorizedRequest } from '../session';
import { CreateTransactionRequest, TransactionPageResponse, TransactionResponse } from '../types';

/** API 15 — the user's confirmed income and expenses, newest first, `limit` (1–200) at a time. */
export const listTransactions = (limit: number, cursor?: string) =>
  authorizedRequest<TransactionPageResponse>(
    `/transactions?limit=${limit}${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`,
    { method: 'GET' },
  );

/** One of the user's transactions; `404 NOT_FOUND` when unknown, deleted or another user's. */
export const getTransaction = (id: string) =>
  authorizedRequest<TransactionResponse>(`/transactions/${encodeURIComponent(id)}`, { method: 'GET' });

/** API 14 — `201`, or `200` when the same `clientRequestId` was already saved (docs/frontend-api/12-add-transaction.md). */
export const createTransaction = (body: CreateTransactionRequest) =>
  authorizedRequest<TransactionResponse>('/transactions', { method: 'POST', body });
