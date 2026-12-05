import React, { memo } from 'react';
import { DimensionValue, Pressable, StyleProp, StyleSheet, ViewStyle } from 'react-native';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Card, { CardVariant } from '@components/atoms/Card';
import Icon, { IconName } from '@components/atoms/Icon';
import Skeleton, { SkeletonTone } from '@components/atoms/Skeleton';
import { strings } from '@/strings';

export interface StatCardProps {
  label: string;
  value: string;
  /** Leading icon; when set the card uses the taller "headline stat" layout. */
  icon?: IconName;
  /** Secondary line under the value, e.g. "Cash · EGP 4,000". */
  caption?: string;
  variant?: CardVariant;
  /** Keeps the card's shape but shows placeholders for the value, the caption and an empty label. */
  loading?: boolean;
  onPress?: () => void;
  style?: StyleProp<ViewStyle>;
}

/** A placeholder as tall as the text line it stands in for, so nothing moves when the text arrives. */
const LineSkeleton: React.FC<{
  lineHeight: number;
  width: DimensionValue;
  tone: SkeletonTone;
  style?: StyleProp<ViewStyle>;
}> = ({ lineHeight, width, tone, style }) => (
  <Skeleton height={lineHeight - 4} width={width} tone={tone} style={[styles.lineSkeleton, style]} />
);

const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  icon,
  caption,
  variant = 'default',
  loading = false,
  onPress,
  style,
}) => {
  const onBrand = variant === 'brand';
  const primaryColor = onBrand ? colors.text.inverse : colors.text.primary;
  const secondaryColor = onBrand ? colors.text.inverseMuted : colors.text.secondary;
  const skeletonTone: SkeletonTone = onBrand ? 'onBrand' : 'default';
  const spokenValue = loading ? strings.common.loading : `${value}${caption ? `, ${caption}` : ''}`;

  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress || loading}
      accessibilityRole={onPress ? 'button' : 'summary'}
      accessibilityLabel={label ? `${label}, ${spokenValue}` : spokenValue}
      accessibilityState={{ busy: loading }}
      style={({ pressed }) => [styles.pressable, pressed && styles.pressed, style]}
    >
      <Card variant={variant} style={[styles.card, icon ? styles.headline : styles.compact]}>
        {icon ? <Icon name={icon} color={primaryColor} /> : null}
        {label || !loading ? (
          <AppText variant="body12" color={icon ? primaryColor : secondaryColor}>
            {label}
          </AppText>
        ) : (
          <LineSkeleton lineHeight={16} width="55%" tone={skeletonTone} />
        )}
        {loading ? (
          <LineSkeleton lineHeight={20} width="75%" tone={skeletonTone} style={icon && styles.headlineValue} />
        ) : (
          <AppText variant="subheading18" color={primaryColor} style={icon && styles.headlineValue} numberOfLines={2}>
            {value}
          </AppText>
        )}
        {caption && loading ? <LineSkeleton lineHeight={16} width="60%" tone={skeletonTone} /> : null}
        {caption && !loading ? (
          <AppText variant="body12" color={secondaryColor} numberOfLines={2}>
            {caption}
          </AppText>
        ) : null}
      </Card>
    </Pressable>
  );
};

const styles = StyleSheet.create({
  pressable: { flex: 1 },
  pressed: { opacity: 0.85 },
  card: { flexGrow: 1, gap: 8, borderRadius: 20 },
  headline: { padding: 20 },
  compact: { padding: 16 },
  headlineValue: { marginTop: 24 },
  lineSkeleton: { marginVertical: 2 },
});

export default memo(StatCard);
