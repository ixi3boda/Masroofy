import React from 'react';
import { StyleSheet, View } from 'react-native';
import SkeletonRow from '@components/molecules/SkeletonRow';

export interface SkeletonListProps {
  /** Spoken once for the whole list, e.g. "Loading your bank messages". */
  label: string;
  rows?: number;
}

/** A stack of placeholder row cards standing in for a list that is loading. */
const SkeletonList: React.FC<SkeletonListProps> = ({ label, rows = 3 }) => (
  <View
    style={styles.list}
    accessible
    accessibilityRole="progressbar"
    accessibilityLabel={label}
    accessibilityState={{ busy: true }}
  >
    {Array.from({ length: rows }, (_, index) => (
      <SkeletonRow key={index} />
    ))}
  </View>
);

const styles = StyleSheet.create({
  list: { width: '100%', gap: 12 },
});

export default SkeletonList;
