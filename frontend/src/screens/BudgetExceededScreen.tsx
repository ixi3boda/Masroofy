import React from 'react';
import { useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { BudgetCategory } from '@/types/planning';
import { formatCurrency } from '@/utils/formatters';
import { getBudgetStatus } from '@/utils/planning';

const copy = strings.planning.budgets.exceededPreview;

const backToBudgets = () => router.dismissTo(ROUTES.budgets.overview);

/**
 * 07-10 · Exceeded Limit Preview: the generic over-limit message, then how the actual budgets
 * stand. Opened for a budget that is used up; "Edit limit" edits that one (`?category=`).
 */
const BudgetExceededScreen: React.FC = () => {
  const { category } = useLocalSearchParams<{ category?: BudgetCategory }>();
  const goBack = useGoBack(ROUTES.budgets.overview);
  const { budgets } = useServiceData(budgetService.getOverview);

  // Only the used-up budgets are worth naming.
  const used = budgets.filter((budget) => getBudgetStatus(budget) !== 'within');
  const over = used.filter((budget) => getBudgetStatus(budget) === 'over');
  const lines = used
    .map((budget) =>
      copy.budgetLine(strings.categories[budget.category], formatCurrency(budget.spent), formatCurrency(budget.limit)),
    )
    .join('. ');
  const suffix = over.length
    ? copy.exceededSuffix(over.map((budget) => strings.categories[budget.category]).join(', '))
    : copy.notExceededSuffix;

  const editLimit = () =>
    category ? router.replace({ pathname: ROUTES.budgets.edit, params: { category } }) : backToBudgets();

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.review} onPress={backToBudgets} />
          <Button title={copy.editLimit} variant="outline" onPress={editLimit} />
        </>
      }
    >
      <Chip label={copy.chip} tone="warning" />

      <StateSummary icon="triangle-alert" tone="error" heading={copy.heading} description={copy.description} />

      <DividedCard title={copy.messageTitle}>
        <AppText variant="subheading14">{copy.message}</AppText>
        <AppText variant="body14" color={colors.text.secondary}>
          {copy.messageBody}
        </AppText>
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.messageFootnote}
        </AppText>
      </DividedCard>

      <FeedbackBanner
        tone={over.length ? 'warning' : 'info'}
        title={over.length ? copy.exceededTitle : copy.notExceededTitle}
        message={lines ? `${lines}. ${suffix}` : suffix}
      />

      <AppText variant="body12" color={colors.text.secondary}>
        {copy.footnote}
      </AppText>
    </ScreenLayout>
  );
};

export default BudgetExceededScreen;
