import React, { useCallback, useEffect, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import IconTile from '@components/atoms/IconTile';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import Switch from '@components/atoms/Switch';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { useSalaryDraft } from '@/hooks/useSalaryDraft';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { salaryService } from '@/services/salaryService';
import { transactionService } from '@/services/transactionService';
import { useSalaryPlanDraftStore } from '@/store/salaryPlanDraftStore';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatDate, formatMonthName, formatOrdinal } from '@/utils/formatters';
import { parseAmount } from '@/utils/validators';

const salaryCopy = strings.planning.salary;
const copy = salaryCopy.setup;

const openSchedule = () => router.push(ROUTES.salary.schedule);

/**
 * 07-01 · Salary Setup → 07-03 when the amount is missing: the salary amount and reminder here;
 * schedule, account and start date on Salary Schedule. Saving never records income.
 */
const SalarySetupScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const isMounted = useIsMounted();
  const [draft, update] = useSalaryDraft();
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // The draft belongs to this visit: leaving Salary Setup discards what was not saved.
  useEffect(() => () => useSalaryPlanDraftStore.getState().setDraft(null), []);

  const changeAmount = useCallback((amount: string) => update({ amount }), [update]);
  const changeReminder = useCallback((reminder: boolean) => update({ reminder }), [update]);

  const amount = parseAmount(draft.amount);
  const showError = submitted && amount === null;
  const savedPlan = salaryService.getPlan();
  const account = salaryService.getAccounts().find(({ id }) => id === draft.accountId);
  const month = formatMonthName(transactionService.getToday());

  const save = async () => {
    setSubmitted(true);
    if (amount === null) return;
    setSaving(true);
    setSaveError(null);
    try {
      await salaryService.savePlan({ ...draft, amount });
      // Replace, not push: back from the confirmation never returns to the filled-in form.
      if (isMounted()) router.replace(ROUTES.salary.saved);
    } catch (error) {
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
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      {showError ? (
        <FeedbackBanner tone="error" icon="circle-alert" title={copy.errorTitle} message={copy.errorMessage(month)} />
      ) : null}

      <Card>
        {showError ? null : (
          <ListRow leading={<IconTile name="salary" />} title={copy.cardTitle} subtitle={copy.cardSubtitle} />
        )}
        <Input
          label={showError ? copy.amountRequired : copy.amount}
          value={draft.amount}
          onChangeText={changeAmount}
          keyboardType="decimal-pad"
          hasError={showError}
          errorMessage={copy.amountError}
        />
        {showError && savedPlan ? (
          <AppText variant="body12" color={colors.text.secondary}>
            {copy.currentPlan(formatCurrency(savedPlan.amount))}
          </AppText>
        ) : null}
      </Card>

      <SelectField label={copy.frequency} value={salaryCopy.frequencies[draft.frequency]} onPress={openSchedule} />
      <SelectField label={copy.payday} value={salaryCopy.paydayValue(formatOrdinal(draft.payday))} onPress={openSchedule} />
      <SelectField label={copy.account} value={account?.label} onPress={openSchedule} />
      <SelectField label={copy.startDate} value={formatDate(draft.startDate)} onPress={openSchedule} />

      <Card>
        <ListRow
          title={copy.reminderTitle}
          subtitle={copy.reminderSubtitle}
          trailing={<Switch value={draft.reminder} onValueChange={changeReminder} accessibilityLabel={copy.reminderTitle} />}
        />
      </Card>

      {saveError ? <FeedbackBanner tone="error" title={saveError} /> : null}

      {showError ? (
        <FeedbackBanner title={copy.notDepositTitle} message={copy.notDepositMessage} />
      ) : (
        <FeedbackBanner
          icon="calendar-check"
          title={copy.planTitle}
          message={copy.planMessage(month, formatCurrency(dashboardService.getSummary().totalSalary))}
        />
      )}
    </ScreenLayout>
  );
};

export default SalarySetupScreen;
