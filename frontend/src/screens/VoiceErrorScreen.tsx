import React, { useCallback } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';

const copy = strings.voice.error;

const retry = () => router.replace(ROUTES.voice.capture);
const typeManually = () => router.replace(ROUTES.transactions.add);

/** 06-07 · Voice Entry, no speech: nothing clear was heard, so nothing is guessed or saved. */
const VoiceErrorScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.voice.entry);

  const cancel = useCallback(() => {
    useVoiceEntryStore.getState().clearEntry();
    goBack();
  }, [goBack]);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={
        <>
          <Button title={copy.retry} onPress={retry} />
          <Button title={copy.typeManually} variant="outline" onPress={typeManually} />
          <Button title={copy.cancel} variant="outline" onPress={cancel} />
        </>
      }
    >
      <Chip label={isMockSource('voice') ? copy.previewChip : copy.chip} />

      <StateSummary icon="mic-off" tone="error" heading={copy.heading} description={copy.description} />

      <DividedCard title={copy.tryTitle}>
        <AppText variant="body14" color={colors.text.secondary}>
          {copy.tryMessage}
        </AppText>
        <AppText variant="body14" color={colors.text.secondary}>
          {copy.manualMessage}
        </AppText>
      </DividedCard>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default VoiceErrorScreen;
