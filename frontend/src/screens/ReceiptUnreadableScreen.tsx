import React from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';

const copy = strings.receipts.unreadable;

const retake = () => router.dismissTo(ROUTES.receipts.scan);
const uploadAnother = () => router.dismissTo(ROUTES.receipts.upload);
const enterManually = () => {
  useReceiptScanStore.getState().clear();
  router.replace(ROUTES.transactions.add);
};

/** 05-08 · Couldn't Read Receipt: nothing reliable was read, so nothing is guessed or saved. */
const ReceiptUnreadableScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.receipts.scan);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.retake} onPress={retake} />
          <Button title={copy.upload} variant="outline" onPress={uploadAnother} />
          <Button title={copy.manual} variant="outline" onPress={enterManually} />
        </>
      }
    >
      <StateSummary icon="file-warning" tone="error" heading={copy.heading} description={copy.description} />

      <DividedCard title={copy.tipsTitle}>
        {copy.tips.map((tip) => (
          <AppText key={tip} variant="body14" color={colors.text.secondary}>
            {tip}
          </AppText>
        ))}
      </DividedCard>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default ReceiptUnreadableScreen;
