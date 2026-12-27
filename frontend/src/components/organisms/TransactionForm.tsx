import React, { memo, useCallback, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { spacing } from '@theme/index';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import { TRANSACTION_NOTE_MAX_LENGTH, TRANSACTION_TITLE_MAX_LENGTH } from '@/constants/app';
import { strings } from '@/strings';
import { TransactionDraft, TransactionDraftErrors, TransactionType } from '@/types/transaction';
import { formatDate, parseDate } from '@/utils/formatters';
import AmountEntryCard from './AmountEntryCard';
import DatePickerField from './DatePickerField';
import OptionList, { OptionListItem } from './OptionList';

const shared = strings.transactions;
const copy = shared.form;

export interface TransactionFormProps {
  type: TransactionType;
  draft: TransactionDraft;
  errors: TransactionDraftErrors;
  accounts: OptionListItem<string>[];
  /** Context line on the amount card, e.g. "Manual entry · October 2026". */
  overline?: string;
  onChange: (changes: Partial<TransactionDraft>) => void;
  onPickCategory: () => void;
  /** ISO date of today: the latest date a transaction can have. */
  today: string;
}

/** The fields shared by Add Expense, Add Income and Edit Transaction. */
const TransactionForm: React.FC<TransactionFormProps> = ({
  type,
  draft,
  errors,
  accounts,
  overline,
  onChange,
  onPickCategory,
  today,
}) => {
  const [accountsOpen, setAccountsOpen] = useState(false);
  const account = accounts.find(({ value }) => value === draft.accountId);

  // One stable handler per field: typing in one re-renders that field only.
  const changeAmount = useCallback((amount: string) => onChange({ amount }), [onChange]);
  const changeTitle = useCallback((title: string) => onChange({ title }), [onChange]);
  const changeDate = useCallback((date: string) => onChange({ date: formatDate(date) }), [onChange]);
  const changeNote = useCallback((note: string) => onChange({ note }), [onChange]);
  const toggleAccounts = useCallback(() => setAccountsOpen((open) => !open), []);
  const chooseAccount = useCallback(
    (accountId: string) => {
      onChange({ accountId });
      setAccountsOpen(false);
    },
    [onChange],
  );

  return (
    <>
      <AmountEntryCard
        overline={overline}
        label={errors.amount ? copy.amountRequired : copy.amount}
        value={draft.amount}
        onChangeText={changeAmount}
        errorMessage={errors.amount}
        errorDisplay={type === 'expense' ? 'banner' : 'inline'}
      />
      <View style={styles.fields}>
        <Input
          label={copy[type].title}
          value={draft.title}
          onChangeText={changeTitle}
          maxLength={TRANSACTION_TITLE_MAX_LENGTH}
          hasError={!!errors.title}
          errorMessage={errors.title}
        />
        <SelectField
          label={shared.category}
          value={draft.category ? strings.categories[draft.category] : undefined}
          placeholder={copy.categoryPlaceholder}
          onPress={onPickCategory}
          hasError={!!errors.category}
        />
        {errors.category ? <FeedbackBanner tone="error" title={errors.category} /> : null}
        <DatePickerField
          label={copy.date}
          value={parseDate(draft.date)}
          onChange={changeDate}
          today={today}
          max={today}
          hasError={!!errors.date}
          errorMessage={errors.date}
        />
        <SelectField
          label={shared.account}
          value={account?.title}
          placeholder={copy.accountPlaceholder}
          onPress={toggleAccounts}
          hasError={!!errors.accountId}
        />
        {accountsOpen ? <OptionList options={accounts} value={draft.accountId} onChange={chooseAccount} /> : null}
        {errors.accountId ? <FeedbackBanner tone="error" title={errors.accountId} /> : null}
        <Input
          label={copy.notes}
          value={draft.note}
          onChangeText={changeNote}
          maxLength={TRANSACTION_NOTE_MAX_LENGTH}
          hasError={!!errors.note}
          errorMessage={errors.note}
        />
      </View>
    </>
  );
};

const styles = StyleSheet.create({
  fields: { width: '100%', gap: spacing.lg },
});

export default memo(TransactionForm);
