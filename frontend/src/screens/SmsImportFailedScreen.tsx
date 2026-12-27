import React, { useCallback, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { smsService } from '@/services/smsService';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';

const copy = strings.sms.importFailed;

/**
 * 04-10 · Empty or failed import: nothing was read, so the user pastes the message again.
 * It takes the import form's place in the stack, so back and Cancel both return to Bank Messages.
 */
const SmsImportFailedScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.sms.messages);
  const [text, setText] = useState('');
  const [unreadable, setUnreadable] = useState(false);
  const [loading, setLoading] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);

  const changeText = useCallback((value: string) => {
    setText(value);
    setUnreadable(false);
    setImportError(null);
  }, []);
  const pasteShared = useCallback(() => changeText(smsService.getSharedText()), [changeText]);

  const submit = async () => {
    setLoading(true);
    setImportError(null);
    try {
      const message = await smsService.importMessage(text);
      if (message) {
        router.replace({ pathname: ROUTES.sms.processing, params: { id: message.id } });
      } else {
        setUnreadable(true);
      }
    } catch (error) {
      setImportError(getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  };

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.submit} loading={loading} onPress={submit} />
          <Button title={copy.share} variant="outline" onPress={pasteShared} />
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      <StateSummary tone="error" icon="message-warning" heading={copy.heading} description={copy.description} />

      <DividedCard title={copy.tryHeading}>
        <AppText variant="body14" color={colors.text.secondary}>
          {copy.tryMessage}
        </AppText>
        <Input
          label={copy.fieldLabel}
          placeholder={copy.fieldPlaceholder}
          hint={copy.fieldHint}
          hasError={unreadable}
          errorMessage={copy.fieldError}
          value={text}
          onChangeText={changeText}
          multiline
        />
      </DividedCard>

      {importError ? (
        <FeedbackBanner tone="error" title={strings.sms.import.failedTitle} message={importError} />
      ) : null}

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default SmsImportFailedScreen;
