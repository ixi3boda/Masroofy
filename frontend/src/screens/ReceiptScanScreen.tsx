import React, { useCallback, useMemo, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ReceiptPreview from '@components/molecules/ReceiptPreview';
import CapturePanel, { CaptureControls } from '@components/organisms/CapturePanel';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { receiptService } from '@/services/receiptService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { toReceiptPreview } from '@/utils/receipts';

const copy = strings.receipts.scan;

const openUpload = () => router.push(ROUTES.receipts.upload);

const capture = () => {
  useReceiptScanStore.getState().startScan(receiptService.getCameraPhoto());
  router.push(ROUTES.receipts.processing);
};

/** 05-01 · Scan Receipt: the camera frame; the shutter captures the receipt and starts reading it. */
const ReceiptScanScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const [flashOn, setFlashOn] = useState(false);
  const isMock = isMockSource('receipts');

  const toggleFlash = useCallback(() => setFlashOn((on) => !on), []);
  const controls = useMemo<CaptureControls>(
    () => ({
      onCapture: capture,
      onToggleFlash: toggleFlash,
      flashLabel: flashOn ? copy.flashOn : strings.common.capture.flashOff,
    }),
    [flashOn, toggleFlash],
  );
  // The framed preview doesn't change with the flash, so toggling it redraws only the controls.
  const preview = useMemo(() => {
    const { receipt } = receiptService.getCameraPhoto();
    return receipt ? <ReceiptPreview {...toReceiptPreview(receipt, true)} /> : null;
  }, []);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={<Button title={strings.receipts.cancel} variant="outline" onPress={goBack} />}
    >
      <AppText variant="body14" color={colors.text.secondary} align="center">
        {copy.intro}
      </AppText>

      <CapturePanel caption={isMock ? copy.previewCaption : copy.caption} captionIcon="camera" controls={controls}>
        {preview}
      </CapturePanel>

      <Button title={copy.upload} variant="outline" onPress={openUpload} />

      <FeedbackBanner
        icon="shield-check"
        title={copy.permissionTitle}
        message={isMock ? `${copy.permissionMessage} ${copy.previewNote}` : copy.permissionMessage}
      />
    </ScreenLayout>
  );
};

export default ReceiptScanScreen;
