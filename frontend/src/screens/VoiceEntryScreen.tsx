import React, { useCallback, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionCard from '@components/molecules/OptionCard';
import PageIntro from '@components/molecules/PageIntro';
import VoiceCaptureCard from '@components/organisms/VoiceCaptureCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { VOICE_TEXT_MAX_LENGTH } from '@/constants/app';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';

const copy = strings.voice.entry;

const typeManually = () => router.replace(ROUTES.transactions.add);

/**
 * 06-01 · Voice Entry. The words can be typed, or dictated with the keyboard's microphone; where the app can
 * record (the mock), recording starts after consent. Arabic, English and a mix of both are understood.
 */
const VoiceEntryScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const canRecord = voiceService.canRecord();
  const consented = useVoiceEntryStore((state) => state.consented);
  const toggleConsent = useVoiceEntryStore((state) => state.toggleConsent);
  const [consentMissing, setConsentMissing] = useState(false);
  // "Edit my words" / "Try again" come back here with the words still to correct.
  const [words, setWords] = useState(() => useVoiceEntryStore.getState().transcript);
  const [wordsMissing, setWordsMissing] = useState(false);

  const onToggleConsent = useCallback(() => {
    toggleConsent();
    setConsentMissing(false);
  }, [toggleConsent]);

  // Reads consent at tap time, so the handler (and the memoized capture card) never changes.
  const start = useCallback(() => {
    const entry = useVoiceEntryStore.getState();
    if (!entry.consented) {
      setConsentMissing(true);
      return;
    }
    entry.clearEntry();
    router.push(ROUTES.voice.capture);
  }, []);

  const changeWords = useCallback((text: string) => {
    setWords(text);
    setWordsMissing(false);
  }, []);

  const read = () => {
    const text = words.trim();
    if (!text) {
      setWordsMissing(true);
      return;
    }
    const entry = useVoiceEntryStore.getState();
    entry.clearEntry();
    entry.setTranscript(text);
    router.push(ROUTES.voice.processing);
  };

  const wordsField = (
    <Input
      label={copy.typedLabel}
      placeholder={copy.example(voiceService.getExample())}
      value={words}
      onChangeText={changeWords}
      multiline
      maxLength={VOICE_TEXT_MAX_LENGTH}
      hint={copy.typedHint}
      hasError={wordsMissing}
      errorMessage={wordsMissing ? copy.typedRequired : undefined}
    />
  );

  if (!canRecord) {
    return (
      <ScreenLayout
        title={copy.title}
        onBack={goBack}
        footer={
          <>
            <Button title={copy.read} onPress={read} />
            <Button title={copy.useForm} variant="outline" onPress={typeManually} />
            <Button title={copy.cancel} variant="outline" onPress={goBack} />
          </>
        }
      >
        <PageIntro heading={copy.typedHeading} description={copy.typedDescription} />
        {wordsField}
      </ScreenLayout>
    );
  }

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.start} onPress={start} />
          <Button title={copy.typeManually} variant="outline" onPress={typeManually} />
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      <PageIntro heading={copy.heading} description={copy.description} />

      <VoiceCaptureCard
        recording={false}
        onToggleRecording={start}
        title={copy.idleTitle}
        status={copy.idleStatus}
        caption={copy.example(voiceService.getExample())}
      />

      {consented ? null : <FeedbackBanner title={copy.permissionTitle} message={copy.permissionMessage} />}

      <OptionCard
        kind="checkbox"
        title={copy.consentTitle}
        description={consented ? copy.consentGiven : copy.consentIdle}
        selected={consented}
        onPress={onToggleConsent}
      />
      {consentMissing ? <FeedbackBanner tone="error" title={copy.consentRequired} /> : null}

      {wordsField}
      <Button title={copy.read} variant="outline" onPress={read} />

      {isMockSource('voice') ? (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.previewNote}
        </AppText>
      ) : null}
    </ScreenLayout>
  );
};

export default VoiceEntryScreen;
