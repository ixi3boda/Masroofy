import { create } from 'zustand';
import { TransactionDraft } from '@/types/transaction';
import { VoiceLanguage } from '@/types/voice';

interface VoiceEntryState {
  language: VoiceLanguage;
  consented: boolean;
  /** The words of the last recording, as heard or as corrected on the review. */
  transcript: string;
  /** The review form; `null` until a recording has been interpreted. */
  draft: TransactionDraft | null;
  setLanguage: (language: VoiceLanguage) => void;
  toggleConsent: () => void;
  setTranscript: (transcript: string) => void;
  setDraft: (draft: TransactionDraft) => void;
  /** Clears the recording and its review; keeps the language and consent for the next one. */
  clearEntry: () => void;
}

/** The voice entry in progress, from the consent screen to its confirmation. */
export const useVoiceEntryStore = create<VoiceEntryState>((set) => ({
  language: 'en',
  consented: false,
  transcript: '',
  draft: null,
  setLanguage: (language) => set({ language }),
  toggleConsent: () => set((state) => ({ consented: !state.consented })),
  setTranscript: (transcript) => set({ transcript }),
  setDraft: (draft) => set({ draft }),
  clearEntry: () => set({ transcript: '', draft: null }),
}));
