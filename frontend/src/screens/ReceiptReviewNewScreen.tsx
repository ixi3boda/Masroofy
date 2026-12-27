import React, { useCallback, useMemo, useState } from 'react';
import { Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionCard from '@components/molecules/OptionCard';
import PageIntro from '@components/molecules/PageIntro';
import DatePickerField from '@components/organisms/DatePickerField';
import OptionList, { OptionListItem } from '@components/organisms/OptionList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORIES, CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { receiptService } from '@/services/receiptService';
import { transactionService } from '@/services/transactionService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { TransactionCategory } from '@/types/transaction';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatDate, formatNumber } from '@/utils/formatters';
import { toTransactionReceipt } from '@/utils/receipts';
import { parseTransactionDraft } from '@/utils/transactions';
import { parseAmount } from '@/utils/validators';

const shared = strings.receipts;
const review = shared.review;
const copy = shared.reviewNew;

const CATEGORY_OPTIONS: OptionListItem<TransactionCategory>[] = CATEGORIES.expense.map((category) => ({
  value: category,
  title: strings.categories[category],
  icon: CATEGORY_ICONS[category],
}));

type Picker = 'category' | 'account';

const retake = () => router.dismissTo(ROUTES.receipts.scan);
const cancel = () => {
  useReceiptScanStore.getState().clear();
  router.dismissTo(ROUTES.app.home);
};

/**
 * 05-06 · Review New Receipt: no recorded expense matches, so every field is checked and the category
 * and account are chosen before it is saved as a new expense with the receipt kept as its evidence.
 */
const ReceiptReviewNewScreen: React.FC = () => {
  const receipt = useReceiptScanStore((state) => state.receipt);
  const goBack = useGoBack(ROUTES.receipts.scan);
  const isMounted = useIsMounted();
  const today = transactionService.getToday();
  const accounts = transactionService.getAccounts();

  const [merchant, setMerchant] = useState(receipt?.merchant ?? '');
  const [total, setTotal] = useState(() => (receipt ? formatNumber(receipt.total) : ''));
  const [date, setDate] = useState<string | null>(receipt?.date ?? null);
  const [category, setCategory] = useState<TransactionCategory | null>(null);
  const [accountId, setAccountId] = useState<string | null>(null);
  const [checked, setChecked] = useState(false);
  const [openPicker, setOpenPicker] = useState<Picker | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Stable handlers and options: typing in a field re-renders that field, not the pickers and the check.
  const accountOptions = useMemo(() => accounts.map(({ id, label }) => ({ value: id, title: label })), [accounts]);
  const toggleCategoryPicker = useCallback(
    () => setOpenPicker((current) => (current === 'category' ? null : 'category')),
    [],
  );
  const toggleAccountPicker = useCallback(
    () => setOpenPicker((current) => (current === 'account' ? null : 'account')),
    [],
  );
  const chooseCategory = useCallback((value: TransactionCategory) => {
    setCategory(value);
    setOpenPicker(null);
  }, []);
  const chooseAccount = useCallback((value: string) => {
    setAccountId(value);
    setOpenPicker(null);
  }, []);
  const toggleChecked = useCallback(() => setChecked((value) => !value), []);

  if (!receipt) return <Redirect href={ROUTES.receipts.scan} />;

  const parsed = parseTransactionDraft(
    { amount: total, title: merchant, category, date: date ? formatDate(date) : '', accountId, note: '' },
    'expense',
    true,
    today,
  );
  const errors = submitted && 'errors' in parsed ? parsed.errors : {};
  const amount = parseAmount(total);
  const match = amount !== null && date ? receiptService.findMatch({ total: amount, date }) : undefined;
  const account = accounts.find(({ id }) => id === accountId);

  const evidence = () => toTransactionReceipt({ ...receipt, merchant: merchant.trim(), total: amount ?? 0, date: date ?? '' });

  const attachInstead = () => {
    useReceiptScanStore.getState().setReceipt({ ...receipt, ...evidence() });
    router.replace(ROUTES.receipts.review);
  };

  const save = async () => {
    setSubmitted(true);
    if (!('input' in parsed) || !checked) return;
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await receiptService.saveAsExpense(parsed.input, evidence());
      useReceiptScanStore.getState().clear();
      router.replace({ pathname: ROUTES.receipts.saved, params: { id: saved.id } });
    } catch (error) {
      // The form stays as it is for another try.
      if (isMounted()) setSaveError(getErrorMessage(error));
    } finally {
      if (isMounted()) setSaving(false);
    }
  };

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.save} loading={saving} onPress={save} />
          <Button title={copy.retake} variant="outline" disabled={saving} onPress={retake} />
          <Button title={shared.cancel} variant="outline" disabled={saving} onPress={cancel} />
        </>
      }
    >
      <Chip label={copy.chip} tone="warning" />
      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />

      <Card>
        <PageIntro heading={copy.cardTitle} description={copy.cardSubtitle} />
        <Input
          label={copy.required(review.merchant)}
          placeholder={copy.merchantPlaceholder}
          value={merchant}
          onChangeText={setMerchant}
          hasError={!!errors.title}
          errorMessage={errors.title}
        />
        <Input
          label={copy.required(review.total)}
          placeholder={copy.totalPlaceholder}
          value={total}
          onChangeText={setTotal}
          keyboardType="decimal-pad"
          hasError={!!errors.amount}
          errorMessage={errors.amount}
        />
        <DatePickerField
          label={copy.required(review.date)}
          placeholder={copy.datePlaceholder}
          value={date}
          onChange={setDate}
          today={today}
          max={today}
          hasError={!!errors.date}
          errorMessage={errors.date}
        />
      </Card>

      <SelectField
        label={copy.required(review.category)}
        value={category ? strings.categories[category] : undefined}
        placeholder={copy.categoryPlaceholder}
        onPress={toggleCategoryPicker}
        hasError={!!errors.category}
        errorMessage={errors.category}
      />
      {openPicker === 'category' ? (
        <OptionList options={CATEGORY_OPTIONS} value={category} onChange={chooseCategory} />
      ) : null}

      <SelectField
        label={copy.required(shared.account)}
        value={account?.label}
        placeholder={copy.accountPlaceholder}
        onPress={toggleAccountPicker}
        hasError={!!errors.accountId}
        errorMessage={errors.accountId}
      />
      {openPicker === 'account' ? (
        <OptionList options={accountOptions} value={accountId} onChange={chooseAccount} />
      ) : null}

      <OptionCard
        kind="checkbox"
        title={copy.checkTitle}
        description={copy.checkDescription}
        selected={checked}
        onPress={toggleChecked}
      />
      {submitted && !checked ? <FeedbackBanner tone="error" title={copy.checkRequired} /> : null}

      {match ? (
        <>
          <FeedbackBanner
            tone="warning"
            icon="copy-check"
            title={copy.matchTitle(match.title)}
            message={copy.matchMessage(formatCurrency(Math.abs(match.amount)), formatDate(match.date))}
          />
          <Button title={copy.attachInstead} variant="outline" onPress={attachInstead} />
        </>
      ) : (
        <FeedbackBanner tone="warning" title={copy.existingTitle} message={copy.existingMessage} />
      )}

      {saveError ? <FeedbackBanner tone="error" title={copy.saveFailed} message={saveError} /> : null}
    </ScreenLayout>
  );
};

export default ReceiptReviewNewScreen;
