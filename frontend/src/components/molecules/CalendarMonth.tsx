import React, { memo, useMemo } from 'react';
import { StyleSheet, View } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import CalendarDay from '@components/atoms/CalendarDay';
import IconButton from '@components/atoms/IconButton';
import { WEEK_STARTS_ON } from '@/constants/app';
import { strings } from '@/strings';
import { addMonths, getMonthWeeks, monthOf } from '@/utils/dates';
import { formatLongDate, formatMonthYear } from '@/utils/formatters';

const copy = strings.common.calendar;
const WEEKDAYS = Array.from({ length: 7 }, (_, index) => copy.weekdays[(WEEK_STARTS_ON + index) % 7]);

export interface CalendarMonthProps {
  /** Any ISO date inside the month on show. */
  month: string;
  /** ISO date of the chosen day, if any. */
  selected?: string | null;
  today: string;
  /** Earliest and latest choosable ISO dates, both inclusive. */
  min?: string;
  max?: string;
  onSelect: (date: string) => void;
  /** Receives the first day of the month to show next. */
  onChangeMonth: (month: string) => void;
}

/** One month of days with previous / next arrows; days outside `min`–`max` are greyed out. */
const CalendarMonth: React.FC<CalendarMonthProps> = ({ month, selected, today, min, max, onSelect, onChangeMonth }) => {
  // The grid only changes with the month: picking a day re-renders the two affected cells.
  const weeks = useMemo(() => getMonthWeeks(month), [month]);
  const canGoBack = !min || monthOf(min) < monthOf(month);
  const canGoForward = !max || monthOf(max) > monthOf(month);

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <IconButton
          name="chevron-left"
          size={22}
          accessibilityLabel={copy.previousMonth}
          onPress={canGoBack ? () => onChangeMonth(addMonths(month, -1)) : undefined}
          color={canGoBack ? colors.text.primary : colors.text.disabled}
        />
        <AppText variant="subheading16" align="center" accessibilityRole="header" style={styles.title}>
          {formatMonthYear(month)}
        </AppText>
        <IconButton
          name="chevron-right"
          size={22}
          accessibilityLabel={copy.nextMonth}
          onPress={canGoForward ? () => onChangeMonth(addMonths(month, 1)) : undefined}
          color={canGoForward ? colors.text.primary : colors.text.disabled}
        />
      </View>

      <View style={styles.week} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
        {WEEKDAYS.map((weekday) => (
          <AppText key={weekday} variant="label12" color={colors.text.secondary} align="center" style={styles.weekday}>
            {weekday}
          </AppText>
        ))}
      </View>

      {weeks.map((week) => (
        <View key={week.find(Boolean)} style={styles.week}>
          {week.map((date, index) =>
            date ? (
              <CalendarDay
                key={date}
                date={date}
                accessibilityLabel={formatLongDate(date)}
                selected={date === selected}
                isToday={date === today}
                disabled={(!!min && date < min) || (!!max && date > max)}
                onSelect={onSelect}
              />
            ) : (
              // Days of the neighbouring months stay blank; their place never changes.
              <View key={`blank-${index}`} style={styles.blank} />
            ),
          )}
        </View>
      ))}
    </View>
  );
};

const styles = StyleSheet.create({
  container: { width: '100%', gap: 6 },
  header: { flexDirection: 'row', alignItems: 'center', marginBottom: 4 },
  title: { flex: 1 },
  week: { flexDirection: 'row' },
  weekday: { flex: 1 },
  blank: { flex: 1, height: 40 },
});

export default memo(CalendarMonth);
