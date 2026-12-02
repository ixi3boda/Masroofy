import React, { memo, useCallback, useEffect } from 'react';
import Button from '@components/atoms/Button';
import SegmentedControl from '@components/atoms/SegmentedControl';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import PageIntro from '@components/molecules/PageIntro';
import VoiceCaptureCard from '@components/organisms/VoiceCaptureCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useElapsedSeconds } from '@/hooks/useElapsedSeconds';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { VoiceLanguage } from '@/types/voice';
import { formatDuration } from '@/utils/formatters';
import { VOICE_LANGUAGE_OPTIONS } from '@/utils/voice';

const copy = strings.voice.capture;

/** Stops recording: interprets what was heard, or explains that nothing was. Replace, so back skips the recording. */
const stopRecording = () =>
  router.replace(useVoiceEntryStore.getState().transcript ? ROUTES.voice.processing : ROUTES.voice.error);

interface RecordingPanelProps {
  language: VoiceLanguage;
}

/**
 * The live part of the screen. It ticks every second, so it lives in its own
 * component: the timer re-renders this card only, not the screen around it.
 */
const RecordingPanel: React.FC<RecordingPanelProps> = memo(({ language }) => {
  const seconds = useElapsedSeconds();
  const setTranscript = useVoiceEntryStore((state) => state.setTranscript);
  const { transcript, levels } = voiceService.listen(seconds, language);

  useEffect(() => {
    setTranscript(transcript);
  }, [setTranscript, transcript]);

  return (
    <VoiceCaptureCard
      recording
      onToggleRecording={stopRecording}
      status={copy.status(formatDuration(seconds))}
      levels={levels}
      transcript={transcript ? `“${transcript}”` : copy.listening}
      caption={copy.caption}
    />
  );
});
RecordingPanel.displayName = 'RecordingPanel';

/** 06-02 · Voice Entry, recording: a live waveform and transcript; tap the microphone or Review to stop. */
const VoiceCaptureScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.voice.entry);
  const language = useVoiceEntryStore((state) => state.language);
  const setLanguage = useVoiceEntryStore((state) => state.setLanguage);
  const clearEntry = useVoiceEntryStore((state) => state.clearEntry);

  const cancel = useCallback(() => {
    clearEntry();
    goBack();
  }, [clearEntry, goBack]);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={
        <>
          <Button title={copy.review} onPress={stopRecording} />
          <Button title={copy.cancel} variant="outline" onPress={cancel} />
        </>
      }
    >
      <PageIntro heading={copy.heading} description={copy.description} size="page" />
      <SegmentedControl options={VOICE_LANGUAGE_OPTIONS} value={language} onChange={setLanguage} scrollable />
      <RecordingPanel language={language} />
      <FeedbackBanner icon="shield-check" title={copy.privacyTitle} message={copy.privacyMessage} />
    </ScreenLayout>
  );
};

export default VoiceCaptureScreen;
