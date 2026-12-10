import { voiceService } from '@/services/voiceService';
import { ROUTES } from './routes';
import { router } from './router';

/**
 * "Try again" on a voice entry: record again where the app can record (the mock), else back down to the words
 * screen already in the stack (which still holds them for editing), not a second one on top.
 */
export const restartVoiceEntry = () =>
  voiceService.canRecord() ? router.replace(ROUTES.voice.capture) : router.dismissTo(ROUTES.voice.entry);
