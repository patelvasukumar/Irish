
/** Irish settings and system configuration dashboard. */

import Ionicons from '@expo/vector-icons/Ionicons';
import Constants from 'expo-constants';
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  Banner,
  Button,
  Card,
  colors,
  font,
  Muted,
  platform,
  Row,
  Screen,
  spacing,
  radius,
  TextField,
} from '@common/dependent';

import { ApiClient } from '../../services/dependent/api';
import { BackWhenOpenedByLink } from './HeaderParts';
import { useSettings } from '../../services/dependent/settings';
import { isValidUrl } from '../../services/independent/format';
import type { Health } from '../../services/independent/types';

type IconName = React.ComponentProps<typeof Ionicons>['name'];

export default function SettingsScreen() {
  const { apiUrl } = useSettings();

  return <SettingsForm key={apiUrl} />;
}

function SettingsForm() {
  const { apiUrl, defaultApiUrl, setApiUrl } =
    useSettings();

  const [url, setUrl] = useState(apiUrl);

  const [health, setHealth] =
    useState<Health | null>(null);

  const [error, setError] =
    useState<string | null>(null);

  const [testing, setTesting] = useState(true);

  const [testedAddress, setTestedAddress] =
    useState(apiUrl);

  const normalize = (address: string) =>
    address.trim().replace(/\/+$/, '');

  // Test the backend connection.

  const test = async (address = url) => {
    setTesting(true);
    setError(null);
    setHealth(null);

    const cleanAddress = normalize(address);

    setTestedAddress(cleanAddress);

    try {
      const result = await new ApiClient(
        cleanAddress
      ).health();

      setHealth(result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setTesting(false);
    }
  };

  // Check the saved address when the screen opens.

  useEffect(() => {
    let cancelled = false;

    new ApiClient(apiUrl)
      .health()
      .then((h) => {
        if (!cancelled) setHealth(h);
      })
      .catch((e) => {
        if (!cancelled) {
          setError((e as Error).message);
        }
      })
      .finally(() => {
        if (!cancelled) setTesting(false);
      });

    return () => {
      cancelled = true;
    };
  }, [apiUrl]);

  const addressChanged =
    normalize(url) !== normalize(apiUrl);

  const currentResult =
    normalize(url) === testedAddress;

  const connected =
    !!health && currentResult && !testing;

  const failed =
    !!error && currentResult && !testing;

  const connectionLabel = testing
    ? 'Checking connection'
    : connected
      ? 'Connected'
      : failed
        ? 'Not connected'
        : 'Connection not tested';

  const connectionColor = connected
    ? '#6EE7B7'
    : failed
      ? '#FCA5A5'
      : '#FCD34D';

  return (
    <Screen
      title="Settings"
      subtitle="Manage your backend connection and AI system configuration."
    >
      <BackWhenOpenedByLink to="/" label="Back to Irish" />

      {/* Settings welcome banner */}

      <View style={styles.hero}>
        <View style={styles.heroIcon}>
          <Ionicons
            name="settings-outline"
            size={34}
            color="#6EE7B7"
          />
        </View>

        <Text style={styles.eyebrow}>
          YOUR CAREER WORKSPACE
        </Text>

        <Text style={styles.heroTitle}>
          Make Irish work for you.
        </Text>

        <Text style={styles.heroSubtitle}>
          Manage your application environment,
          monitor AI components and configure your
          backend connection.
        </Text>

        <View style={styles.connectionBadge}>
          <View
            style={[
              styles.statusDot,
              { backgroundColor: connectionColor },
            ]}
          />

          <Text
            style={[
              styles.connectionText,
              { color: connectionColor },
            ]}
          >
            {connectionLabel}
          </Text>
        </View>
      </View>

      {/* System overview */}

      <View style={styles.statsRow}>
        <OverviewCard
          label="Backend connection"
          value={
            testing
              ? 'Checking'
              : connected
                ? 'Connected'
                : failed
                  ? 'Offline'
                  : 'Not tested'
          }
          icon="server-outline"
          color={
            connected
              ? colors.primaryDark
              : failed
                ? colors.danger
                : colors.warning
          }
        />

        <OverviewCard
          label="AI provider"
          value={
            connected && health
              ? health.llm.provider
              : 'Unavailable'
          }
          icon="sparkles-outline"
        />

        <OverviewCard
          label="Current platform"
          value={platform.name}
          icon="desktop-outline"
        />
      </View>

      {/* Backend configuration */}

      <Card
        title="Backend configuration"
        subtitle="Connect Irish to your local backend server"
        icon="server-outline"
      >
        <View style={styles.addressBox}>
          <View style={styles.componentIcon}>
            <Ionicons
              name="link-outline"
              size={24}
              color={colors.primaryDark}
            />
          </View>

          <View style={{ flex: 1, minWidth: 120, gap: 4 }}>
            <Text style={styles.componentTitle}>
              Saved backend address
            </Text>

            <Text
              style={styles.addressText}
              selectable
            >
              {apiUrl}
            </Text>
          </View>
        </View>

        <TextField
          label="Backend server URL"
          value={url}
          onChangeText={setUrl}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          placeholder={defaultApiUrl}
          error={
            url && !isValidUrl(url)
              ? 'Enter a valid URL such as http://localhost:8000'
              : null
          }
          hint={`Default for ${platform.name}: ${defaultApiUrl}`}
        />

        {addressChanged && (
          <View style={styles.notice}>
            <Ionicons
              name="information-circle-outline"
              size={22}
              color={colors.warning}
            />

            <View style={{ flex: 1 }}>
              <Text style={styles.noticeText}>
                You have unsaved changes to the
                backend address.
              </Text>
            </View>
          </View>
        )}

        <Row>
          <Button
            title="Test connection"
            variant="secondary"
            icon="pulse-outline"
            loading={testing}
            disabled={!isValidUrl(url) || testing}
            onPress={() => test()}
          />

          <Button
            title="Save settings"
            icon="save-outline"
            disabled={
              !isValidUrl(url) ||
              !addressChanged ||
              testing
            }
            onPress={() => setApiUrl(url)}
          />

          <Button
            title="Use default"
            variant="ghost"
            icon="refresh-outline"
            disabled={testing}
            onPress={() => {
              setUrl(defaultApiUrl);
              void setApiUrl(null);

              if (apiUrl === defaultApiUrl) {
                void test(defaultApiUrl);
              }
            }}
          />
        </Row>

        {platform.name !== 'web' && (
          <View style={styles.infoBox}>
            <Ionicons
              name="phone-portrait-outline"
              size={24}
              color={colors.primaryDark}
            />

            <View style={{ flex: 1 }}>
              <Muted>
                On a phone, start the backend with
                --host 0.0.0.0 and use your laptop’s
                Wi-Fi address. Both devices must be
                on the same network.
              </Muted>
            </View>
          </View>
        )}
      </Card>

      {/* Connection result */}

      {failed && (
        <Banner
          tone="danger"
          title="Backend connection failed"
          message={error ?? 'Unable to reach the backend.'}
        />
      )}

      {connected && health && (
        <View style={styles.successBox}>
          <Ionicons
            name="checkmark-circle"
            size={30}
            color={colors.primaryDark}
          />

          <View style={{ flex: 1, gap: 4 }}>
            <Text style={styles.successTitle}>
              Connection successful
            </Text>

            <Muted>
              {health.app} backend is responding
              at {testedAddress}.
            </Muted>
          </View>
        </View>
      )}

      {/* AI configuration */}

      {connected && health && (
        <>
          <Card
            title="AI model configuration"
            subtitle="Current text generation provider and model"
            icon="sparkles-outline"
          >
            <View style={styles.modelCard}>
              <View style={styles.modelIcon}>
                <Ionicons
                  name="hardware-chip-outline"
                  size={32}
                  color="#6EE7B7"
                />
              </View>

              <View style={{ flex: 1, minWidth: 140, gap: 5 }}>
                <Text style={styles.modelLabel}>
                  CONFIGURED AI PROVIDER
                </Text>

                <Text style={styles.modelName}>
                  {health.llm.provider}
                </Text>

                <Text style={styles.modelDescription}>
                  {health.llm.model}
                </Text>
              </View>
            </View>

            <Status
              label="C2 Text generation"
              value={`${health.llm.provider} - ${health.llm.model}`}
              icon="chatbubble-ellipses-outline"
            />

            <Status
              label="Offline fallback"
              value={
                health.llm_fallback_to_stub
                  ? 'On'
                  : 'Off'
              }
              icon="cloud-offline-outline"
            />

            <View style={styles.infoBox}>
              <Ionicons
                name="information-circle-outline"
                size={24}
                color={colors.primaryDark}
              />

              <View style={{ flex: 1, gap: 4 }}>
                <Text style={styles.componentTitle}>
                  Changing the AI model
                </Text>

                <Muted>
                  Change the AI provider or model in
                  configuration/settings.py or the
                  .env file, then restart the backend.
                </Muted>
              </View>
            </View>
          </Card>

          {/* System components */}

          <Card
            title="System components"
            subtitle="Live information returned by the backend health endpoint"
            icon="layers-outline"
          >
            <Status
              label="C3 Image recognition"
              value={health.ocr}
              icon="scan-outline"
              warn={health.ocr === 'not installed'}
            />

            <Status
              label="C4 Skill graph"
              value={health.graph}
              icon="git-network-outline"
            />

            <Status
              label="C5 Database"
              value={health.database}
              icon="server-outline"
            />

            {health.email_sorting ? (
              <Status
                label="C7 Email sorting"
                value={health.email_sorting}
                icon="funnel-outline"
              />
            ) : null}

            {health.mailbox ? (
              <Status
                label="C7 Mailbox"
                value={health.mailbox}
                icon="mail-outline"
              />
            ) : null}

            {health.embeddings ? (
              <Status
                label="Semantic match"
                value={health.embeddings}
                icon="analytics-outline"
              />
            ) : null}

            <Muted>
              Component values reflect the backend
              configuration and reported status.
            </Muted>
          </Card>
        </>
      )}

      {/* Configuration unavailable */}

      {!connected && !testing && (
        <Card
          title="AI and system components"
          icon="hardware-chip-outline"
        >
          <View style={styles.emptyState}>
            <View style={styles.emptyIcon}>
              <Ionicons
                name="cloud-offline-outline"
                size={34}
                color={colors.textMuted}
              />
            </View>

            <Text style={styles.emptyTitle}>
              System information unavailable
            </Text>

            <Text style={styles.emptyDescription}>
              Test your backend connection to view
              AI provider and system component details.
            </Text>

            <Button
              title="Test connection"
              variant="secondary"
              icon="pulse-outline"
              disabled={!isValidUrl(url)}
              onPress={() => test()}
            />
          </View>
        </Card>
      )}

      {/* About Irish */}

      <Card
        title="About Irish"
        subtitle="Application and project information"
        icon="information-circle-outline"
      >
        <View style={styles.aboutHeader}>
          <View style={styles.brandIcon}>
            <Text style={styles.brandLetter}>
              I
            </Text>
          </View>

          <View style={{ flex: 1, minWidth: 140, gap: 5 }}>
            <Text style={styles.aboutTitle}>
              Irish
            </Text>

            <Text style={styles.aboutSubtitle}>
              AI-Powered Career Assistant
            </Text>

            <View style={styles.versionBadge}>
              <Text style={styles.versionText}>
                Version {Constants.expoConfig?.version ?? 'Unknown'}
              </Text>
            </View>
          </View>
        </View>

        <Status
          label="Application"
          value="Irish"
          icon="apps-outline"
        />

        <Status
          label="Platform"
          value={platform.name}
          icon="desktop-outline"
        />

        <Status
          label="Project"
          value="CST8327 Group #1"
          icon="people-outline"
        />

        <View style={styles.projectInfo}>
          <Text style={styles.projectTitle}>
            AI-Powered Resume Tailoring and Job
            Application Agent
          </Text>

          <Muted>
            Designed to help users personalize
            resumes, discover matching skills and
            organize their job application journey.
          </Muted>
        </View>
      </Card>

      <View style={styles.footer}>
        <Text style={styles.footerTitle}>
          Irish Career Workspace
        </Text>

        <Muted>
          AI-powered resume and application management
        </Muted>
      </View>
    </Screen>
  );
}

/** Reusable overview statistic card. */

function OverviewCard({
  label,
  value,
  icon,
  color,
}: {
  label: string;
  value: string;
  icon: IconName;
  color?: string;
}) {
  return (
    <View style={styles.stat}>
      <View style={styles.statIcon}>
        <Ionicons
          name={icon}
          size={25}
          color={color ?? colors.primaryDark}
        />
      </View>

      <Text
        style={[
          styles.statValue,
          color ? { color } : undefined,
        ]}
      >
        {value}
      </Text>

      <Text style={styles.statLabel}>
        {label}
      </Text>
    </View>
  );
}

/** Reusable component information row. */

function Status({
  label,
  value,
  icon,
  warn,
}: {
  label: string;
  value: string;
  icon: IconName;
  warn?: boolean;
}) {
  return (
    <View style={styles.statusRow}>
      <View
        style={[
          styles.componentIcon,
          warn && {
            backgroundColor: colors.warningSoft,
          },
        ]}
      >
        <Ionicons
          name={icon}
          size={23}
          color={
            warn
              ? colors.warning
              : colors.primaryDark
          }
        />
      </View>

      <View style={styles.statusInfo}>
        <Text style={styles.componentTitle}>
          {label}
        </Text>

        <Text
          style={[
            styles.componentValue,
            warn && { color: colors.warning },
          ]}
          selectable
        >
          {value}
        </Text>
      </View>

      {warn && (
        <Ionicons
          name="warning-outline"
          size={22}
          color={colors.warning}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  hero: {
    backgroundColor: colors.sidebar,
    padding: spacing.xxl,
    borderRadius: radius.lg,
    gap: spacing.md,
  },

  heroIcon: {
    width: 64,
    height: 64,
    borderRadius: radius.lg,
    backgroundColor: colors.sidebarActive,
    alignItems: 'center',
    justifyContent: 'center',
  },

  eyebrow: {
    color: '#6EE7B7',
    fontSize: font.tiny,
    fontWeight: '700',
    letterSpacing: 1.5,
  },

  heroTitle: {
    color: '#FFFFFF',
    fontSize: font.title,
    fontWeight: '800',
  },

  heroSubtitle: {
    color: '#B6CEC5',
    fontSize: font.body,
    lineHeight: 24,
  },

  connectionBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: spacing.sm,
    backgroundColor: colors.sidebarActive,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },

  statusDot: {
    width: 9,
    height: 9,
    borderRadius: 5,
  },

  connectionText: {
    fontSize: font.small,
    fontWeight: '700',
  },

  statsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },

  stat: {
    flex: 1,
    minWidth: 150,
    padding: spacing.lg,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.sm,
  },

  statIcon: {
    width: 48,
    height: 48,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },

  statValue: {
    color: colors.text,
    fontSize: font.h2,
    fontWeight: '800',
    textTransform: 'capitalize',
  },

  statLabel: {
    color: colors.textMuted,
    fontSize: font.small,
    fontWeight: '500',
  },

  addressBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.lg,
    borderRadius: radius.md,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
  },

  addressText: {
    color: colors.primaryDark,
    fontSize: font.body,
    fontWeight: '600',
  },

  componentIcon: {
    width: 48,
    height: 48,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },

  componentTitle: {
    color: colors.text,
    fontSize: font.body,
    fontWeight: '700',
  },

  componentValue: {
    color: colors.textMuted,
    fontSize: font.small,
    lineHeight: 20,
  },

  notice: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    backgroundColor: colors.warningSoft,
    borderRadius: radius.md,
    padding: spacing.md,
  },

  noticeText: {
    color: colors.warning,
    fontSize: font.small,
    fontWeight: '600',
  },

  successBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    backgroundColor: colors.primaryTint,
    borderRadius: radius.lg,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.primarySoft,
  },

  successTitle: {
    color: colors.primaryDark,
    fontSize: font.h3,
    fontWeight: '800',
  },

  modelCard: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    backgroundColor: colors.sidebar,
    borderRadius: radius.lg,
    padding: spacing.lg,
    gap: spacing.lg,
  },

  modelIcon: {
    width: 64,
    height: 64,
    borderRadius: radius.md,
    backgroundColor: colors.sidebarActive,
    alignItems: 'center',
    justifyContent: 'center',
  },

  modelLabel: {
    color: '#6EE7B7',
    fontSize: font.tiny,
    fontWeight: '700',
    letterSpacing: 1,
  },

  modelName: {
    color: '#FFFFFF',
    fontSize: font.title,
    fontWeight: '800',
    textTransform: 'capitalize',
  },

  modelDescription: {
    color: '#B6CEC5',
    fontSize: font.body,
  },

  statusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    backgroundColor: colors.background,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
  },

  statusInfo: {
    flex: 1,
    minWidth: 120,
    gap: 5,
  },

  infoBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    backgroundColor: colors.primaryTint,
    borderRadius: radius.md,
  },

  emptyState: {
    alignItems: 'center',
    padding: spacing.xl,
    backgroundColor: colors.background,
    borderRadius: radius.md,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.border,
    gap: spacing.md,
  },

  emptyIcon: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },

  emptyTitle: {
    color: colors.text,
    fontSize: font.h3,
    fontWeight: '700',
    textAlign: 'center',
  },

  emptyDescription: {
    color: colors.textMuted,
    fontSize: font.small,
    textAlign: 'center',
    lineHeight: 20,
  },

  aboutHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.lg,
    paddingVertical: spacing.md,
  },

  brandIcon: {
    width: 80,
    height: 80,
    backgroundColor: colors.primaryDark,
    borderRadius: radius.lg,
    alignItems: 'center',
    justifyContent: 'center',
  },

  brandLetter: {
    color: '#FFFFFF',
    fontSize: 42,
    fontWeight: '800',
  },

  aboutTitle: {
    color: colors.text,
    fontSize: font.title,
    fontWeight: '800',
  },

  aboutSubtitle: {
    color: colors.textMuted,
    fontSize: font.body,
  },

  versionBadge: {
    alignSelf: 'flex-start',
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radius.pill,
    backgroundColor: colors.primarySoft,
  },

  versionText: {
    color: colors.primaryDark,
    fontSize: font.tiny,
    fontWeight: '700',
  },

  projectInfo: {
    backgroundColor: colors.primaryTint,
    padding: spacing.lg,
    borderRadius: radius.md,
    gap: spacing.sm,
  },

  projectTitle: {
    color: colors.primaryDark,
    fontSize: font.body,
    fontWeight: '700',
    lineHeight: 22,
  },

  footer: {
    alignItems: 'center',
    padding: spacing.lg,
    gap: spacing.xs,
  },

  footerTitle: {
    color: colors.primaryDark,
    fontSize: font.body,
    fontWeight: '700',
  },
});
