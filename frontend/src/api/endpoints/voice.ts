import { authorizedRequest } from '../session';
import { CreateTransactionRequest, TransactionResponse, VoiceParseRequest, VoiceParseResponse } from '../types';

/** Voice parse — `200` with the draft; nothing is stored. `503 VOICE_MODEL_UNAVAILABLE` when the model is down. */
export const parseVoice = (body: VoiceParseRequest) =>
  authorizedRequest<VoiceParseResponse>('/voice/parse', { method: 'POST', body });

/**
 * Voice confirm — the same body and answers as Add Transaction (`201`, or `200` for a `clientRequestId` already
 * saved), and the transaction is saved with `source: voice`.
 */
export const confirmVoiceTransaction = (body: CreateTransactionRequest) =>
  authorizedRequest<TransactionResponse>('/voice/confirm', { method: 'POST', body });
