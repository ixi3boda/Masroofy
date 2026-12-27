import React, { useCallback, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import SegmentedControl, { SegmentOption } from '@components/atoms/SegmentedControl';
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
import { VoiceLanguage } from '@/types/voice';

const copy = strings.voice.entry;

const LANGUAGE_OPTIONS: SegmentOption<VoiceLanguage>[] = (['ar', 'en'] as const).map((value) => ({
  value,
  label: copy.languages[value],
}));

const typeManually = () => router.replace(ROUTES.transactions.add);

/** Typed or dictated words, where the app cannot record (Expo Go, or no speech recognizer on the phone). */
const TypedEntry: React.FC<{ goBack: () => void }> = ({ goBack }) => {
  // "Edit my words" / "Try again" come back here with the words still to correct.
  const [words, setWords] = useState(() => useVoiceEntryStore.getState().transcript);
  const [wordsMissing, setWordsMissing] = useState(false);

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
    </ScreenLayout>
  );
};

/** Recording, after consent: the microphone opens the recording screen. */
const RecordEntry: React.FC<{ goBack: () => void }> = ({ goBack }) => {
  const consented = useVoiceEntryStore((state) => state.consented);
  const toggleConsent = useVoiceEntryStore((state) => state.toggleConsent);
  const language = useVoiceEntryStore((state) => state.language);
  const setLanguage = useVoiceEntryStore((state) => state.setLanguage);
  const [consentMissing, setConsentMissing] = useState(false);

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

      <AppText variant="label12" color={colors.text.secondary}>
        {copy.language}
      </AppText>
      <SegmentedControl options={LANGUAGE_OPTIONS} value={language} onChange={setLanguage} scrollable />

      {consented ? null : <FeedbackBanner title={copy.permissionTitle} message={copy.permissionMessage} />}

      <OptionCard
        kind="checkbox"
        title={copy.consentTitle}
        description={consented ? copy.consentGiven : copy.consentIdle}
        selected={consented}
        onPress={onToggleConsent}
      />
      {consentMissing ? <FeedbackBanner tone="error" title={copy.consentRequired} /> : null}

      {isMockSource('voice') ? (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.previewNote}
        </AppText>
      ) : null}
    </ScreenLayout>
  );
};

/**
 * 06-01 · Voice Entry. Where the app can record (the mock, or a development build with the phone's speech
 * recognizer), recording starts after consent; elsewhere the words are typed or dictated with the keyboard.
 * Arabic, English and a mix of both are understood.
 */
const VoiceEntryScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  return voiceService.canRecord() ? <RecordEntry goBack={goBack} /> : <TypedEntry goBack={goBack} />;
};

export default VoiceEntryScreen;
