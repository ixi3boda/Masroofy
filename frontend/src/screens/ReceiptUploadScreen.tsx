import React, { useCallback, useMemo, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionCard from '@components/molecules/OptionCard';
import CapturePanel from '@components/organisms/CapturePanel';
import ReceiptPhotoPreview from '@components/organisms/ReceiptPhotoPreview';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { receiptService } from '@/services/receiptService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { formatCurrency, formatDate } from '@/utils/formatters';
import { toReceiptPreview } from '@/utils/receipts';

const shared = strings.receipts;
const copy = shared.upload;

/** The selected photo is the only choice shown; picking another goes through "Choose another photo". */
const keepSelection = () => undefined;

/** 05-02 · Choose Receipt: preview of the one photo picked; nothing else from the library is read. */
const ReceiptUploadScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.receipts.scan);
  const photos = receiptService.getPhotos();
  const [index, setIndex] = useState(0);
  const photo = photos[index];
  const isMock = isMockSource('receipts');

  const chooseAnother = useCallback(() => setIndex((current) => (current + 1) % photos.length), [photos.length]);
  const pickSelected = () => {
    useReceiptScanStore.getState().startScan(photo);
    router.push(ROUTES.receipts.processing);
  };

  const preview = useMemo(() => (photo.receipt ? toReceiptPreview(photo.receipt, true) : undefined), [photo]);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.use} onPress={pickSelected} />
          <Button title={copy.another} variant="outline" onPress={chooseAnother} />
          <Button title={shared.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      {isMock ? <Chip label={copy.previewChip} /> : null}
      <AppText variant="body14" color={colors.text.secondary}>
        {copy.intro}
      </AppText>

      <CapturePanel caption={copy.caption} footnote={copy.footnote}>
        <ReceiptPhotoPreview
          receipt={preview}
          unreadableTitle={shared.blurry.title}
          unreadableMessage={shared.blurry.message}
        />
      </CapturePanel>

      <OptionCard
        title={photo.label}
        description={
          photo.receipt
            ? copy.selectedSummary(formatDate(photo.receipt.date), formatCurrency(photo.receipt.total))
            : copy.blurrySummary
        }
        selected
        onPress={keepSelection}
      />

      <FeedbackBanner
        title={copy.bannerTitle}
        message={isMock ? `${copy.bannerMessage} ${copy.previewNote}` : copy.bannerMessage}
      />
    </ScreenLayout>
  );
};

export default ReceiptUploadScreen;
