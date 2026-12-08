/**
 * Card container with an optional title, subtitle, icon, action, step and done markers.
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useState } from 'react';
import {
  Pressable,
  StyleSheet,
  Text,
  View,
  ViewProps,
} from 'react-native';

import { colors, font, radius, shadow, spacing } from './theme';

export interface CardProps extends ViewProps {
  title?: string;
  subtitle?: string;
  icon?: keyof typeof Ionicons.glyphMap;
  action?: React.ReactNode;
  onPress?: () => void;
  step?: number;
  done?: boolean;
}

export function Card({
  title,
  subtitle,
  icon,
  action,
  onPress,
  step,
  done,
  style,
  children,
  ...rest
}: CardProps) {
  const [hovered, setHovered] = useState(false);

  const header =
    title || action || subtitle ? (
      <View style={styles.header}>
        {step !== undefined ? (
          <View style={[styles.step, done && styles.stepDone]}>
            {done ? (
              <Ionicons
                name="checkmark"
                size={20}
                color={colors.textOnPrimary}
              />
            ) : (
              <Text style={styles.stepText}>{step}</Text>
            )}
          </View>
        ) : icon ? (
          <View style={styles.iconBox}>
            <Ionicons
              name={icon}
              size={23}
              color={colors.primaryDark}
            />
          </View>
        ) : null}

        <View style={styles.titleBox}>
          {title ? (
            <Text style={styles.title}>{title}</Text>
          ) : null}

          {subtitle ? (
            <Text style={styles.subtitle}>{subtitle}</Text>
          ) : null}
        </View>

        {action}
      </View>
    ) : null;

  const body = (
    <>
      {header}
      {children}
    </>
  );

  if (onPress) {
    return (
      <Pressable
        accessibilityRole="button"
        onPress={onPress}
        onHoverIn={() => setHovered(true)}
        onHoverOut={() => setHovered(false)}
        style={({ pressed }) => [
          styles.card,
          hovered && styles.hovered,
          pressed && styles.pressed,
          style as object,
        ]}
        {...rest}
      >
        {body}
      </Pressable>
    );
  }

  return (
    <View style={[styles.card, style]} {...rest}>
      {body}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.xl,
    gap: spacing.lg,
    ...shadow,
  },

  hovered: {
    borderColor: colors.primary,
    shadowOpacity: 0.12,
    shadowRadius: 20,
  },

  pressed: {
    backgroundColor: colors.primaryTint,
  },

  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    flexWrap: 'wrap',
  },

  titleBox: {
    flex: 1,
    minWidth: 120,
    gap: 5,
  },

  title: {
    fontSize: font.h2,
    fontWeight: '700',
    color: colors.text,
    letterSpacing: -0.4,
  },

  subtitle: {
    fontSize: font.small,
    color: colors.textMuted,
    lineHeight: 20,
  },

  iconBox: {
    width: 46,
    height: 46,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },

  step: {
    width: 40,
    height: 40,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    borderWidth: 1,
    borderColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },

  stepDone: {
    backgroundColor: colors.primaryDark,
    borderColor: colors.primaryDark,
  },

  stepText: {
    color: colors.primaryDark,
    fontSize: 17,
    fontWeight: '700',
  },
});