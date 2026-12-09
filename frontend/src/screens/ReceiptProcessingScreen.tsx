import React, { useEffect, useMemo } from 'react';
import { Href, Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import ReceiptPhotoPreview from '@components/organisms/ReceiptPhotoPreview';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { NAVIGATION_COOLDOWN_MS, router } from '@/navigation/router';
import { receiptService } from '@/services/receiptService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { ScannedReceipt } from '@/types/receipt';
import { toReceiptPreview } from '@/utils/receipts';

const shared = strings.receipts;
const copy = shared.processing;

/** Long enough that the hand-off is never dropped by the double-tap guard of the tap that opened this screen. */
const MINIMUM_SHOWN_MS = NAVIGATION_COOLDOWN_MS + 100;

/** The review a read receipt needs: attach to the expense it matches, or check it as a new one. */
const reviewFor = (receipt: ScannedReceipt | null): Href => {
  if (!receipt) return ROUTES.receipts.unreadable;
  return receiptService.findMatch(receipt) ? ROUTES.receipts.review : ROUTES.receipts.reviewNew;
};

/**
 * 05-03 · Reading Receipt: reads the captured or picked image, then replaces itself with the
 * review that fits it (05-04 match, 05-06 new) or the unreadable state (05-08). Back = Cancel.
 */
const ReceiptProcessingScreen: React.FC = () => {
  const photo = useReceiptScanStore((state) => state.photo);
  const cancel = useGoBack(ROUTES.receipts.scan);

  useEffect(() => {
    if (!photo) return undefined;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const minimumShown = new Promise((resolve) => {
      timer = setTimeout(resolve, MINIMUM_SHOWN_MS);
    });
    const reading = receiptService.readReceipt(photo.id).catch(() => null);
    Promise.all([reading, minimumShown]).then(([receipt]) => {
      if (!active) return;
      if (receipt) useReceiptScanStore.getState().setReceipt(receipt);
      router.replace(reviewFor(receipt));
    });
    // Leaving the screen (Cancel / back) stops the hand-off.
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [photo]);

  const preview = useMemo(() => (photo?.receipt ? toReceiptPreview(photo.receipt) : undefined), [photo]);

  if (!photo) return <Redirect href={ROUTES.receipts.scan} />;

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={<Button title={shared.cancel} variant="outline" onPress={cancel} />}
    >
      {isMockSource('receipts') ? <Chip label={copy.previewChip} /> : null}

      <StateSummary icon="scan-text" heading={copy.heading} description={copy.description} />

      <ReceiptPhotoPreview
        receipt={preview}
        unreadableTitle={shared.blurry.title}
        unreadableMessage={shared.blurry.message}
      />

      <DividedCard footnote={copy.footnote}>
        {copy.steps.map((step) => (
          <ListRow key={step.label} title={step.label} trailing={step.status} />
        ))}
      </DividedCard>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default ReceiptProcessingScreen;
