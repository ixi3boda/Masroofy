import React, { memo } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { LinearGradient } from 'expo-linear-gradient';
import { colors, gradients } from '@theme/index';
import AppText from './Text';

export interface CalendarDayProps {
  /** ISO date, `YYYY-MM-DD`. */
  date: string;
  /** Spoken label, e.g. "28 October 2026". */
  accessibilityLabel: string;
  selected?: boolean;
  /** Outlined in brand blue. */
  isToday?: boolean;
  disabled?: boolean;
  onSelect: (date: string) => void;
}

/** Row height of a week; the chosen-day circle is a little smaller so narrow cells still fit it. */
const ROW_HEIGHT = 40;
const CIRCLE_SIZE = 36;

/** One tappable day of a calendar month: gradient circle when chosen, blue ring for today. */
const CalendarDay: React.FC<CalendarDayProps> = ({
  date,
  accessibilityLabel,
  selected = false,
  isToday = false,
  disabled = false,
  onSelect,
}) => {
  const day = Number(date.slice(8, 10));
  const textColor = selected
    ? colors.text.inverse
    : disabled
    ? colors.text.disabled
    : isToday
    ? colors.primary
    : colors.text.primary;

  return (
    <Pressable
      onPress={() => onSelect(date)}
      disabled={disabled}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
      // The aria props, because react-native-web ignores `accessibilityState`.
      aria-selected={selected}
      aria-disabled={disabled}
      hitSlop={2}
      style={({ pressed }) => [styles.cell, pressed && styles.pressed]}
    >
      {selected ? (
        <LinearGradient
          colors={gradients.icon.colors}
          start={gradients.icon.start}
          end={gradients.icon.end}
          style={styles.circle}
        />
      ) : isToday ? (
        <View style={[styles.circle, styles.today]} />
      ) : null}
      <AppText variant={selected || isToday ? 'subheading14' : 'body14'} color={textColor}>
        {day}
      </AppText>
    </Pressable>
  );
};

const styles = StyleSheet.create({
  // Seven equal cells share the week's width, so the calendar fits any card.
  cell: { flex: 1, height: ROW_HEIGHT, alignItems: 'center', justifyContent: 'center' },
  circle: { position: 'absolute', width: CIRCLE_SIZE, height: CIRCLE_SIZE, borderRadius: CIRCLE_SIZE / 2 },
  today: { borderWidth: 1.5, borderColor: colors.primary },
  pressed: { opacity: 0.7 },
});

export default memo(CalendarDay);
