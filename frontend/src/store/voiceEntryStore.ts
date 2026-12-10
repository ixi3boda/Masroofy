import { create } from 'zustand';
import { VoiceDraft, VoiceHeard, VoiceLanguage, VoiceSpeech } from '@/types/voice';

interface VoiceEntryState {
  consented: boolean;
  /** What the recognizer listens for; kept for the next recording. */
  language: VoiceLanguage;
  /** The words of the last recording, as heard or as corrected on the review. */
  transcript: string;
  /** The recognizer's other guesses for `transcript`; `null` once the words were typed or corrected. */
  speech: VoiceSpeech | null;
  /** One review form per transaction heard, in the order they were said; empty until interpreted. */
  drafts: VoiceDraft[];
  toggleConsent: () => void;
  setLanguage: (language: VoiceLanguage) => void;
  /** Typed or corrected words. */
  setTranscript: (transcript: string) => void;
  /** What a recording heard. */
  setHeard: (heard: VoiceHeard) => void;
  setDrafts: (drafts: VoiceDraft[]) => void;
  updateDraft: (index: number, draft: VoiceDraft) => void;
  removeDraft: (index: number) => void;
  /** Clears the recording and its review; keeps the consent and language for the next one. */
  clearEntry: () => void;
}

/** The voice entry in progress, from the consent screen to its confirmation. */
export const useVoiceEntryStore = create<VoiceEntryState>((set) => ({
  consented: false,
  language: 'ar',
  transcript: '',
  speech: null,
  drafts: [],
  toggleConsent: () => set((state) => ({ consented: !state.consented })),
  setLanguage: (language) => set({ language }),
  setTranscript: (transcript) => set({ transcript, speech: null }),
  setHeard: ({ transcript, ...speech }) => set({ transcript, speech }),
  setDrafts: (drafts) => set({ drafts }),
  updateDraft: (index, draft) =>
    set((state) => ({ drafts: state.drafts.map((current, position) => (position === index ? draft : current)) })),
  removeDraft: (index) => set((state) => ({ drafts: state.drafts.filter((_, position) => position !== index) })),
  clearEntry: () => set({ transcript: '', speech: null, drafts: [] }),
}));
