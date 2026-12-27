import React, { memo } from 'react';
import { StyleSheet, View } from 'react-native';
import SectionHeader from '@components/molecules/SectionHeader';
import SkeletonList from '@components/organisms/SkeletonList';
import TransactionItem, { TransactionItemProps } from '@components/organisms/TransactionItem';
import { strings } from '@/strings';

export interface RecentTransactionsProps {
  transactions: (TransactionItemProps & { id: string })[];
  onViewAll?: () => void;
  /** Placeholder rows instead of `transactions` while they load. */
  loading?: boolean;
}

/**
 * Short, fixed-length preview list rendered inside the parent ScrollView —
 * a nested FlatList would only add overhead for a handful of rows.
 */
const RecentTransactions: React.FC<RecentTransactionsProps> = ({ transactions, onViewAll, loading = false }) => (
  <View style={styles.container}>
    <SectionHeader title={strings.dashboard.recentTransactions.title}
      actionLabel={strings.dashboard.recentTransactions.viewAll} onAction={onViewAll} />
    {loading ? (
      <SkeletonList label={strings.dashboard.recentTransactions.loading} />
    ) : (
      <View style={styles.list}>
        {transactions.map(({ id, ...item }) => (
          <TransactionItem key={id} {...item} />
        ))}
      </View>
    )}
  </View>
);

const styles = StyleSheet.create({
  container: { width: '100%', gap: 16 },
  list: { gap: 12 },
});

export default memo(RecentTransactions);
