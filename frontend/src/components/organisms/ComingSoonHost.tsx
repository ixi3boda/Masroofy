import React, { useState } from 'react';
import { COMING_SOON_ICONS, ComingSoonFeature } from '@/config/features';
import { useComingSoonStore } from '@/store/comingSoonStore';
import { strings } from '@/strings';
import ComingSoonSheet from './ComingSoonSheet';

/** Renders the app's one "coming soon" sheet for whatever `openFeature` asked for. Mounted once, in the app layout. */
const ComingSoonHost: React.FC = () => {
  const feature = useComingSoonStore((state) => state.feature);
  const hide = useComingSoonStore((state) => state.hide);
  // The last feature shown stays on the sheet while it slides out.
  const [shown, setShown] = useState<ComingSoonFeature | null>(feature);
  if (feature && feature !== shown) setShown(feature);

  if (!shown) return null;
  const { title, message, highlights, tip } = strings.comingSoon.features[shown];
  return (
    <ComingSoonSheet
      visible={feature !== null}
      icon={COMING_SOON_ICONS[shown]}
      title={title}
      message={message}
      highlights={highlights}
      tip={tip}
      onDismiss={hide}
    />
  );
};

export default ComingSoonHost;
