import React, { memo } from 'react';
import Card from '@components/atoms/Card';
import ReceiptPreview, { ReceiptPreviewProps } from '@components/molecules/ReceiptPreview';
import StateSummary from '@components/molecules/StateSummary';

export interface ReceiptPhotoPreviewProps {
  /** The receipt the image shows; omit when its text can't be read. */
  receipt?: ReceiptPreviewProps;
  /** Shown instead of the slip for an unreadable image, e.g. "Text out of focus". */
  unreadableTitle: string;
  unreadableMessage: string;
}

/** A picked or captured receipt image: its paper slip, or a note when the image is too blurry to read. */
const ReceiptPhotoPreview: React.FC<ReceiptPhotoPreviewProps> = ({ receipt, unreadableTitle, unreadableMessage }) =>
  receipt ? (
    <ReceiptPreview {...receipt} />
  ) : (
    <Card>
      <StateSummary size="compact" icon="file-warning" heading={unreadableTitle} description={unreadableMessage} />
    </Card>
  );

export default memo(ReceiptPhotoPreview);
