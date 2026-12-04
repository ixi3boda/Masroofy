import React, { memo, useCallback, useState } from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { colors, radii } from '@theme/index';
import Button from '@components/atoms/Button';
import SelectField from '@components/atoms/SelectField';
import CalendarMonth from '@components/molecules/CalendarMonth';
import { strings } from '@/strings';
import { formatDate } from '@/utils/formatters';

const copy = strings.common.calendar;

export interface DatePickerFieldProps {
  label?: string;
  /** ISO date, `YYYY-MM-DD`; `null` shows the placeholder. */
  value: string | null;
  onChange: (date: string) => void;
  /** Today's ISO date: ringed in the calendar and offered as a shortcut. */
  today: string;
  /** Earliest and latest choosable ISO dates, both inclusive. */
  min?: string;
  max?: string;
  placeholder?: string;
  hasError?: boolean;
  errorMessage?: string;
  hint?: string;
  style?: StyleProp<ViewStyle>;
}

/** Where the calendar opens: the chosen month, else today's, kept inside `min`–`max`. */
const startMonth = (value: string | null, today: string, min?: string, max?: string) => {
  const date = value ?? today;
  if (min && date < min) return min;
  if (max && date > max) return max;
  return date;
};

/**
 * Date field that opens a month calendar under it instead of the keyboard, so a
 * date is always picked, never typed. Choosing a day closes the calendar.
 */
const DatePickerField: React.FC<DatePickerFieldProps> = ({
  label,
  value,
  onChange,
  today,
  min,
  max,
  placeholder = copy.placeholder,
  hasError = false,
  errorMessage,
  hint,
  style,
}) => {
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState(() => startMonth(value, today, min, max));

  const toggle = useCallback(() => {
    // Reopening always starts on the chosen day's month.
    if (!open) setMonth(startMonth(value, today, min, max));
    setOpen(!open);
  }, [open, value, today, min, max]);

  const choose = useCallback(
    (date: string) => {
      onChange(date);
      setOpen(false);
    },
    [onChange],
  );

  const todayAllowed = (!min || today >= min) && (!max || today <= max);

  return (
    <View style={[styles.wrapper, style]}>
      <SelectField
        label={label}
        value={value ? formatDate(value) : undefined}
        placeholder={placeholder}
        icon="calendar"
        onPress={toggle}
        hasError={hasError}
        errorMessage={errorMessage}
        hint={hint}
      />
      {open ? (
        <View style={styles.panel}>
          <CalendarMonth
            month={month}
            selected={value}
            today={today}
            min={min}
            max={max}
            onSelect={choose}
            onChangeMonth={setMonth}
          />
          {todayAllowed && value !== today ? (
            <Button title={copy.today} variant="link" size="sm" onPress={() => choose(today)} style={styles.today} />
          ) : null}
        </View>
      ) : null}
    </View>
  );
};

const styles = StyleSheet.create({
  wrapper: { width: '100%', gap: 8 },
  panel: {
    padding: 12,
    gap: 4,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border.default,
    backgroundColor: colors.surface,
  },
  today: { alignSelf: 'center', height: 32 },
});

export default memo(DatePickerField);
