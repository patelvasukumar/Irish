/**
 * Button component with primary, secondary, ghost and danger variants, an optional icon and a loading state.
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  PressableProps,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { colors, font, radius, spacing } from './theme';

export type ButtonVariant =
  | 'primary'
  | 'secondary'
  | 'ghost'
  | 'danger';

export interface ButtonProps
  extends Omit<PressableProps, 'children' | 'style'> {
  title: string;
  variant?: ButtonVariant;
  icon?: keyof typeof Ionicons.glyphMap;
  loading?: boolean;
  small?: boolean;
  fullWidth?: boolean;
}

const variantStyles: Record<
  ButtonVariant,
  {
    bg: string;
    fg: string;
    border: string;
    pressed: string;
    hover: string;
  }
> = {
  primary: {
    bg: colors.primaryDark,
    fg: colors.textOnPrimary,
    border: colors.primaryDark,
    pressed: '#065C3D',
    hover: '#096C48',
  },

  secondary: {
    bg: colors.primaryTint,
    fg: colors.primaryDark,
    border: colors.primarySoft,
    pressed: colors.primarySoft,
    hover: '#DDF8EB',
  },

  ghost: {
    bg: 'transparent',
    fg: colors.primaryDark,
    border: 'transparent',
    pressed: colors.primarySoft,
    hover: colors.primaryTint,
  },

  danger: {
    bg: colors.dangerSoft,
    fg: '#B91C1C',
    border: '#FECACA',
    pressed: '#FECACA',
    hover: '#FDD5D5',
  },
};

export function Button({
  title,
  variant = 'primary',
  icon,
  loading,
  small,
  fullWidth,
  disabled,
  onHoverIn,
  onHoverOut,
  onFocus,
  onBlur,
  ...rest
}: ButtonProps) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);

  const v = variantStyles[variant];
  const isDisabled = !!(disabled || loading);

  return (
    <Pressable
      {...rest}
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{
        disabled: isDisabled,
        busy: !!loading,
      }}
      disabled={isDisabled}
      onHoverIn={(event) => {
        setHovered(true);
        onHoverIn?.(event);
      }}
      onHoverOut={(event) => {
        setHovered(false);
        onHoverOut?.(event);
      }}
      onFocus={(event) => {
        setFocused(true);
        onFocus?.(event);
      }}
      onBlur={(event) => {
        setFocused(false);
        onBlur?.(event);
      }}
      style={({ pressed }) => [
        styles.base,

        small && styles.small,

        fullWidth && styles.fullWidth,

        {
          backgroundColor: isDisabled
            ? colors.border
            : pressed
              ? v.pressed
              : hovered
                ? v.hover
                : v.bg,

          borderColor: isDisabled
            ? colors.border
            : focused
              ? colors.accent
              : v.border,
        },

        variant === 'primary' &&
          !isDisabled &&
          styles.primaryShadow,

        pressed &&
          !isDisabled &&
          styles.pressed,

        focused &&
          !isDisabled &&
          styles.focused,
      ]}
    >
      <View style={styles.row}>
        {loading ? (
          <ActivityIndicator
            size="small"
            color={colors.textMuted}
          />
        ) : icon ? (
          <Ionicons
            name={icon}
            size={small ? 16 : 19}
            color={
              isDisabled
                ? colors.textMuted
                : v.fg
            }
          />
        ) : null}

        <Text
          style={[
            styles.label,
            small && styles.labelSmall,
            {
              color: isDisabled
                ? colors.textMuted
                : v.fg,
            },
          ]}
          numberOfLines={1}
        >
          {title}
        </Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: 48,
    paddingHorizontal: spacing.xl,
    paddingVertical: spacing.sm,
    borderRadius: radius.md,
    borderWidth: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },

  small: {
    minHeight: 44,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
  },

  fullWidth: {
    alignSelf: 'stretch',
  },

  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    maxWidth: '100%',
  },

  label: {
    fontSize: font.body,
    fontWeight: '600',
    letterSpacing: 0.2,
    flexShrink: 1,
  },

  labelSmall: {
    fontSize: font.small,
  },

  primaryShadow: {
    shadowColor: '#087A50',
    shadowOpacity: 0.15,
    shadowRadius: 8,
    shadowOffset: {
      width: 0,
      height: 3,
    },
    elevation: 2,
  },

  pressed: {
    transform: [{ scale: 0.98 }],
  },

  focused: {
    borderWidth: 2,
  },
});