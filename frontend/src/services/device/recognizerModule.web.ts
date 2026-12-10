import { ExpoSpeechRecognitionModule } from 'expo-speech-recognition';

/** In the browser: its Web Speech API (Chrome, Edge, Safari); `isRecognitionAvailable()` is false where it's missing. */
export const recognizerModule: typeof ExpoSpeechRecognitionModule | null = ExpoSpeechRecognitionModule;
