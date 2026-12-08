/**
 * Logins screen: lists saved company logins, and lets you add, edit or delete a login, and allow or stop Irish from applying on each site.
 */
/** Credential manager (C8, demo step 7). Passwords are never shown or sent back. */
import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useCallback, useState } from 'react';
import { StyleSheet, Switch, Text, View } from 'react-native';

import {
  Banner,
  Button,
  Card,
  colors,
  Dialog,
  EmptyState,
  font,
  Loading,
  Muted,
  Row,
  Screen,
  spacing,
  radius,
  TextField,
} from '@common/dependent';

import { useAction, useLoader } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import { isValidUrl, timeAgo } from '../../services/independent/format';
import type { Credential } from '../../services/independent/types';

export default function CredentialsScreen() {
  const api = useApi();
  const { busy, run } = useAction();

  const { data, setData, error, loading, reload } = useLoader(
    useCallback(() => api.credentials(), [api])
  );

  const [editing, setEditing] = useState<Credential | 'new' | null>(null);
  const [deleting, setDeleting] = useState<Credential | null>(null);

  const setPermission = async (c: Credential, value: boolean) => {
    const updated = await run(
      c.id,
      () => api.updateCredential(c.id, {
        permission_to_apply: value,
      }),
      value
        ? `Irish may now sign in and apply on ${c.company}`
        : `Permission removed for ${c.company}`,
    );

    if (updated) {
      setData((list) =>
        (list ?? []).map((x) =>
          x.id === c.id ? updated : x
        )
      );
    }
  };

  const remove = async () => {
    if (!deleting) return;

    const ok = await run(
      'delete',
      () => api.deleteCredential(deleting.id),
      'Login deleted'
    );

    if (ok) {
      setData((list) =>
        (list ?? []).filter((x) => x.id !== deleting.id)
      );

      setDeleting(null);
    }
  };

  return (
    <Screen
      title="Company Logins"
      subtitle="Manage your saved company accounts and application permissions."
      refreshing={loading && !!data}
      onRefresh={reload}
      actions={
        <Button
          title="Add company credential"
          icon="add"
          onPress={() => setEditing('new')}
        />
      }
    >
      {/* Welcome banner */}

      <View style={styles.hero}>
        <Ionicons
          name="shield-checkmark-outline"
          size={32}
          color="#6EE7B7"
        />

        <Text style={styles.eyebrow}>
          YOUR CAREER WORKSPACE
        </Text>

        <Text style={styles.heroTitle}>
          Your logins. Your control.
        </Text>

        <Text style={styles.heroSubtitle}>
          Manage company accounts and decide which sites
          Irish may access.
        </Text>
      </View>

      {/* Statistics cards */}

      <View style={styles.stats}>
        {[
          {
            label: 'Saved logins',
            value: data?.length,
            icon: 'key-outline' as const,
          },
          {
            label: 'Permission granted',
            value: data?.filter(
              (c) => c.permission_to_apply
            ).length,
            icon: 'checkmark-circle-outline' as const,
          },
          {
            label: 'Permission disabled',
            value: data?.filter(
              (c) => !c.permission_to_apply
            ).length,
            icon: 'lock-closed-outline' as const,
          },
        ].map((item) => (
          <View key={item.label} style={styles.stat}>
            <View style={styles.statIcon}>
              <Ionicons
                name={item.icon}
                size={24}
                color={colors.primaryDark}
              />
            </View>

            <Text style={styles.statValue}>
              {item.value ?? '—'}
            </Text>

            <Text style={styles.statLabel}>
              {item.label}
            </Text>
          </View>
        ))}
      </View>

      <Text style={styles.sectionTitle}>
        Saved company accounts
      </Text>

      <Banner
        tone="info"
        message="Irish never opens a site, signs in or applies unless you turn on permission for that site."
      />

      {error && data && (
        <Banner tone="danger" message={error} />
      )}

      {loading && !data ? (
        <Loading />
      ) : error && !data ? (
        <EmptyState
          icon="cloud-offline-outline"
          title="Could not load your logins"
          message={error ?? undefined}
        >
          <Button
            title="Try again"
            icon="refresh-outline"
            onPress={reload}
          />
        </EmptyState>
      ) : !data?.length ? (
        <EmptyState
          icon="key-outline"
          title="No saved logins"
          message="Add your first company account to manage your application credentials."
        >
          <Button
            title="Add company credential"
            icon="add"
            onPress={() => setEditing('new')}
          />
        </EmptyState>
      ) : (
        data.map((c) => (
          <Card key={c.id}>
            <View style={styles.row}>
              <View style={styles.icon}>
                <Ionicons
                  name="globe-outline"
                  size={28}
                  color={colors.primaryDark}
                />
              </View>

              <View style={styles.companyInfo}>
                <Text style={styles.company}>
                  {c.company}
                </Text>

                <Muted numberOfLines={1}>
                  {c.domain ?? c.site_url}
                </Muted>
              </View>
            </View>

            {/* Account details */}

            <View style={styles.accountDetails}>
              <View style={styles.detailRow}>
                <Ionicons
                  name="person-outline"
                  size={18}
                  color={colors.textMuted}
                />

                <Text style={styles.detailText}>
                  {c.username}
                </Text>
              </View>

              <View style={styles.detailRow}>
                <Ionicons
                  name="lock-closed-outline"
                  size={18}
                  color={colors.textMuted}
                />

                <Text style={styles.detailText}>
                  Password: {c.password_masked}
                </Text>
              </View>

              <View style={styles.detailRow}>
                <Ionicons
                  name="time-outline"
                  size={18}
                  color={colors.textMuted}
                />

                <Text style={styles.detailText}>
                  Updated {timeAgo(c.updated_at)}
                </Text>
              </View>
            </View>

            {/* Permission controls */}

            <View
              style={[
                styles.permRow,
                styles.permissionBox,
                c.permission_to_apply && {
                  backgroundColor: colors.primaryTint,
                  borderColor: colors.primarySoft,
                },
              ]}
            >
              <Switch
                value={c.permission_to_apply}
                onValueChange={(v) => setPermission(c, v)}
                disabled={busy === c.id}
                trackColor={{
                  true: colors.primary,
                  false: colors.border,
                }}
                thumbColor={colors.surface}
                accessibilityLabel={
                  `Permission to apply on ${c.company}`
                }
              />

              <View style={{ flex: 1, gap: 4 }}>
                <Text
                  style={[
                    styles.permissionTitle,
                    c.permission_to_apply && {
                      color: colors.primaryDark,
                    },
                  ]}
                >
                  {c.permission_to_apply
                    ? 'Permission granted'
                    : 'Permission disabled'}
                </Text>

                <Text style={styles.perm}>
                  {c.permission_to_apply
                    ? 'Irish is allowed to open, sign in and apply.'
                    : 'Irish is not allowed to apply on this website.'}
                </Text>
              </View>
            </View>

            {/* Card actions */}

            <Row gap={spacing.sm}>
              <Button
                title="Edit"
                variant="secondary"
                icon="create-outline"
                small
                onPress={() => setEditing(c)}
              />

              <Button
                title="Delete"
                variant="danger"
                icon="trash-outline"
                small
                onPress={() => setDeleting(c)}
              />
            </Row>
          </Card>
        ))
      )}

      {/* Add and edit credential dialog */}

      <CredentialDialog
        value={editing}
        onClose={() => setEditing(null)}
        onSaved={(saved) => {
          setData((list) => {
            const rest = (list ?? []).filter(
              (x) => x.id !== saved.id
            );

            return [saved, ...rest];
          });

          setEditing(null);
        }}
      />

      {/* Delete confirmation dialog */}

      <Dialog
        visible={!!deleting}
        title={`Delete the login for ${deleting?.company}?`}
        onClose={() => setDeleting(null)}
        footer={
          <>
            <Button
              title="Cancel"
              variant="ghost"
              onPress={() => setDeleting(null)}
            />

            <Button
              title="Delete"
              variant="danger"
              icon="trash-outline"
              loading={busy === 'delete'}
              onPress={remove}
            />
          </>
        }
      >
        <Muted>
          The saved username and encrypted password
          are removed from this laptop.
        </Muted>
      </Dialog>
    </Screen>
  );
}

function CredentialDialog({
  value,
  onClose,
  onSaved,
}: {
  value: Credential | 'new' | null;
  onClose: () => void;
  onSaved: (c: Credential) => void;
}) {
  const api = useApi();
  const { busy, run } = useAction();

  const isNew = value === 'new';
  const existing = value && value !== 'new' ? value : null;

  const [form, setForm] = useState({
    company: '',
    site_url: '',
    username: '',
    password: '',
    permission: false,
  });

  const [showPassword, setShowPassword] = useState(false);

  const key = value === 'new' ? 'new' : value?.id ?? null;

  const [loadedKey, setLoadedKey] =
    useState<string | null>(null);

  if (key !== loadedKey) {
    setLoadedKey(key);
    setShowPassword(false);

    setForm(
      existing
        ? {
            company: existing.company,
            site_url: existing.site_url,
            username: existing.username,
            password: '',
            permission: existing.permission_to_apply,
          }
        : {
            company: '',
            site_url: '',
            username: '',
            password: '',
            permission: false,
          }
    );
  }

  const set =
    (k: keyof typeof form) =>
    (v: string | boolean) =>
      setForm((f) => ({
        ...f,
        [k]: v,
      }));

  const urlError =
    form.site_url && !isValidUrl(form.site_url)
      ? 'Use a full link starting with https://'
      : null;

  const valid =
    form.company.trim() &&
    isValidUrl(form.site_url) &&
    form.username.trim() &&
    (existing || form.password);

  const save = async () => {
    const result = await run(
      'save',
      () =>
        existing
          ? api.updateCredential(existing.id, {
              company: form.company.trim(),
              site_url: form.site_url.trim(),
              username: form.username.trim(),
              permission_to_apply: form.permission,
              ...(form.password
                ? { password: form.password }
                : {}),
            })
          : api.addCredential({
              company: form.company.trim(),
              site_url: form.site_url.trim(),
              username: form.username.trim(),
              password: form.password,
              permission_to_apply: form.permission,
            }),
      existing ? 'Login updated' : 'Login saved'
    );

    if (result) {
      onSaved(result);
    }
  };

  return (
    <Dialog
      visible={!!value}
      title={
        isNew
          ? 'Add company credential'
          : `Edit ${existing?.company}`
      }
      onClose={onClose}
      footer={
        <>
          <Button
            title="Cancel"
            variant="ghost"
            onPress={onClose}
          />

          <Button
            title="Save credential"
            icon="lock-closed-outline"
            disabled={!valid}
            loading={busy === 'save'}
            onPress={save}
          />
        </>
      }
    >
      <View style={styles.dialogIntro}>
        <Ionicons
          name="shield-checkmark-outline"
          size={28}
          color={colors.primaryDark}
        />

        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.permissionTitle}>
            Company account details
          </Text>

          <Muted>
            Manage your login and control application access.
          </Muted>
        </View>
      </View>

      <TextField
        label="Company *"
        placeholder="Shopify"
        value={form.company}
        onChangeText={set('company')}
      />

      <TextField
        label="Website link *"
        placeholder="https://company.wd3.myworkday.com/"
        value={form.site_url}
        onChangeText={set('site_url')}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="url"
        error={urlError}
      />

      <TextField
        label="Username or email *"
        placeholder="Enter your username or email"
        value={form.username}
        onChangeText={set('username')}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="username"
      />

      <TextField
        label={
          existing
            ? 'New password (leave empty to keep current one)'
            : 'Password *'
        }
        value={form.password}
        onChangeText={set('password')}
        secureTextEntry={!showPassword}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="password"
      />

      <Button
        title={showPassword ? 'Hide password' : 'Show password'}
        variant="ghost"
        small
        icon={
          showPassword
            ? 'eye-off-outline'
            : 'eye-outline'
        }
        onPress={() => setShowPassword((s) => !s)}
      />

      <View style={[styles.permRow, styles.permissionBox]}>
        <Switch
          value={form.permission}
          onValueChange={set('permission')}
          trackColor={{
            true: colors.primary,
            false: colors.border,
          }}
          thumbColor={colors.surface}
          accessibilityLabel="Permission to apply"
        />

        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.permissionTitle}>
            Application permission
          </Text>

          <Text style={styles.perm}>
            Allow Irish to open this site, sign in
            and apply for me.
          </Text>
        </View>
      </View>
    </Dialog>
  );
}

const styles = StyleSheet.create({
  hero: {
    backgroundColor: colors.sidebar,
    padding: spacing.xxl,
    borderRadius: radius.lg,
    gap: spacing.sm,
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

  stats: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },

  stat: {
    flex: 1,
    minWidth: 145,
    padding: spacing.lg,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.lg,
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
    fontSize: font.title,
    color: colors.text,
    fontWeight: '800',
  },

  statLabel: {
    fontSize: font.small,
    color: colors.textMuted,
    fontWeight: '500',
  },

  sectionTitle: {
    fontSize: font.h2,
    fontWeight: '700',
    color: colors.text,
  },

  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },

  icon: {
    width: 56,
    height: 56,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
    alignItems: 'center',
    justifyContent: 'center',
  },

  companyInfo: {
    flex: 1,
    minWidth: 0,
    gap: 6,
  },

  company: {
    fontSize: font.h2,
    fontWeight: '700',
    color: colors.text,
  },

  accountDetails: {
    padding: spacing.md,
    borderRadius: radius.md,
    backgroundColor: colors.background,
    gap: spacing.md,
  },

  detailRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },

  detailText: {
    flex: 1,
    color: colors.textMuted,
    fontSize: font.small,
  },

  permRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },

  permissionBox: {
    padding: spacing.md,
    backgroundColor: colors.background,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
  },

  permissionTitle: {
    fontSize: font.body,
    fontWeight: '700',
    color: colors.text,
  },

  perm: {
    fontSize: font.small,
    color: colors.textMuted,
    lineHeight: 20,
  },

  dialogIntro: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    padding: spacing.md,
    borderRadius: radius.md,
    backgroundColor: colors.primaryTint,
  },
});
