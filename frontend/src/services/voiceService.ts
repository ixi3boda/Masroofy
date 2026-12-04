import { mockVoiceService } from '@/mocks/services/mockVoiceService';
import { VoiceService } from './types';

/**
 * Voice entry (speech to a reviewed expense). The backend has no API for it yet, so this is the in-memory
 * mock; swap in an `api` implementation here when it exists — the screens only call this.
 */
export const voiceService: VoiceService = mockVoiceService;
