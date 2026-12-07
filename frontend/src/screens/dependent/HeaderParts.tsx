import Ionicons from '@expo/vector-icons/Ionicons';
import { router, Stack, useFocusEffect, useNavigation } from 'expo-router';
import React, { useCallback, useState } from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { colors, font, spacing } from '@common/dependent';

const logo = require('../../../assets/images/logo.png');

export function HeaderBrand() {
  return (
    <View style={styles.brand} accessibilityRole="header">
      <Image source={logo} style={styles.logo} accessibilityLabel="Irish logo" />
      <Text style={styles.name}>Irish</Text>
    </View>
  );
}

export function SettingsButton() {
  return (
    <Pressable
      onPress={() => router.push('/settings')}
      hitSlop={10}
      accessibilityRole="button"
      accessibilityLabel="Settings"
      style={styles.settings}
    >
      <Ionicons name="settings-outline" size={22} color={colors.text} />
    </Pressable>
  );
}

/**
 * Back arrow for a page opened straight from its link (a refreshed browser tab
 * or a deep link): there is no page to go back to, so it goes to `to` instead.
 */
export function BackTo({ to, label }: { to: '/tracker' | '/'; label: string }) {
  return (
    <Pressable
      onPress={() => router.replace(to)}
      hitSlop={10}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={styles.back}
    >
      <Ionicons name="arrow-back" size={22} color={colors.primaryDark} />
    </Pressable>
  );
}

/** Put on a page that can be opened straight from its link: adds BackTo when there is no history. */
export function BackWhenOpenedByLink({ to, label }: { to: '/tracker' | '/'; label: string }) {
  const navigation = useNavigation();
  const [noHistory, setNoHistory] = useState(false);
  useFocusEffect(
    useCallback(() => {
      setNoHistory(!navigation.canGoBack());
    }, [navigation]),
  );
  return noHistory ? <Stack.Screen options={{ headerLeft: () => <BackTo to={to} label={label} /> }} /> : null;
}

const styles = StyleSheet.create({
  back: { paddingHorizontal: spacing.lg },
  brand: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  logo: { width: 30, height: 30, borderRadius: 8 },
  name: { fontSize: font.h2, fontWeight: '800', color: colors.text, letterSpacing: 0.3 },
  settings: { paddingHorizontal: spacing.lg },
});
