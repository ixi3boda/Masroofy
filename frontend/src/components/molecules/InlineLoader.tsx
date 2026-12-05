import React from 'react';
import { ActivityIndicator, StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';

export interface InlineLoaderProps {
  label: string;
  style?: StyleProp<ViewStyle>;
}

/** Spinner + status line, e.g. "Checking your session". */
const InlineLoader: React.FC<InlineLoaderProps> = ({ label, style }) => (
  <View style={[styles.row, style]} accessibilityRole="progressbar" accessibilityLabel={label}>
    <ActivityIndicator size="small" color={colors.text.secondary} />
    <AppText variant="subheading14">{label}</AppText>
  </View>
);

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
});

export default InlineLoader;
