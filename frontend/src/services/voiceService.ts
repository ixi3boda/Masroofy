import { getDataSource } from '@/config/env';
import { mockVoiceService } from '@/mocks/services/mockVoiceService';
import { apiVoiceService } from './api/apiVoiceService';
import { VoiceService } from './types';

/**
 * Voice entry (speech or typed words to a reviewed transaction): the in-memory mock (simulated recording), or the
 * phone's speech recognizer and the backend's voice model, per `EXPO_PUBLIC_VOICE_SOURCE` (else `EXPO_PUBLIC_API_MODE`,
 * else `mock`). Screens only call this.
 */
export const voiceService: VoiceService = getDataSource('voice') === 'api' ? apiVoiceService : mockVoiceService;
