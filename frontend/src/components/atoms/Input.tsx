import React, { memo, useState, ReactNode } from 'react';
import {
  KeyboardTypeOptions,
  ReturnKeyTypeOptions,
  StyleProp,
  StyleSheet,
  TextInput,
  View,
  ViewStyle,
} from 'react-native';
import { colors } from '@theme/index';
import AppText from './Text';
import { fieldStyles } from './fieldStyles';

export interface InputProps {
  label?: string;
  placeholder?: string;
  value: string;
  onChangeText: (text: string) => void;
  hasError?: boolean;
  errorMessage?: string;
  hint?: string;
  secureTextEntry?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
  editable?: boolean;
  keyboardType?: KeyboardTypeOptions;
  autoCapitalize?: 'none' | 'sentences' | 'words' | 'characters';
  /** Grows into a text area, e.g. for pasting a bank SMS. */
  multiline?: boolean;
  /** Label of the keyboard's action key, e.g. `go` on the last field of a form. */
  returnKeyType?: ReturnKeyTypeOptions;
  /** The keyboard's action key or Enter (web) was pressed. */
  onSubmitEditing?: () => void;
  /** Focus as soon as the screen opens, e.g. a dedicated search screen. */
  autoFocus?: boolean;
  /** Most characters the field accepts; longer typing or pasting is cut off. */
  maxLength?: number;
  style?: StyleProp<ViewStyle>;
}

const Input: React.FC<InputProps> = ({
  label,
  placeholder,
  value,
  onChangeText,
  hasError = false,
  errorMessage,
  hint,
  secureTextEntry = false,
  leftIcon,
  rightIcon,
  editable = true,
  keyboardType,
  autoCapitalize,
  multiline = false,
  returnKeyType,
  onSubmitEditing,
  autoFocus = false,
  maxLength,
  style,
}) => {
  const [focused, setFocused] = useState(false);

  const borderColor = hasError
    ? colors.tone.error.foreground
    : focused
    ? colors.primary
    : colors.border.default;

  return (
    <View style={[styles.wrapper, style]}>
      {label ? (
        <AppText variant="label12" color={colors.text.secondary} style={fieldStyles.label}>
          {label}
        </AppText>
      ) : null}

      <View style={[fieldStyles.box, multiline && styles.multilineBox, { borderColor }]}>
        {leftIcon ? <View style={styles.sideIcon}>{leftIcon}</View> : null}
        <TextInput
          style={[fieldStyles.value, multiline ? styles.multilineInput : styles.input]}
          multiline={multiline}
          // The visible label sits outside the TextInput, so screen readers need it passed explicitly.
          accessibilityLabel={label ?? placeholder}
          textAlignVertical={multiline ? 'top' : 'center'}
          value={value}
          onChangeText={onChangeText}
          placeholder={placeholder}
          placeholderTextColor={colors.text.secondary}
          secureTextEntry={secureTextEntry}
          editable={editable}
          keyboardType={keyboardType}
          autoCapitalize={autoCapitalize}
          returnKeyType={returnKeyType}
          onSubmitEditing={onSubmitEditing}
          autoFocus={autoFocus}
          maxLength={maxLength}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
        />
        {rightIcon ? <View style={styles.sideIcon}>{rightIcon}</View> : null}
      </View>

      {hasError && errorMessage ? (
        <AppText variant="body12" color={colors.tone.error.foreground} style={fieldStyles.helper}>
          {errorMessage}
        </AppText>
      ) : hint ? (
        <AppText variant="body12" color={colors.text.secondary} style={fieldStyles.helper}>
          {hint}
        </AppText>
      ) : null}
    </View>
  );
};

const styles = StyleSheet.create({
  wrapper: { width: '100%' },
  input: { height: '100%', paddingVertical: 0 },
  multilineBox: { height: undefined, minHeight: 96, alignItems: 'flex-start', paddingVertical: 12 },
  multilineInput: { minHeight: 72, paddingVertical: 0 },
  sideIcon: { alignItems: 'center', justifyContent: 'center' },
});

export default memo(Input);
