import { create } from 'zustand';
import type { ComingSoonFeature } from '@/config/features';

interface ComingSoonState {
  /** The feature the sheet is about; `null` while it is closed. */
  feature: ComingSoonFeature | null;
  show: (feature: ComingSoonFeature) => void;
  hide: () => void;
}

/** The one "coming soon" sheet of the app, opened from any screen. */
export const useComingSoonStore = create<ComingSoonState>((set) => ({
  feature: null,
  show: (feature) => set({ feature }),
  hide: () => set({ feature: null }),
}));
