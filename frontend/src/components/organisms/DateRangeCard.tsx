import React, { memo } from 'react';
import { StyleSheet } from 'react-native';
import AppText from '@components/atoms/Text';
import Card from '@components/atoms/Card';
import { strings } from '@/strings';
import DatePickerField from './DatePickerField';

export interface DateRangeCardProps {
  /** ISO dates, `YYYY-MM-DD`, both inclusive. */
  from: string;
  to: string;
  onChangeFrom: (date: string) => void;
  onChangeTo: (date: string) => void;
  today: string;
}

/** From / To date pickers; each one limits the other, so the range can never run backwards. */
const DateRangeCard: React.FC<DateRangeCardProps> = ({ from, to, onChangeFrom, onChangeTo, today }) => (
  <Card style={styles.card}>
    <AppText variant="subheading16">{strings.common.dateRange.title}</AppText>
    <DatePickerField label={strings.common.dateRange.from} value={from} onChange={onChangeFrom} today={today} max={to} />
    <DatePickerField label={strings.common.dateRange.to} value={to} onChange={onChangeTo} today={today} min={from} />
  </Card>
);

const styles = StyleSheet.create({
  card: { gap: 16 },
});

export default memo(DateRangeCard);
