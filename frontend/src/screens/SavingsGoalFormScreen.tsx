import React, { useState } from 'react';
import { useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Input from '@components/atoms/Input';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import PageIntro from '@components/molecules/PageIntro';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { savingsService } from '@/services/savingsService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';
import { formatDate, formatNumber, parseDate } from '@/utils/formatters';
import { parseAmount } from '@/utils/validators';

const copy = strings.planning.savings.form;

/**
 * 07-12 · Create a goal, and Edit goal (`?id=`) with the same fields. A goal needs a target date
 * or a monthly planning amount, so its monthly guide can be worked out.
 */
const SavingsGoalFormScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const goBack = useGoBack(ROUTES.savings.goals);
  const isMounted = useIsMounted();
  const [goal] = useState(() => (id ? savingsService.getGoal(id) : undefined));
  const [name, setName] = useState(goal?.name ?? '');
  const [target, setTarget] = useState(goal ? formatNumber(goal.target) : '');
  const [date, setDate] = useState(goal?.targetDate ? formatDate(goal.targetDate) : '');
  const [monthly, setMonthly] = useState(goal?.monthlyAmount ? formatNumber(goal.monthlyAmount) : '');
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const parsedTarget = parseAmount(target);
  const parsedDate = date.trim() ? parseDate(date) : null;
  const parsedMonthly = monthly.trim() ? parseAmount(monthly) : null;
  const errors = {
    name: !name.trim(),
    target: parsedTarget === null,
    date: !!date.trim() && (parsedDate === null || parsedDate <= transactionService.getToday()),
    monthly: !!monthly.trim() && parsedMonthly === null,
    plan: !date.trim() && !monthly.trim(),
  };
  const show = (field: keyof typeof errors) => submitted && errors[field];

  const save = async () => {
    setSubmitted(true);
    if (Object.values(errors).some(Boolean) || parsedTarget === null) return;
    setSaving(true);
    setSaveError(null);
    try {
      const saved = await savingsService.saveGoal(
        {
          name: name.trim(),
          target: parsedTarget,
          targetDate: parsedDate ?? undefined,
          monthlyAmount: parsedMonthly ?? undefined,
        },
        goal?.id,
      );
      if (!isMounted()) return;
      // Editing returns to the goal it was opened from; a new goal opens in place of this form.
      if (goal) goBack();
      else router.replace({ pathname: ROUTES.savings.goal, params: { id: saved.id } });
    } catch (error) {
      if (isMounted()) setSaveError(getErrorMessage(error));
    } finally {
      if (isMounted()) setSaving(false);
    }
  };

  return (
    <ScreenLayout
      title={goal ? copy.editTitle : copy.createTitle}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.save} loading={saving} onPress={save} />
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      <PageIntro heading={copy.heading} description={copy.description} size="page" />

      <Card>
        <Input
          label={copy.name}
          placeholder={copy.namePlaceholder}
          value={name}
          onChangeText={setName}
          hasError={show('name')}
          errorMessage={copy.errors.name}
        />
        <Input
          label={copy.target}
          placeholder={copy.targetPlaceholder}
          value={target}
          onChangeText={setTarget}
          keyboardType="decimal-pad"
          hasError={show('target')}
          errorMessage={copy.errors.target}
        />
        <Input
          label={copy.date}
          placeholder={copy.datePlaceholder}
          value={date}
          onChangeText={setDate}
          hint={copy.dateHint}
          hasError={show('date')}
          errorMessage={copy.errors.date}
        />
      </Card>

      <Input
        label={copy.monthly}
        placeholder={copy.monthlyPlaceholder}
        value={monthly}
        onChangeText={setMonthly}
        keyboardType="decimal-pad"
        hint={copy.monthlyHint}
        hasError={show('monthly')}
        errorMessage={copy.errors.monthly}
      />

      {show('plan') ? <FeedbackBanner tone="error" icon="circle-alert" title={copy.errors.plan} /> : null}
      {saveError ? <FeedbackBanner tone="error" title={saveError} /> : null}

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default SavingsGoalFormScreen;
