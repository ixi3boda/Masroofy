import React, { useCallback, useMemo, useState } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Input from '@components/atoms/Input';
import Switch from '@components/atoms/Switch';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import SwitchListCard from '@components/organisms/SwitchListCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { Budget, BudgetAlerts, BudgetCategory } from '@/types/planning';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatMonthYear, formatNumber, formatPercent } from '@/utils/formatters';
import { getBudgetShare, getBudgetStatus, getBudgetTone, getThresholdAmount } from '@/utils/planning';
import { parseAmount, parsePercent } from '@/utils/validators';

const budgetCopy = strings.planning.budgets;
const copy = budgetCopy.edit;
const alertCopy = budgetCopy.alerts;

/** The budget named by `?category=`; an unknown one returns to the overview. */
const BudgetEditScreen: React.FC = () => {
  const { category } = useLocalSearchParams<{ category: BudgetCategory }>();
  const budget = budgetService.getBudget(category);
  if (!budget) return <Redirect href={ROUTES.budgets.overview} />;
  return <BudgetEditForm budget={budget} />;
};

/**
 * 07-06 · Budget & Alerts → 07-07 when a save is refused: the monthly limit, alert threshold,
 * optional weekly limit and alert preferences of one category. Spending never changes here.
 */
const BudgetEditForm: React.FC<{ budget: Budget }> = ({ budget }) => {
  const goBack = useGoBack(ROUTES.budgets.overview);
  const isMounted = useIsMounted();
  const [limit, setLimit] = useState(() => formatNumber(budget.limit));
  const [threshold, setThreshold] = useState(String(budget.thresholdPercent));
  const [weeklyOn, setWeeklyOn] = useState(budget.weeklyLimit !== null);
  const [weekly, setWeekly] = useState(budget.weeklyLimit ? formatNumber(budget.weeklyLimit) : '');
  const [alerts, setAlerts] = useState(budget.alerts);
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const toggleAlert = useCallback(
    (key: keyof BudgetAlerts, value: boolean) => setAlerts((current) => ({ ...current, [key]: value })),
    [],
  );

  const parsedLimit = parseAmount(limit);
  const parsedThreshold = parsePercent(threshold);
  const parsedWeekly = weeklyOn ? parseAmount(weekly) : null;
  const invalid = {
    limit: parsedLimit === null,
    threshold: parsedThreshold === null,
    weekly: weeklyOn && parsedWeekly === null,
  };
  const showErrors = submitted && Object.values(invalid).some(Boolean);

  // The alert line follows what is typed while it is valid, else the saved settings.
  const alertAt = getThresholdAmount({
    limit: parsedLimit ?? budget.limit,
    thresholdPercent: parsedThreshold ?? budget.thresholdPercent,
  });
  const reached = budget.spent >= alertAt;

  const preferences = useMemo(
    () => [
      {
        key: 'threshold' as const,
        title: alertCopy.threshold,
        subtitle: alertCopy.thresholdSubtitle(parsedThreshold ?? budget.thresholdPercent),
        value: alerts.threshold,
      },
      { key: 'weeklyReminder' as const, title: alertCopy.weekly, subtitle: alertCopy.weeklySubtitle, value: alerts.weeklyReminder },
      { key: 'forecast' as const, title: alertCopy.forecast, subtitle: alertCopy.forecastSubtitle, value: alerts.forecast },
    ],
    [alerts, parsedThreshold, budget.thresholdPercent],
  );

  const save = async () => {
    setSubmitted(true);
    if (parsedLimit === null || parsedThreshold === null || invalid.weekly) return;
    setSaving(true);
    setSaveError(null);
    try {
      await budgetService.saveBudget({
        category: budget.category,
        limit: parsedLimit,
        thresholdPercent: parsedThreshold,
        weeklyLimit: parsedWeekly,
        alerts,
      });
      // Replace, not push: back from the confirmation returns to the overview, not this form.
      if (isMounted()) router.replace({ pathname: ROUTES.budgets.saved, params: { category: budget.category } });
    } catch (error) {
      if (isMounted()) setSaveError(getErrorMessage(error));
    } finally {
      if (isMounted()) setSaving(false);
    }
  };

  const share = getBudgetShare(budget);
  const savedConfig = copy.savedSummary(
    formatCurrency(budget.limit),
    budget.thresholdPercent,
    budget.weeklyLimit ? formatCurrency(budget.weeklyLimit) : null,
  );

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
      <ProgressItemCard
        icon={CATEGORY_ICONS[budget.category]}
        title={strings.categories[budget.category]}
        subtitle={formatMonthYear(budgetService.getOverview().month)}
        summaryLabel={showErrors ? budgetCopy.currentSpending : copy.usedLabel(formatCurrency(budget.spent))}
        summaryValue={formatPercent(share)}
        progress={share}
        tone={getBudgetTone(budget)}
        caption={
          showErrors
            ? copy.savedConfig(formatCurrency(budget.limit), budget.thresholdPercent)
            : copy.caption(
                strings.planning.budgets.card.remaining(formatCurrency(Math.max(budget.limit - budget.spent, 0))),
                budgetCopy.status[getBudgetStatus(budget)],
              )
        }
      />

      <Input
        label={showErrors && invalid.limit ? copy.limitRequired : copy.limit}
        value={limit}
        onChangeText={setLimit}
        keyboardType="decimal-pad"
        hasError={submitted && invalid.limit}
        errorMessage={copy.limitError}
      />
      <Input
        label={copy.threshold}
        value={threshold}
        onChangeText={setThreshold}
        keyboardType="number-pad"
        hasError={submitted && invalid.threshold}
        errorMessage={copy.thresholdError}
      />

      <FeedbackBanner
        tone={reached ? 'warning' : 'info'}
        icon="bell"
        title={reached ? copy.reachedTitle : copy.alertAt(formatCurrency(alertAt))}
        message={
          reached
            ? copy.reachedMessage(formatCurrency(budget.spent - alertAt))
            : copy.belowThreshold(formatCurrency(alertAt - budget.spent))
        }
      />

      <Card>
        <ListRow
          title={copy.weeklyTitle}
          subtitle={copy.weeklySubtitle}
          trailing={<Switch value={weeklyOn} onValueChange={setWeeklyOn} accessibilityLabel={copy.weeklyTitle} />}
        />
        {weeklyOn ? (
          <Input
            label={copy.weeklyLimit}
            value={weekly}
            onChangeText={setWeekly}
            keyboardType="decimal-pad"
            hint={copy.weeklyHint}
            hasError={submitted && invalid.weekly}
            errorMessage={copy.weeklyError}
          />
        ) : null}
      </Card>

      <SwitchListCard title={alertCopy.preferences} items={preferences} onToggle={toggleAlert} />

      {showErrors ? (
        <>
          <FeedbackBanner tone="error" icon="circle-alert" title={copy.errorTitle} message={copy.errorMessage(savedConfig)} />
          <AppText variant="body12" color={colors.text.secondary}>
            {copy.footnote(formatCurrency(getThresholdAmount(budget)))}
          </AppText>
        </>
      ) : null}
      {saveError ? <FeedbackBanner tone="error" title={saveError} /> : null}
    </ScreenLayout>
  );
};

export default BudgetEditScreen;
