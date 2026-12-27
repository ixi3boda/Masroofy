import React, { useCallback, useMemo, useState } from 'react';
import Button from '@components/atoms/Button';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionList from '@components/organisms/OptionList';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { BUDGET_CATEGORIES, CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { BudgetAlerts, BudgetCategory } from '@/types/planning';
import { getErrorMessage } from '@/utils/errors';
import { formatMonthYear, formatPercent } from '@/utils/formatters';
import { parseAmount, parsePercent } from '@/utils/validators';

const copy = strings.planning.budgets.create;

/** A new budget alerts at its threshold and warns on forecasts; weekly reminders start off. */
const NEW_BUDGET_ALERTS: BudgetAlerts = { threshold: true, weeklyReminder: false, forecast: true };
const DEFAULT_THRESHOLD = '80';

/** 07-14 · Create budget: a monthly limit and alert threshold for a category that has none yet. */
const BudgetCreateScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.budgets.overview);
  const isMounted = useIsMounted();
  const [{ month, budgets }] = useState(budgetService.getOverview);
  const [category, setCategory] = useState<BudgetCategory | null>(null);
  const [limit, setLimit] = useState('');
  const [threshold, setThreshold] = useState(DEFAULT_THRESHOLD);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const options = useMemo(
    () =>
      BUDGET_CATEGORIES.filter((candidate) => !budgets.some((budget) => budget.category === candidate)).map(
        (value) => ({ value, title: strings.categories[value], icon: CATEGORY_ICONS[value] }),
      ),
    [budgets],
  );
  const togglePicker = useCallback(() => setPickerOpen((open) => !open), []);
  const choose = useCallback((value: BudgetCategory) => {
    setCategory(value);
    setPickerOpen(false);
  }, []);

  const parsedLimit = parseAmount(limit);
  const parsedThreshold = parsePercent(threshold);
  const invalid = !category || parsedLimit === null || parsedThreshold === null;

  const submit = async () => {
    setSubmitted(true);
    if (!category || parsedLimit === null || parsedThreshold === null) return;
    setSaving(true);
    setSaveError(null);
    try {
      await budgetService.saveBudget({
        category,
        limit: parsedLimit,
        thresholdPercent: parsedThreshold,
        weeklyLimit: null,
        alerts: NEW_BUDGET_ALERTS,
      });
      if (isMounted()) router.replace({ pathname: ROUTES.budgets.created, params: { category } });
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
          <Button title={copy.submit} loading={saving} disabled={!options.length} onPress={submit} />
          <Button title={copy.cancel} variant="outline" onPress={goBack} />
        </>
      }
    >
      <ProgressItemCard
        icon={category ? CATEGORY_ICONS[category] : 'wallet'}
        title={category ? strings.categories[category] : copy.placeholderTitle}
        subtitle={formatMonthYear(month)}
        summaryLabel={copy.previewLabel}
        summaryValue={formatPercent(0)}
        progress={0}
        caption={copy.previewCaption(formatMonthYear(month))}
      />

      {options.length ? null : <FeedbackBanner title={copy.noCategories} />}

      <SelectField
        label={copy.category}
        value={category ? strings.categories[category] : undefined}
        placeholder={copy.categoryPlaceholder}
        onPress={options.length ? togglePicker : undefined}
        hasError={submitted && !category}
      />
      {pickerOpen ? <OptionList options={options} value={category} onChange={choose} /> : null}
      <Input
        label={copy.limit}
        value={limit}
        onChangeText={setLimit}
        keyboardType="decimal-pad"
        hasError={submitted && parsedLimit === null}
      />
      <Input
        label={copy.threshold}
        value={threshold}
        onChangeText={setThreshold}
        keyboardType="number-pad"
        hasError={submitted && parsedThreshold === null}
      />

      {submitted && invalid ? (
        <FeedbackBanner tone="error" icon="circle-alert" title={copy.errorTitle} message={copy.errorMessage} />
      ) : null}
      {saveError ? <FeedbackBanner tone="error" title={saveError} /> : null}
    </ScreenLayout>
  );
};

export default BudgetCreateScreen;
