import React, { useMemo, useState } from 'react';
import { Redirect } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ReceiptPreview from '@components/molecules/ReceiptPreview';
import DatePickerField from '@components/organisms/DatePickerField';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { receiptService } from '@/services/receiptService';
import { transactionService } from '@/services/transactionService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { formatCurrency, formatNumber } from '@/utils/formatters';
import { toReceiptPreview, toTransactionReceipt } from '@/utils/receipts';
import { parseAmount } from '@/utils/validators';

const shared = strings.receipts;
const copy = shared.review;

const retake = () => router.dismissTo(ROUTES.receipts.scan);
const cancel = () => {
  useReceiptScanStore.getState().clear();
  router.dismissTo(ROUTES.app.home);
};

/**
 * 05-04 · Review Receipt: the extracted fields, editable. While their total and date match a recorded
 * expense, confirming only attaches the receipt to it; once they don't, the receipt is reviewed as new.
 */
const ReceiptReviewScreen: React.FC = () => {
  const receipt = useReceiptScanStore((state) => state.receipt);
  const photo = useReceiptScanStore((state) => state.photo);
  const goBack = useGoBack(ROUTES.receipts.scan);
  const isMounted = useIsMounted();
  const today = transactionService.getToday();

  const [merchant, setMerchant] = useState(receipt?.merchant ?? '');
  const [total, setTotal] = useState(() => (receipt ? formatNumber(receipt.total) : ''));
  const [date, setDate] = useState(receipt?.date ?? today);
  const [submitted, setSubmitted] = useState(false);
  const [attaching, setAttaching] = useState(false);

  // The slip is the image as captured: corrections below never change it.
  const preview = useMemo(() => (photo?.receipt ? toReceiptPreview(photo.receipt) : null), [photo]);

  if (!receipt || !preview) return <Redirect href={ROUTES.receipts.scan} />;

  const amount = parseAmount(total);
  const invalid = { merchant: !merchant.trim(), total: amount === null };
  const match = amount === null ? undefined : receiptService.findMatch({ total: amount, date });
  const account = transactionService.getAccounts().find(({ id }) => id === match?.accountId);
  const reviewed = { ...receipt, merchant: merchant.trim(), total: amount ?? receipt.total, date };

  /** Keeps the corrections for the next screen; `false` while a field is invalid. */
  const keepReviewed = () => {
    setSubmitted(true);
    if (invalid.merchant || invalid.total) return false;
    useReceiptScanStore.getState().setReceipt(reviewed);
    return true;
  };

  const confirm = async () => {
    if (!keepReviewed() || !match) return;
    setAttaching(true);
    try {
      await receiptService.attachToTransaction(match.id, toTransactionReceipt(reviewed));
      router.replace({ pathname: ROUTES.receipts.attached, params: { id: match.id } });
    } catch {
      // The reviewed details stay in the store; the failure screen retries the attachment only.
      router.replace({ pathname: ROUTES.receipts.attachFailed, params: { id: match.id } });
    } finally {
      if (isMounted()) setAttaching(false);
    }
  };

  const reviewAsNew = () => {
    if (keepReviewed()) router.replace(ROUTES.receipts.reviewNew);
  };

  const showsNoMatch = !invalid.total && !match;

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          {showsNoMatch ? (
            <Button title={copy.reviewNew} onPress={reviewAsNew} />
          ) : (
            <Button title={copy.confirm} loading={attaching} onPress={confirm} />
          )}
          <Button title={shared.cancel} variant="outline" disabled={attaching} onPress={cancel} />
          <Button title={copy.retake} variant="outline" disabled={attaching} onPress={retake} />
        </>
      }
    >
      <ReceiptPreview {...preview} />

      <FeedbackBanner icon="scan-text" title={copy.ocrTitle} message={copy.ocrMessage} />

      <Input
        label={copy.merchant}
        value={merchant}
        onChangeText={setMerchant}
        hasError={submitted && invalid.merchant}
        errorMessage={copy.merchantError}
      />
      <Input
        label={copy.total}
        value={total}
        onChangeText={setTotal}
        keyboardType="decimal-pad"
        hasError={submitted && invalid.total}
        errorMessage={copy.totalError}
      />
      <DatePickerField label={copy.date} value={date} onChange={setDate} today={today} max={today} />

      {match ? (
        <>
          <SelectField label={copy.category} value={strings.categories[match.category]} />
          <SelectField label={shared.account} value={account?.label ?? strings.transactions.details.noAccount} />
          <FeedbackBanner
            tone="warning"
            icon="link"
            title={copy.matchTitle}
            message={copy.matchMessage(formatCurrency(Math.abs(match.amount)), match.title)}
          />
        </>
      ) : null}
      {showsNoMatch ? <FeedbackBanner tone="warning" title={copy.noMatchTitle} message={copy.noMatchMessage} /> : null}

      <AppText variant="body12" color={colors.text.secondary}>
        {copy.footnote}
      </AppText>
    </ScreenLayout>
  );
};

export default ReceiptReviewScreen;
