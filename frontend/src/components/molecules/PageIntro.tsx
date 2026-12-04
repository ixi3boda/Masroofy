import React, { memo } from 'react';
import { StyleSheet, View } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';

export interface PageIntroProps {
  heading?: string;
  description: string;
  /** page = large opening headline (Create a goal) · section = smaller lead-in (Voice Entry). */
  size?: 'page' | 'section';
}

/** Left-aligned heading and supporting line that open a form or flow screen. */
const PageIntro: React.FC<PageIntroProps> = ({ heading, description, size = 'section' }) => (
  <View style={styles.container}>
    {heading ? (
      <AppText variant={size === 'page' ? 'h2' : 'subheading16'} accessibilityRole="header">
        {heading}
      </AppText>
    ) : null}
    <AppText variant="body14" color={colors.text.secondary}>
      {description}
    </AppText>
  </View>
);

const styles = StyleSheet.create({
  container: { width: '100%', gap: 10 },
});

export default memo(PageIntro);
