import React, { useMemo } from 'react';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ProgressSummary from '@components/molecules/ProgressSummary';
import SectionHeader from '@components/molecules/SectionHeader';
import StateSummary from '@components/molecules/StateSummary';
import BottomTabBar from '@components/organisms/BottomTabBar';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { Budget, BudgetCategory } from '@/types/planning';
import { formatCurrency, formatMonthName, formatMonthYear, formatNumber, formatPercent } from '@/utils/formatters';
import { getBudgetShare, getBudgetStatus, getBudgetTone } from '@/utils/planning';

const budgetCopy = strings.planning.budgets;
const copy = budgetCopy.overview;
const cardCopy = budgetCopy.card;

const openCreate = () => router.push(ROUTES.budgets.create);
const openEdit = (category: BudgetCategory) => router.push({ pathname: ROUTES.budgets.edit, params: { category } });
const bottomBar = <BottomTabBar onTabPress={tabNavigator()} onAddPress={() => router.push(ROUTES.transactions.add)} />;

const cardCaption = (budget: Budget) => {
  const status = getBudgetStatus(budget);
  if (status === 'fullyUsed') return cardCopy.fullyUsed;
  const gap = formatCurrency(Math.abs(budget.limit - budget.spent));
  return status === 'over' ? cardCopy.over(gap) : cardCopy.remaining(gap);
};

/** 07-05 · Category Budgets: the month's overall limit, then every category budget, most used first. */
const BudgetsScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const { month, monthlyLimit, spent, budgets } = useServiceData(budgetService.getOverview);

  // Rebuilt only when the budgets change, so the memoized cards skip re-renders on refocus.
  const cards = useMemo(
    () =>
      budgets.map((budget) => ({
        key: budget.category,
        icon: CATEGORY_ICONS[budget.category],
        title: strings.categories[budget.category],
        subtitle: cardCopy.usage(formatCurrency(budget.spent), formatNumber(budget.limit)),
        headline: formatPercent(getBudgetShare(budget)),
        progress: getBudgetShare(budget),
        tone: getBudgetTone(budget),
        caption: cardCaption(budget),
        action: { label: cardCopy.edit, onPress: () => openEdit(budget.category) },
      })),
    [budgets],
  );

  const share = monthlyLimit > 0 ? spent / monthlyLimit : 0;
  const over = spent > monthlyLimit;
  const gap = formatCurrency(Math.abs(monthlyLimit - spent));
  const monthName = formatMonthName(month);

  return (
    <ScreenLayout title={copy.title} onBack={goBack} bottomBar={bottomBar}>
      <AmountSummaryCard overline={copy.overline(formatMonthYear(month))} amount={formatCurrency(monthlyLimit)}>
        <ProgressSummary
          label={copy.used(formatCurrency(spent))}
          value={formatPercent(share)}
          progress={share}
          tone={over ? 'danger' : 'brand'}
          caption={over ? copy.over(gap) : copy.remaining(gap)}
        />
      </AmountSummaryCard>

      <Button title={copy.create} onPress={openCreate} />

      <SectionHeader title={copy.heading} trailingText={copy.count(budgets.length)} />
      {cards.length ? (
        cards.map(({ key, ...card }) => <ProgressItemCard key={key} {...card} />)
      ) : (
        <Card>
          <StateSummary size="compact" icon="wallet" heading={copy.emptyTitle} description={copy.emptyMessage} />
        </Card>
      )}

      <FeedbackBanner
        tone={over ? 'warning' : 'info'}
        icon="bell"
        title={copy.bannerTitle}
        message={over ? copy.bannerOver(monthName) : copy.bannerWithin(monthName)}
      />
    </ScreenLayout>
  );
};

export default BudgetsScreen;
