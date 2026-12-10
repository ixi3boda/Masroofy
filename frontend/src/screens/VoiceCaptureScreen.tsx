import React, { memo, useCallback, useEffect, useRef, useState } from 'react';
import { Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import PageIntro from '@components/molecules/PageIntro';
import VoiceCaptureCard from '@components/organisms/VoiceCaptureCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useElapsedSeconds } from '@/hooks/useElapsedSeconds';
import { ROUTES } from '@/navigation/routes';
import { automaticRouter } from '@/navigation/router';
import { VoiceRecording, VoiceRecordingUpdate } from '@/services/types';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { VoiceHeard } from '@/types/voice';
import { getErrorMessage } from '@/utils/errors';
import { formatDuration } from '@/utils/formatters';

const copy = strings.voice.capture;

/**
 * Interprets the words heard, or explains that none were (or why recording failed). Replace, so back skips the
 * recording. Unguarded: the recording can end by itself (silence, a refused permission) right after a tap.
 */
const finish = (heard: VoiceHeard) => {
  useVoiceEntryStore.getState().setHeard(heard);
  automaticRouter.replace(heard.transcript ? ROUTES.voice.processing : ROUTES.voice.error);
};
const fail = (error: unknown) =>
  automaticRouter.replace({ pathname: ROUTES.voice.error, params: { reason: getErrorMessage(error) } });

/**
 * The live part of the screen: it starts recording when shown and cancels it when left. The timer and the words
 * re-render this card only, not the screen around it. `stopRef` is how the screen's Review button stops it.
 */
const RecordingPanel: React.FC<{ stopRef: React.RefObject<(() => void) | null> }> = memo(({ stopRef }) => {
  const seconds = useElapsedSeconds();
  const [{ transcript, levels }, setHeard] = useState<VoiceRecordingUpdate>({ transcript: '', levels: [] });

  useEffect(() => {
    let active = true;
    let recording: VoiceRecording | null = null;
    voiceService
      .record(useVoiceEntryStore.getState().language, (update) => active && setHeard(update))
      .then((started) => {
        recording = started;
        if (active) stopRef.current = started.stop;
        else started.cancel();
        return started.finished;
      })
      .then(
        (heard) => active && finish(heard),
        (error) => active && fail(error),
      );
    return () => {
      active = false;
      stopRef.current = null;
      recording?.cancel();
    };
  }, [stopRef]);

  const stop = useCallback(() => stopRef.current?.(), [stopRef]);

  return (
    <VoiceCaptureCard
      recording
      onToggleRecording={stop}
      status={copy.status(formatDuration(seconds))}
      levels={levels}
      transcript={transcript ? `“${transcript}”` : copy.listening}
      caption={copy.caption}
    />
  );
});
RecordingPanel.displayName = 'RecordingPanel';

/**
 * 06-02 · Voice Entry, recording: a live waveform and transcript; tap the microphone or Review to stop.
 * Where the app cannot record (Expo Go, or no speech recognizer), it opens the words instead.
 */
const VoiceCaptureScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.voice.entry);
  const stopRef = useRef<(() => void) | null>(null);
  const stop = useCallback(() => stopRef.current?.(), []);
  const clearEntry = useVoiceEntryStore((state) => state.clearEntry);

  const cancel = useCallback(() => {
    clearEntry();
    goBack();
  }, [clearEntry, goBack]);

  if (!voiceService.canRecord()) return <Redirect href={ROUTES.voice.entry} />;

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={
        <>
          <Button title={copy.review} onPress={stop} />
          <Button title={copy.cancel} variant="outline" onPress={cancel} />
        </>
      }
    >
      <PageIntro heading={copy.heading} description={copy.description} size="page" />
      <RecordingPanel stopRef={stopRef} />
      <FeedbackBanner icon="shield-check" title={copy.privacyTitle} message={copy.privacyMessage} />
    </ScreenLayout>
  );
};

export default VoiceCaptureScreen;
