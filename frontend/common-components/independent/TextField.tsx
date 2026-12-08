/**
 * Text input with a label, hint, error message, and single-line or multi-line modes.
 */
import React, { useState } from 'react';
import {
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  View,
} from 'react-native';

import { colors, font, radius, spacing } from './theme';

export interface TextFieldProps extends TextInputProps {
  label?: string;
  hint?: string;
  error?: string | null;
  lines?: number;
}

export function TextField({
  label,
  hint,
  error,
  lines,
  multiline,
  style,
  onFocus,
  onBlur,
  editable,
  ...rest
}: TextFieldProps) {
  const [focused, setFocused] = useState(false);

  const isMulti = multiline || (lines ?? 1) > 1;
  const isDisabled = editable === false;

  return (
    <View style={styles.wrap}>
      {label ? (
        <Text style={styles.label}>{label}</Text>
      ) : null}

      <TextInput
        placeholderTextColor={colors.textMuted}
        selectionColor={colors.primary}
        multiline={isMulti}
        editable={editable}
        textAlignVertical={isMulti ? 'top' : 'center'}
        accessibilityLabel={label}
        onFocus={(event) => {
          setFocused(true);
          onFocus?.(event);
        }}
        onBlur={(event) => {
          setFocused(false);
          onBlur?.(event);
        }}
        style={[
          styles.input,

          isMulti && {
            minHeight: 22 * (lines ?? 4) + spacing.md * 2,
          },

          focused && styles.inputFocused,

          !!error && styles.inputError,

          isDisabled && styles.inputDisabled,

          style,
        ]}
        {...rest}
      />

      {error ? (
        <Text style={styles.error}>{error}</Text>
      ) : hint ? (
        <Text style={styles.hint}>{hint}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    gap: spacing.sm,
    flexGrow: 1,
    minWidth: 0,
  },

  label: {
    fontSize: font.small,
    fontWeight: '600',
    color: colors.text,
    letterSpacing: 0.2,
  },

  input: {
    borderWidth: 1.5,
    borderColor: colors.border,
    borderRadius: radius.md,
    backgroundColor: '#F8FAF9',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.md,
    fontSize: font.body,
    color: colors.text,
    minHeight: 52,
    lineHeight: 22,
  },

  inputFocused: {
    borderColor: colors.primary,
    backgroundColor: colors.surface,
    shadowColor: colors.primary,
    shadowOpacity: 0.10,
    shadowRadius: 5,
    shadowOffset: {
      width: 0,
      height: 0,
    },
  },

  inputError: {
    borderColor: colors.danger,
    backgroundColor: '#FFF8F8',
  },

  inputDisabled: {
    backgroundColor: colors.border,
    opacity: 0.75,
  },

  hint: {
    fontSize: font.tiny,
    color: colors.textMuted,
    lineHeight: 18,
  },

  error: {
    fontSize: font.small,
    color: colors.danger,
    fontWeight: '500',
    lineHeight: 18,
  },
});