import React, { useCallback, useMemo, useState } from 'react';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import PageIntro from '@components/molecules/PageIntro';
import SectionHeader from '@components/molecules/SectionHeader';
import OptionList from '@components/organisms/OptionList';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { SALARY_PAYDAYS } from '@/constants/app';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useSalaryDraft } from '@/hooks/useSalaryDraft';
import { ROUTES } from '@/navigation/routes';
import { salaryService } from '@/services/salaryService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { SalaryFrequency } from '@/types/planning';
import { formatCurrency, formatDate, formatMonthName, formatOrdinal, parseDate } from '@/utils/formatters';
import { getNextPayday } from '@/utils/planning';
import { parseAmount } from '@/utils/validators';

const salaryCopy = strings.planning.salary;
const copy = salaryCopy.schedule;

const FREQUENCY_OPTIONS = (Object.keys(salaryCopy.frequencies) as SalaryFrequency[]).map((value) => ({
  value,
  title: salaryCopy.frequencies[value],
}));
const PAYDAY_OPTIONS = SALARY_PAYDAYS.map((day) => ({
  value: String(day),
  title: salaryCopy.paydayValue(formatOrdinal(day)),
}));

/**
 * 07-02 · Salary Schedule: frequency, payday, deposit account and start date of the plan being set
 * up. "Done" hands them back to Salary Setup; Cancel leaves it as it was.
 */
const SalaryScheduleScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.salary.setup);
  const [draft, update] = useSalaryDraft();
  const [frequency, setFrequency] = useState(draft.frequency);
  const [payday, setPayday] = useState(draft.payday);
  const [accountId, setAccountId] = useState(draft.accountId);
  const [startDate, setStartDate] = useState(() => formatDate(draft.startDate));
  const [paydaysOpen, setPaydaysOpen] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const accounts = salaryService.getAccounts();
  const accountOptions = useMemo(
    () =>
      accounts.map(({ id, label }) => ({
        value: id,
        title: label,
        description: id === accountId ? copy.selectedAccount : copy.accountDescription,
      })),
    [accounts, accountId],
  );
  const togglePaydays = useCallback(() => setPaydaysOpen((open) => !open), []);
  const choosePayday = useCallback((value: string) => {
    setPayday(Number(value));
    setPaydaysOpen(false);
  }, []);

  const parsedStart = parseDate(startDate);
  const nextPayday = getNextPayday({ payday, startDate: parsedStart ?? draft.startDate }, transactionService.getToday());
  const amount = parseAmount(draft.amount);

  const done = () => {
    setSubmitted(true);
    if (!parsedStart) return;
    update({ frequency, payday, accountId, startDate: parsedStart });
    goBack();
  };

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.done} onPress={done} />
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      <PageIntro description={copy.intro} />

      <ProgressItemCard
        icon="salary"
        title={copy.planTitle}
        headline={amount === null ? undefined : formatCurrency(amount)}
        caption={copy.planCaption}
      />

      <SectionHeader title={copy.frequency} />
      <OptionList options={FREQUENCY_OPTIONS} value={frequency} onChange={setFrequency} />
      <SelectField
        label={salaryCopy.setup.payday}
        value={salaryCopy.paydayValue(formatOrdinal(payday))}
        onPress={togglePaydays}
      />
      {paydaysOpen ? <OptionList options={PAYDAY_OPTIONS} value={String(payday)} onChange={choosePayday} /> : null}

      <SectionHeader title={copy.account} />
      <OptionList options={accountOptions} value={accountId} onChange={setAccountId} />

      <Input
        label={salaryCopy.setup.startDate}
        value={startDate}
        onChangeText={setStartDate}
        hasError={submitted && !parsedStart}
        errorMessage={strings.transactions.form.validation.date}
      />

      <FeedbackBanner
        title={copy.bannerTitle(formatMonthName(parsedStart ?? draft.startDate))}
        message={copy.bannerMessage(formatDate(nextPayday))}
      />
    </ScreenLayout>
  );
};

export default SalaryScheduleScreen;
