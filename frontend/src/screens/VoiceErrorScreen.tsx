import React, { useCallback } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useLocalSearchParams } from 'expo-router';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { restartVoiceEntry } from '@/navigation/voice';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';

const copy = strings.voice.error;

const typeManually = () => router.replace(ROUTES.transactions.add);

/**
 * 06-07 · Voice Entry, nothing to review: no clear speech was heard, the typed or dictated words held no amount,
 * or (`?reason=`) the words could not be read at all. Nothing is guessed or saved.
 */
const VoiceErrorScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.voice.entry);
  const { reason } = useLocalSearchParams<{ reason?: string }>();
  const recorded = voiceService.canRecord();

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
          <Button title={recorded ? copy.retry : copy.editWords} onPress={restartVoiceEntry} />
          <Button title={copy.typeManually} variant="outline" onPress={typeManually} />
          <Button title={copy.cancel} variant="outline" onPress={cancel} />
        </>
      }
    >
      <Chip label={recorded ? (isMockSource('voice') ? copy.previewChip : copy.chip) : copy.typedChip} />

      {recorded ? (
        <StateSummary icon="mic-off" tone="error" heading={copy.heading} description={reason ?? copy.description} />
      ) : (
        <StateSummary
          icon="search-x"
          tone="error"
          heading={reason ? copy.failedHeading : copy.typedHeading}
          description={reason ?? copy.typedDescription}
        />
      )}

      <DividedCard title={copy.tryTitle}>
        <AppText variant="body14" color={colors.text.secondary}>
          {recorded ? copy.tryMessage : copy.typedTryMessage}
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
