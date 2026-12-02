import React, { useEffect } from 'react';
import { Redirect } from 'expo-router';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { toVoiceDraft } from '@/utils/voice';

const copy = strings.voice.processing;

/**
 * 06-03 · Interpreting Voice: reads amount, merchant, category and date from the words, then
 * replaces itself with the review (or the "couldn't make that out" screen). Back = Cancel.
 */
const VoiceProcessingScreen: React.FC = () => {
  const transcript = useVoiceEntryStore((state) => state.transcript);
  const language = useVoiceEntryStore((state) => state.language);
  const cancel = useGoBack(ROUTES.voice.entry);

  useEffect(() => {
    if (!transcript) return undefined;
    let active = true;
    voiceService
      .interpret(transcript)
      .then((interpretation) => {
        if (!active) return;
        if (interpretation) {
          useVoiceEntryStore.getState().setDraft(toVoiceDraft(interpretation));
          router.replace(ROUTES.voice.review);
        } else {
          router.replace(ROUTES.voice.error);
        }
      })
      .catch(() => {
        if (active) router.replace(ROUTES.voice.error);
      });
    // Leaving the screen (Cancel / back) stops the hand-off to the review.
    return () => {
      active = false;
    };
  }, [transcript]);

  if (!transcript) return <Redirect href={ROUTES.voice.entry} />;

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={<Button title={copy.cancel} variant="outline" onPress={cancel} />}
    >
      {isMockSource('voice') ? <Chip label={copy.previewChip} /> : null}

      <StateSummary icon="audio-lines" heading={copy.heading} description={copy.description} />

      <DividedCard title={copy.transcriptTitle(strings.voice.languages[language])}>
        <AppText variant="subheading14">{transcript}</AppText>
        <DetailList details={copy.steps} />
      </DividedCard>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default VoiceProcessingScreen;
