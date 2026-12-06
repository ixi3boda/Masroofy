import { create } from 'zustand';
import { VoiceDraft } from '@/types/voice';

interface VoiceEntryState {
  consented: boolean;
  /** The words of the last recording, as heard or as corrected on the review. */
  transcript: string;
  /** One review form per transaction heard, in the order they were said; empty until interpreted. */
  drafts: VoiceDraft[];
  toggleConsent: () => void;
  setTranscript: (transcript: string) => void;
  setDrafts: (drafts: VoiceDraft[]) => void;
  updateDraft: (index: number, draft: VoiceDraft) => void;
  removeDraft: (index: number) => void;
  /** Clears the recording and its review; keeps the consent for the next one. */
  clearEntry: () => void;
}

/** The voice entry in progress, from the consent screen to its confirmation. */
export const useVoiceEntryStore = create<VoiceEntryState>((set) => ({
  consented: false,
  transcript: '',
  drafts: [],
  toggleConsent: () => set((state) => ({ consented: !state.consented })),
  setTranscript: (transcript) => set({ transcript }),
  setDrafts: (drafts) => set({ drafts }),
  updateDraft: (index, draft) =>
    set((state) => ({ drafts: state.drafts.map((current, position) => (position === index ? draft : current)) })),
  removeDraft: (index) => set((state) => ({ drafts: state.drafts.filter((_, position) => position !== index) })),
  clearEntry: () => set({ transcript: '', drafts: [] }),
}));
