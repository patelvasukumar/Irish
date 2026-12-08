/**
 * Tab navigation for the five main screens: Tailor, Tracker, Logins, Profile and History.
 * A sidebar on wide web screens and a bottom tab bar on phones and narrow windows.
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import { Tabs, router } from 'expo-router';
import React from 'react';
import {
  Image,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  useWindowDimensions,
} from 'react-native';

import { colors } from '@common/dependent';

import {
  HeaderBrand,
  SettingsButton,
} from '../../screens/dependent/HeaderParts';

type IconName = keyof typeof Ionicons.glyphMap;

const logo = require('../../../assets/images/logo.png');

const TABS: {
  name: string;
  title: string;
  mobileTitle: string;
  icon: IconName;
  iconActive: IconName;
}[] = [
  {
    name: 'index',
    title: 'Tailor Resume',
    mobileTitle: 'Tailor',
    icon: 'sparkles-outline',
    iconActive: 'sparkles',
  },
  {
    name: 'tracker',
    title: 'Job Tracker',
    mobileTitle: 'Tracker',
    icon: 'briefcase-outline',
    iconActive: 'briefcase',
  },
  {
    name: 'credentials',
    title: 'Company Logins',
    mobileTitle: 'Logins',
    icon: 'key-outline',
    iconActive: 'key',
  },
  {
    name: 'profile',
    title: 'My Profile',
    mobileTitle: 'Profile',
    icon: 'person-outline',
    iconActive: 'person',
  },
  {
    name: 'history',
    title: 'History',
    mobileTitle: 'History',
    icon: 'folder-open-outline',
    iconActive: 'folder-open',
  },
];

export default function TabLayout() {
  const { width } = useWindowDimensions();

  const isDesktop =
    Platform.OS === 'web' && width >= 1024;

  return (
    <Tabs
      tabBar={(props) => {
        if (!isDesktop) {
          return <MobileTabBar {...props} />;
        }

        return (
          <View style={styles.sidebar}>
            <View style={styles.brand}>
              <Image source={logo} style={styles.logo} />

              <View>
                <Text style={styles.brandName}>Irish</Text>
                <Text style={styles.brandSubtitle}>
                  AI Career Assistant
                </Text>
              </View>
            </View>

            <View style={styles.separator} />

            <Text style={styles.sectionLabel}>
              WORKSPACE
            </Text>

            <View style={styles.navigation}>
              {props.state.routes.map((route, index) => {
                const tab = TABS.find(
                  (item) => item.name === route.name
                );

                if (!tab) return null;

                const focused = props.state.index === index;

                const onPress = () => {
  if (!focused) {
    switch (route.name) {
      case 'index':
        router.navigate('/');
        break;
      case 'tracker':
        router.navigate('/tracker');
        break;
      case 'credentials':
        router.navigate('/credentials');
        break;
      case 'profile':
        router.navigate('/profile');
        break;
      case 'history':
        router.navigate('/history');
        break;
    }
  }
};

                return (
                  <Pressable
                    key={route.key}
                    accessibilityRole="button"
                    accessibilityLabel={tab.title}
                    accessibilityState={{
                      selected: focused,
                    }}
                    onPress={onPress}
                    style={({ pressed }) => [
                      styles.navItem,
                      focused && styles.navItemActive,
                      pressed && styles.navItemPressed,
                    ]}
                  >
                    <Ionicons
                      name={
                        focused
                          ? tab.iconActive
                          : tab.icon
                      }
                      size={22}
                      color={
                        focused
                          ? '#6EE7B7'
                          : '#B6CEC5'
                      }
                    />

                    <Text
                      style={[
                        styles.navText,
                        focused && styles.navTextActive,
                      ]}
                    >
                      {tab.title}
                    </Text>

                    {focused && (
                      <View style={styles.activeDot} />
                    )}
                  </Pressable>
                );
              })}
            </View>

            <View style={styles.bottomSection}>
              <View style={styles.separator} />

              <Text style={styles.sectionLabel}>
                PREFERENCES
              </Text>

              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Settings"
                onPress={() => router.push('/settings')}
                style={styles.navItem}
              >
                <Ionicons
                  name="settings-outline"
                  size={22}
                  color="#B6CEC5"
                />

                <Text style={styles.navText}>
                  Settings
                </Text>
              </Pressable>

              <View style={styles.footer}>
                <View style={styles.footerIcon}>
                  <Ionicons
                    name="sparkles"
                    size={18}
                    color="#6EE7B7"
                  />
                </View>

                <View style={{ flex: 1 }}>
                  <Text style={styles.footerTitle}>
                    Irish Workspace
                  </Text>

                  <Text style={styles.footerSubtitle}>
                    Your career, simplified.
                  </Text>
                </View>
              </View>
            </View>
          </View>
        );
      }}
      screenOptions={{
        tabBarPosition: isDesktop ? 'left' : 'bottom',

        tabBarActiveTintColor: colors.primaryDark,
        tabBarInactiveTintColor: colors.textMuted,

        headerStyle: {
          backgroundColor: colors.surface,
        },

        headerShadowVisible: false,

        headerTitle: () =>
          isDesktop ? (
            <View style={styles.headerBrand}>
              <Text style={styles.headerWorkspace}>
                Workspace
              </Text>

              <Ionicons
                name="chevron-forward"
                size={15}
                color={colors.textMuted}
              />

              <Text style={styles.headerTitle}>
                Irish
              </Text>
            </View>
          ) : (
            <HeaderBrand />
          ),

        headerRight: () => <SettingsButton />,

        sceneStyle: {
          backgroundColor: colors.background,
        },
      }}
    >
      {TABS.map((tab) => (
        <Tabs.Screen
          key={tab.name}
          name={tab.name}
          options={{
            title: tab.mobileTitle,

            tabBarAccessibilityLabel: tab.title,

            tabBarIcon: ({ color, focused, size }) => (
              <Ionicons
                name={
                  focused
                    ? tab.iconActive
                    : tab.icon
                }
                size={size}
                color={String(color)}
              />
            ),
          }}
        />
      ))}
    </Tabs>
  );
}

type MobileTabBarProps = Parameters<
  NonNullable<
    React.ComponentProps<typeof Tabs>['tabBar']
  >
>[0];

function MobileTabBar({
  state,
  insets,
}: MobileTabBarProps) {
  return (
    <View
      style={[
        styles.mobileBar,
        {
          paddingBottom: Math.max(insets.bottom, 10),
        },
      ]}
    >
      {state.routes.map((route, index) => {
        const tab = TABS.find(
          (item) => item.name === route.name
        );

        if (!tab) return null;

        const focused = state.index === index;

        return (
          <Pressable
            key={route.key}
            accessibilityRole="button"
            accessibilityLabel={tab.title}
            accessibilityState={{ selected: focused }}
            style={styles.mobileItem}
            onPress={() => {
  if (!focused) {
    switch (route.name) {
      case 'index':
        router.navigate('/');
        break;
      case 'tracker':
        router.navigate('/tracker');
        break;
      case 'credentials':
        router.navigate('/credentials');
        break;
      case 'profile':
        router.navigate('/profile');
        break;
      case 'history':
        router.navigate('/history');
        break;
    }
  }
}}
          >
            <Ionicons
              name={
                focused ? tab.iconActive : tab.icon
              }
              size={23}
              color={
                focused
                  ? colors.primaryDark
                  : colors.textMuted
              }
            />

            <Text
              style={[
                styles.mobileLabel,
                focused && styles.mobileLabelActive,
              ]}
            >
              {tab.mobileTitle}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  sidebar: {
    width: 260,
    backgroundColor: '#102C25',
    paddingHorizontal: 18,
    paddingTop: 28,
    paddingBottom: 20,
    flex: 1,
    maxWidth: 260,
  },

  brand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 8,
    marginBottom: 28,
  },

  logo: {
    width: 46,
    height: 46,
    borderRadius: 12,
  },

  brandName: {
    fontSize: 28,
    fontWeight: '800',
    color: '#FFFFFF',
    letterSpacing: -0.5,
  },

  brandSubtitle: {
    fontSize: 11,
    color: '#9CB8AD',
    marginTop: 2,
  },

  separator: {
    height: 1,
    backgroundColor: '#345448',
    marginBottom: 22,
  },

  sectionLabel: {
    color: '#9CB8AD',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.5,
    paddingHorizontal: 12,
    marginBottom: 14,
  },

  navigation: {
    gap: 8,
  },

  navItem: {
    minHeight: 52,
    paddingHorizontal: 13,
    paddingVertical: 12,
    borderRadius: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },

  navItemActive: {
    backgroundColor: '#245B48',
  },

  navItemPressed: {
    backgroundColor: '#1D4437',
  },

  navText: {
    flex: 1,
    fontSize: 14,
    fontWeight: '500',
    color: '#B6CEC5',
  },

  navTextActive: {
    color: '#FFFFFF',
    fontWeight: '700',
  },

  activeDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
    backgroundColor: '#6EE7B7',
  },

  bottomSection: {
    marginTop: 'auto',
    paddingTop: 24,
  },

  footer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    padding: 12,
    marginTop: 24,
    backgroundColor: '#1B3B31',
    borderRadius: 12,
  },

  footerIcon: {
    width: 34,
    height: 34,
    borderRadius: 10,
    backgroundColor: '#245B48',
    alignItems: 'center',
    justifyContent: 'center',
  },

  footerTitle: {
    color: '#FFFFFF',
    fontSize: 12,
    fontWeight: '600',
  },

  footerSubtitle: {
    color: '#9CB8AD',
    fontSize: 10,
    marginTop: 3,
  },

  headerBrand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingLeft: 12,
  },

  headerWorkspace: {
    fontSize: 14,
    color: colors.textMuted,
  },

  headerTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
  },

  mobileBar: {
    flexDirection: 'row',
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: 10,
  },

  mobileItem: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
  },

  mobileLabel: {
    fontSize: 11,
    color: colors.textMuted,
    fontWeight: '500',
  },

  mobileLabelActive: {
    color: colors.primaryDark,
    fontWeight: '700',
  },
});