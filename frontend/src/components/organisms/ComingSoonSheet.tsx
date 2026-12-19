import React, { useEffect, useState } from 'react';
import { Animated, Modal, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, radii, shadows, spacing } from '@theme/index';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import Icon, { IconName } from '@components/atoms/Icon';
import IconBadge from '@components/atoms/IconBadge';
import AppText from '@components/atoms/Text';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import { strings } from '@/strings';

const copy = strings.comingSoon;

/** How far below its resting place the sheet starts; more than its height, so it enters from off-screen. */
const SLIDE_DISTANCE = 600;

export interface ComingSoonSheetProps {
  visible: boolean;
  icon: IconName;
  title: string;
  message: string;
  highlights?: string[];
  tip?: string;
  /** "Got it", a scrim tap or the Android back button. */
  onDismiss: () => void;
}

/** Bottom sheet for a feature that is not ready yet: what it will do, and what to use meanwhile. */
const ComingSoonSheet: React.FC<ComingSoonSheetProps> = ({ visible, icon, title, message, highlights, tip, onDismiss }) => {
  const insets = useSafeAreaInsets();
  const [progress] = useState(() => new Animated.Value(0));
  // Stays mounted while it slides out, so closing is animated too.
  const [mounted, setMounted] = useState(visible);
  if (visible && !mounted) setMounted(true);

  useEffect(() => {
    if (visible) {
      Animated.spring(progress, { toValue: 1, damping: 22, stiffness: 220, useNativeDriver: true }).start();
      return;
    }
    Animated.timing(progress, { toValue: 0, duration: 180, useNativeDriver: true }).start(({ finished }) => {
      if (finished) setMounted(false);
    });
  }, [visible, progress]);

  const translateY = progress.interpolate({ inputRange: [0, 1], outputRange: [SLIDE_DISTANCE, 0] });

  return (
    <Modal visible={mounted} transparent animationType="none" statusBarTranslucent onRequestClose={onDismiss}>
      <Animated.View style={[StyleSheet.absoluteFill, styles.scrim, { opacity: progress }]}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onDismiss} accessibilityLabel={strings.common.a11y.dismiss} />
      </Animated.View>
      <Animated.View
        style={[styles.sheet, { paddingBottom: insets.bottom + spacing.xxl, transform: [{ translateY }] }]}
        accessibilityViewIsModal
      >
        <View style={styles.handle} />

        <View>
          <IconBadge size="lg">
            <Icon name={icon} size={42} color={colors.text.inverse} />
          </IconBadge>
          <View style={styles.spark}>
            <Icon name="sparkles" size={16} color={colors.primary} />
          </View>
        </View>

        <View style={styles.intro}>
          <Chip label={copy.badge} icon="sparkles" style={styles.badge} />
          <AppText variant="subheading18" align="center" accessibilityRole="header">
            {title}
          </AppText>
          <AppText variant="body14" color={colors.text.secondary} align="center">
            {message}
          </AppText>
        </View>

        {highlights?.length ? (
          <View style={styles.highlights}>
            <AppText variant="overline12" color={colors.text.secondary}>
              {copy.highlightsTitle}
            </AppText>
            {highlights.map((highlight) => (
              <View key={highlight} style={styles.highlight}>
                <View style={styles.check}>
                  <Icon name="check" size={14} color={colors.tone.success.foreground} strokeWidth={2.5} />
                </View>
                <AppText variant="body14" style={styles.highlightText}>
                  {highlight}
                </AppText>
              </View>
            ))}
          </View>
        ) : null}

        {tip ? <FeedbackBanner title={tip} style={styles.fullWidth} /> : null}

        <AppText variant="body12" color={colors.text.muted} align="center">
          {copy.footnote}
        </AppText>
        <View style={styles.fullWidth}>
          <Button title={copy.dismiss} onPress={onDismiss} />
        </View>
      </Animated.View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  scrim: { backgroundColor: colors.overlay.scrim },
  sheet: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    alignItems: 'center',
    gap: spacing.xl,
    paddingTop: spacing.md,
    paddingHorizontal: spacing.xxl,
    borderTopLeftRadius: radii.xxl,
    borderTopRightRadius: radii.xxl,
    backgroundColor: colors.surface,
    ...shadows.card,
  },
  handle: { width: 40, height: 4, borderRadius: radii.full, backgroundColor: colors.border.default },
  spark: {
    position: 'absolute',
    top: -2,
    right: -6,
    width: 32,
    height: 32,
    borderRadius: radii.full,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 3,
    borderColor: colors.surface,
    backgroundColor: colors.tone.info.background,
  },
  intro: { width: '100%', alignItems: 'center', gap: spacing.sm },
  badge: { alignSelf: 'center' },
  highlights: {
    width: '100%',
    gap: spacing.md,
    padding: spacing.lg,
    borderRadius: radii.lg,
    backgroundColor: colors.background,
  },
  highlight: { flexDirection: 'row', alignItems: 'center', gap: spacing.md },
  check: {
    width: 24,
    height: 24,
    borderRadius: radii.full,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.tone.success.background,
  },
  highlightText: { flex: 1 },
  fullWidth: { width: '100%' },
});

export default ComingSoonSheet;
