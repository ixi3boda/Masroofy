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
import { automaticRouter } from '@/navigation/router';
import { transactionService } from '@/services/transactionService';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';
import { toVoiceDraft } from '@/utils/voice';

const copy = strings.voice.processing;

/**
 * 06-03 · Interpreting Voice: reads every transaction said (type, amount, merchant, category and date)
 * from the words, then replaces itself with the review, the list of several, or the "couldn't make
 * that out" screen (with the reason when the words could not be read at all). Back = Cancel.
 * The user's transactions load alongside, so the review can tell one already recorded.
 */
const VoiceProcessingScreen: React.FC = () => {
  const transcript = useVoiceEntryStore((state) => state.transcript);
  const cancel = useGoBack(ROUTES.voice.entry);
  const recorded = voiceService.canRecord();

  useEffect(() => {
    if (!transcript) return undefined;
    let active = true;
    // Without the list the review simply can't spot a duplicate, so a failed load doesn't stop the entry.
    const listLoaded = transactionService.loadTransactions().catch(() => undefined);
    // The hand-off is not a tap: a fast answer, right after Read, must not be dropped by the double-tap guard.
    const { speech } = useVoiceEntryStore.getState();
    Promise.all([voiceService.interpret(transcript, speech ?? undefined), listLoaded])
      .then(([interpretations]) => {
        if (!active) return;
        if (!interpretations.length) {
          automaticRouter.replace(ROUTES.voice.error);
          return;
        }
        useVoiceEntryStore.getState().setDrafts(interpretations.map(toVoiceDraft));
        // Several transactions in one recording are listed first (06-08); a single one opens its review.
        automaticRouter.replace(interpretations.length > 1 ? ROUTES.voice.reviewAll : ROUTES.voice.review);
      })
      .catch((error) => {
        if (active) automaticRouter.replace({ pathname: ROUTES.voice.error, params: { reason: getErrorMessage(error) } });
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

      <StateSummary
        icon="audio-lines"
        heading={copy.heading}
        description={recorded ? copy.description : copy.typedDescription}
      />

      <DividedCard title={copy.transcriptTitle}>
        <AppText variant="subheading14">{transcript}</AppText>
        <DetailList details={recorded ? copy.steps : copy.typedSteps} />
      </DividedCard>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default VoiceProcessingScreen;
