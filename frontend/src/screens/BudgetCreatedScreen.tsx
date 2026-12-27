import React from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { BudgetCategory } from '@/types/planning';
import { formatCurrency, formatMonthYear } from '@/utils/formatters';
import { getThresholdAmount } from '@/utils/planning';

const budgetCopy = strings.planning.budgets;
const copy = budgetCopy.created;

const viewBudgets = () => router.dismissTo(ROUTES.budgets.overview);

/** 07-15 · Budget Saved, after Create budget: the new budget's limit and alert. */
const BudgetCreatedScreen: React.FC = () => {
  const { category } = useLocalSearchParams<{ category: BudgetCategory }>();
  const goBack = useGoBack(ROUTES.budgets.overview);
  const budget = budgetService.getBudget(category);
  if (!budget) return <Redirect href={ROUTES.budgets.overview} />;

  const name = strings.categories[budget.category];

  return (
    <ScreenLayout title={copy.title} onBack={goBack} footer={<Button title={copy.viewBudgets} onPress={viewBudgets} />}>
      <StateSummary icon="check" heading={copy.heading(name)} description={copy.description(name)} />

      <ProgressItemCard
        icon={CATEGORY_ICONS[budget.category]}
        title={name}
        subtitle={formatMonthYear(budgetService.getOverview().month)}
      >
        <DetailList
          details={[
            { label: copy.monthlyLimit, value: copy.perMonth(formatCurrency(budget.limit)) },
            {
              label: budgetCopy.alertThreshold,
              value: budgetCopy.thresholdValue(budget.thresholdPercent, formatCurrency(getThresholdAmount(budget))),
            },
            { label: copy.thresholdAlerts, value: budget.alerts.threshold ? copy.on : copy.off },
          ]}
        />
      </ProgressItemCard>

      <FeedbackBanner tone="success" title={copy.bannerTitle} message={copy.bannerMessage(name)} />
    </ScreenLayout>
  );
};

export default BudgetCreatedScreen;
