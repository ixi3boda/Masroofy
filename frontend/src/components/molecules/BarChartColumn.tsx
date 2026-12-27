import React from 'react';
import { StyleSheet, View } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import ChartBar, { ChartBarTone } from '@components/atoms/ChartBar';
import Skeleton from '@components/atoms/Skeleton';
import { strings } from '@/strings';

const BAR_WIDTH = 40;

export interface BarChartColumnProps {
  label: string;
  value: string;
  height: number;
  tone?: ChartBarTone;
  /** Placeholder bar (at `height`) and value while the numbers load; the label stays. */
  loading?: boolean;
}

const BarChartColumn: React.FC<BarChartColumnProps> = ({ label, value, height, tone, loading = false }) => (
  <View
    style={styles.container}
    accessible
    accessibilityLabel={`${label} ${loading ? strings.common.loading : value}`}
    accessibilityState={{ busy: loading }}
  >
    {loading ? (
      <Skeleton height={height} width={BAR_WIDTH} radius={4} />
    ) : (
      <ChartBar height={height} tone={tone} width={BAR_WIDTH} />
    )}
    <View>
      <AppText variant="body12" color={colors.text.secondary}>
        {label}
      </AppText>
      {loading ? (
        <Skeleton height={12} width={BAR_WIDTH} style={styles.valueSkeleton} />
      ) : (
        <AppText variant="body12" color={colors.text.secondary}>
          {value}
        </AppText>
      )}
    </View>
  </View>
);

const styles = StyleSheet.create({
  container: { alignItems: 'center', gap: 8 },
  valueSkeleton: { marginVertical: 2 },
});

export default BarChartColumn;
