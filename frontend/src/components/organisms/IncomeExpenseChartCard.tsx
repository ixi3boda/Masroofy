import React, { memo } from 'react';
import { StyleSheet, View } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Card from '@components/atoms/Card';
import Skeleton from '@components/atoms/Skeleton';
import BarChartColumn from '@components/molecules/BarChartColumn';
import { formatNumber } from '@/utils/formatters';
import { strings } from '@/strings';

const MAX_BAR_HEIGHT = 120;
/** Placeholder bars while loading: different heights so the card still reads as a comparison. */
const LOADING_BAR_HEIGHTS = { income: MAX_BAR_HEIGHT, expense: MAX_BAR_HEIGHT * 0.6 };

export interface IncomeExpenseChartCardProps {
  income: number;
  expense: number;
  /** e.g. "Oct 2026" */
  periodLabel: string;
  /** Same card with placeholder bars, values and caption while the numbers load. */
  loading?: boolean;
}

const IncomeExpenseChartCard: React.FC<IncomeExpenseChartCardProps> = ({ income, expense, periodLabel, loading = false }) => {
  const copy = strings.dashboard.incomeVsExpenses;
  const peak = Math.max(income, expense, 1);
  const barHeight = (value: number) => (value / peak) * MAX_BAR_HEIGHT;

  return (
    <Card style={styles.card}>
      <AppText variant="subheading16">{copy.title}</AppText>
      <View style={styles.bars}>
        <BarChartColumn
          label={copy.income}
          value={formatNumber(income)}
          height={loading ? LOADING_BAR_HEIGHTS.income : barHeight(income)}
          loading={loading}
        />
        <BarChartColumn
          label={copy.expenses}
          value={formatNumber(expense)}
          height={loading ? LOADING_BAR_HEIGHTS.expense : barHeight(expense)}
          tone="muted"
          loading={loading}
        />
      </View>
      {loading ? (
        <Skeleton height={12} width="50%" style={styles.captionSkeleton} />
      ) : (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.caption(periodLabel)}
        </AppText>
      )}
    </Card>
  );
};

const styles = StyleSheet.create({
  card: { gap: 20 },
  bars: { flexDirection: 'row', alignItems: 'flex-end', gap: 20 },
  captionSkeleton: { marginVertical: 2 },
});

export default memo(IncomeExpenseChartCard);
