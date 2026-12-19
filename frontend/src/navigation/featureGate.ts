import { ComingSoonFeature, isFeatureReady } from '@/config/features';
import { useComingSoonStore } from '@/store/comingSoonStore';

/** Runs `open` when `feature` is ready, else shows the "coming soon" sheet for it. */
export const openFeature = (feature: ComingSoonFeature, open?: () => void): void => {
  if (open && isFeatureReady(feature)) open();
  else useComingSoonStore.getState().show(feature);
};

/** `openFeature` as a press handler. */
export const featureHandler =
  (feature: ComingSoonFeature, open?: () => void) =>
  (): void =>
    openFeature(feature, open);
