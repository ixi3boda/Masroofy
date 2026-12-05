import React, { useEffect } from 'react';
import { Animated, DimensionValue, StyleProp, ViewStyle } from 'react-native';
import { colors, radii } from '@theme/index';

/** default = grey block on a white surface · onBrand = translucent block on a gradient (brand) card. */
export type SkeletonTone = 'default' | 'onBrand';

export interface SkeletonProps {
  width?: DimensionValue;
  height?: DimensionValue;
  radius?: number;
  tone?: SkeletonTone;
  style?: StyleProp<ViewStyle>;
}

const TONE_COLOR: Record<SkeletonTone, string> = {
  default: colors.surfaceMuted,
  onBrand: colors.overlay.onBrand,
};

/**
 * One pulse shared by every skeleton on screen, so a placeholder page breathes as one piece
 * instead of each block pulsing out of step. It runs only while at least one skeleton is mounted.
 */
const pulse = new Animated.Value(1);
let mounted = 0;
let loop: Animated.CompositeAnimation | null = null;

const useSharedPulse = () => {
  useEffect(() => {
    mounted += 1;
    if (mounted === 1) {
      loop = Animated.loop(
        Animated.sequence([
          Animated.timing(pulse, { toValue: 0.45, duration: 800, useNativeDriver: true }),
          Animated.timing(pulse, { toValue: 1, duration: 800, useNativeDriver: true }),
        ])
      );
      loop.start();
    }
    return () => {
      mounted -= 1;
      if (mounted === 0) {
        loop?.stop();
        loop = null;
        pulse.setValue(1);
      }
    };
  }, []);
  return pulse;
};

/** Pulsing placeholder block shown while content loads. */
const Skeleton: React.FC<SkeletonProps> = ({ width = '100%', height = 12, radius = radii.sm, tone = 'default', style }) => {
  const opacity = useSharedPulse();

  return (
    <Animated.View
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      style={[{ width, height, borderRadius: radius, backgroundColor: TONE_COLOR[tone], opacity }, style]}
    />
  );
};

export default Skeleton;
