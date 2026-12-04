import React, { useMemo, useState } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import SwitchListCard from '@components/organisms/SwitchListCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { Budget, BudgetAlerts, BudgetCategory } from '@/types/planning';
import { formatCurrency } from '@/utils/formatters';
import { getBudgetStatus, getThresholdAmount, toBudgetSummary } from '@/utils/planning';

const budgetCopy = strings.planning.budgets;
const copy = budgetCopy.saved;
const alertCopy = budgetCopy.alerts;

const backToBudgets = () => router.dismissTo(ROUTES.budgets.overview);

/** The budget named by `?category=`; an unknown one returns to the overview. */
const BudgetSavedScreen: React.FC = () => {
  const { category } = useLocalSearchParams<{ category: BudgetCategory }>();
  const budget = budgetService.getBudget(category);
  if (!budget) return <Redirect href={ROUTES.budgets.overview} />;
  return <BudgetSavedSummary initialBudget={budget} />;
};

/**
 * 07-08 · Budget Saved: the saved limits and alerts. The alert switches stay live and save at once.
 * "Review budget" previews the alert this budget would send: the exceeded-limit one once it is used up.
 */
const BudgetSavedSummary: React.FC<{ initialBudget: Budget }> = ({ initialBudget }) => {
  const goBack = useGoBack(ROUTES.budgets.overview);
  const isMounted = useIsMounted();
  const [budget, setBudget] = useState(initialBudget);
  const month = budgetService.getOverview().month;
  const summary = useMemo(() => toBudgetSummary(budget, month), [budget, month]);

  // Each switch saves at once; a failed save puts the switch back.
  const toggleAlert = (key: keyof BudgetAlerts, value: boolean) => {
    const { category, limit, thresholdPercent, weeklyLimit, alerts } = budget;
    const nextAlerts = { ...alerts, [key]: value };
    setBudget({ ...budget, alerts: nextAlerts });
    budgetService.saveBudget({ category, limit, thresholdPercent, weeklyLimit, alerts: nextAlerts }).catch(() => {
      if (isMounted()) setBudget((current) => ({ ...current, alerts }));
    });
  };

  const preferences = useMemo(
    () => [
      {
        key: 'threshold' as const,
        title: alertCopy.thresholdShort,
        subtitle: alertCopy.thresholdSaved(budget.thresholdPercent),
        value: budget.alerts.threshold,
      },
      { key: 'weeklyReminder' as const, title: alertCopy.weekly, subtitle: alertCopy.weeklySubtitle, value: budget.alerts.weeklyReminder },
      { key: 'forecast' as const, title: alertCopy.forecast, subtitle: alertCopy.forecastSaved, value: budget.alerts.forecast },
    ],
    [budget.alerts, budget.thresholdPercent],
  );

  const review = () =>
    router.push({
      pathname: getBudgetStatus(budget) === 'within' ? ROUTES.budgets.thresholdAlert : ROUTES.budgets.exceededLimit,
      params: { category: budget.category },
    });

  const category = strings.categories[budget.category];
  const alertAt = getThresholdAmount(budget);
  const spent = formatCurrency(budget.spent);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.review} onPress={review} />
          <Button title={copy.backToBudgets} variant="outline" onPress={backToBudgets} />
        </>
      }
    >
      <StateSummary icon="check" heading={copy.heading(category)} description={copy.description} />

      <ProgressItemCard {...summary.card}>
        <DetailList details={summary.details} />
      </ProgressItemCard>

      <SwitchListCard items={preferences} onToggle={toggleAlert} />

      <FeedbackBanner
        tone="success"
        title={copy.bannerTitle}
        message={
          budget.spent < alertAt
            ? copy.below(category, spent, formatCurrency(alertAt - budget.spent))
            : copy.reached(category, spent)
        }
      />
    </ScreenLayout>
  );
};

export default BudgetSavedScreen;
