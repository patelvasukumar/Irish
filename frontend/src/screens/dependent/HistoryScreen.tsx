
/** Saved tailored resumes - redesigned history dashboard. */

import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useCallback, useMemo, useState } from 'react';
import {
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import {
  Banner,
  Button,
  Card,
  Chip,
  colors,
  Dialog,
  EmptyState,
  font,
  Loading,
  Muted,
  platform,
  Row,
  Screen,
  spacing,
  radius,
  TextField,
} from '@common/dependent';

import { useAction, useLoader } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import {
  formatBytes,
  formatDate,
} from '../../services/independent/format';

import type { HistoryItem } from '../../services/independent/types';

const ICONS = {
  pdf: 'document-outline',
  docx: 'document-text-outline',
  txt: 'reader-outline',
} as const;

type FormatFilter = 'all' | 'pdf' | 'docx' | 'txt';

const FILTERS: {
  value: FormatFilter;
  label: string;
}[] = [
  { value: 'all', label: 'All files' },
  { value: 'pdf', label: 'PDF' },
  { value: 'docx', label: 'DOCX' },
  { value: 'txt', label: 'TXT' },
];

export default function HistoryScreen() {
  const api = useApi();
  const { busy, run } = useAction();

  const { data, setData, error, loading, reload } =
    useLoader(
      useCallback(() => api.history(), [api])
    );

  const [target, setTarget] =
    useState<HistoryItem | 'all' | null>(null);

  const [search, setSearch] = useState('');

  const [formatFilter, setFormatFilter] =
    useState<FormatFilter>('all');

  // Statistics based on actual saved files.

  const totalFiles = data?.length ?? 0;

  const totalCompanies = new Set(
    (data ?? []).map((item) => item.company)
  ).size;

  const totalStorage = (data ?? []).reduce(
    (sum, item) => sum + item.size_bytes,
    0
  );

  const pdfCount = (data ?? []).filter(
    (item) => item.format === 'pdf'
  ).length;

  const docxCount = (data ?? []).filter(
    (item) => item.format === 'docx'
  ).length;

  const txtCount = (data ?? []).filter(
    (item) => item.format === 'txt'
  ).length;

  // Search and format filtering.

  const filteredItems = useMemo(() => {
    const query = search.trim().toLowerCase();

    return (data ?? []).filter((item) => {
      const matchesSearch =
        !query ||
        item.file_name.toLowerCase().includes(query) ||
        item.company
          .replace(/_/g, ' ')
          .toLowerCase()
          .includes(query);

      const matchesFormat =
        formatFilter === 'all' ||
        item.format === formatFilter;

      return matchesSearch && matchesFormat;
    });
  }, [data, search, formatFilter]);

  // Organize resumes by company.

  const groups = useMemo(() => {
    const map = new Map<string, HistoryItem[]>();

    for (const item of filteredItems) {
      map.set(item.company, [
        ...(map.get(item.company) ?? []),
        item,
      ]);
    }

    return [...map.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([company, items]) => ({
        company,
        items: [...items].sort(
          (a, b) => b.modified - a.modified
        ),
      }));
  }, [filteredItems]);

  // Existing download functionality.

  const download = (item: HistoryItem) =>
    run(item.path, () =>
      platform.saveDownload(
        api.historyDownloadUrl(item.path),
        item.file_name
      )
    );

  // Existing delete functionality.

  const remove = async () => {
    if (!target) return;

    const r = await run('delete', () =>
      api.deleteHistory(
        target === 'all' ? 'all' : target.path
      )
    );

    if (r) {
      setData((list) =>
        target === 'all'
          ? []
          : (list ?? []).filter(
              (x) => x.path !== target.path
            )
      );

      setTarget(null);
    }
  };

  const clearFilters = () => {
    setSearch('');
    setFormatFilter('all');
  };

  return (
    <Screen
      title="Resume History"
      subtitle="Access, organize and manage your previously saved resumes."
      refreshing={loading && !!data}
      onRefresh={reload}
      actions={
        <>
          <Button
            title="Refresh"
            variant="secondary"
            icon="refresh-outline"
            small
            onPress={reload}
          />

          {!!data?.length && (
            <Button
              title="Delete all"
              variant="danger"
              icon="trash-outline"
              small
              disabled={!!busy}
              onPress={() => setTarget('all')}
            />
          )}
        </>
      }
    >
      {/* Welcome banner */}

      <View style={styles.hero}>
        <View style={styles.heroIcon}>
          <Ionicons
            name="time-outline"
            size={34}
            color="#6EE7B7"
          />
        </View>

        <Text style={styles.eyebrow}>
          YOUR CAREER WORKSPACE
        </Text>

        <Text style={styles.heroTitle}>
          Every resume. Every opportunity.
        </Text>

        <Text style={styles.heroSubtitle}>
          Revisit your tailored resumes and keep your
          professional journey organized in one place.
        </Text>

        <View style={styles.heroBadge}>
          <Ionicons
            name="folder-outline"
            size={17}
            color="#6EE7B7"
          />

          <Text style={styles.heroBadgeText}>
            Local resume storage
          </Text>
        </View>
      </View>

      {/* Statistics */}

      <View style={styles.statsRow}>
        {[
          {
            label: 'Saved resumes',
            value: data ? totalFiles : 'â€”',
            icon: 'documents-outline' as const,
          },
          {
            label: 'Companies',
            value: data ? totalCompanies : 'â€”',
            icon: 'business-outline' as const,
          },
          {
            label: 'Storage used',
            value: data
              ? formatBytes(totalStorage)
              : 'â€”',
            icon: 'server-outline' as const,
          },
        ].map((item) => (
          <View key={item.label} style={styles.stat}>
            <View style={styles.statIcon}>
              <Ionicons
                name={item.icon}
                size={25}
                color={colors.primaryDark}
              />
            </View>

            <Text style={styles.statValue}>
              {item.value}
            </Text>

            <Text style={styles.statLabel}>
              {item.label}
            </Text>
          </View>
        ))}
      </View>

      {/* File format overview */}

      <Card
        title="File overview"
        subtitle="Your saved resumes by document format"
        icon="pie-chart-outline"
      >
        <View style={styles.formatOverview}>
          {[
            {
              label: 'PDF',
              count: pdfCount,
              color: '#DC2626',
              background: '#FEE2E2',
            },
            {
              label: 'DOCX',
              count: docxCount,
              color: '#2563EB',
              background: '#DBEAFE',
            },
            {
              label: 'TXT',
              count: txtCount,
              color: '#087A50',
              background: '#D1FAE5',
            },
          ].map((item) => (
            <View
              key={item.label}
              style={styles.formatStat}
            >
              <View
                style={[
                  styles.formatIcon,
                  {
                    backgroundColor: item.background,
                  },
                ]}
              >
                <Ionicons
                  name="document-text-outline"
                  size={23}
                  color={item.color}
                />
              </View>

              <View style={{ flex: 1, gap: 3 }}>
                <Text style={styles.formatCount}>
                  {data ? item.count : 'â€”'}
                </Text>

                <Muted>{item.label} files</Muted>
              </View>
            </View>
          ))}
        </View>
      </Card>

      {/* Search and filters */}

      <Card
        title="Find your resumes"
        icon="search-outline"
      >
        <TextField
          label="Search history"
          placeholder="Search by filename or company..."
          value={search}
          onChangeText={setSearch}
          autoCorrect={false}
        />

        <View style={styles.filterRow}>
          {FILTERS.map((filter) => {
            const active =
              formatFilter === filter.value;

            return (
              <Pressable
                key={filter.value}
                accessibilityRole="button"
                accessibilityState={{
                  selected: active,
                }}
                onPress={() =>
                  setFormatFilter(filter.value)
                }
                style={[
                  styles.filter,
                  active && styles.filterActive,
                ]}
              >
                <Text
                  style={[
                    styles.filterText,
                    active &&
                      styles.filterTextActive,
                  ]}
                >
                  {filter.label}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {(search.trim().length > 0 || formatFilter !== 'all') && (
          <Button
            title="Clear filters"
            icon="close-circle-outline"
            variant="ghost"
            small
            onPress={clearFilters}
          />
        )}
      </Card>

      {/* Resume history section */}

      <View style={styles.sectionHeader}>
        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.sectionTitle}>
            Saved resumes
          </Text>

          <Muted>
            Organized by company
          </Muted>
        </View>

        <View style={styles.resultBadge}>
          <Text style={styles.resultText}>
            {data
              ? `${filteredItems.length} files`
              : 'â€”'}
          </Text>
        </View>
      </View>

      {error && data && (
        <Banner tone="danger" message={error} />
      )}

      {loading && !data ? (
        <Loading />
      ) : error && !data ? (
        <EmptyState
          icon="cloud-offline-outline"
          title="Could not load saved resumes"
          message={error ?? undefined}
        >
          <Button
            title="Try again"
            icon="refresh-outline"
            onPress={reload}
          />
        </EmptyState>
      ) : !totalFiles ? (
        <EmptyState
          icon="folder-open-outline"
          title="No saved resumes yet"
          message="Create a tailored resume in the Tailor tab and save it as PDF, DOCX or TXT."
        />
      ) : !groups.length ? (
        <EmptyState
          icon="search-outline"
          title="No matching resumes"
          message="Try another search or change the document format filter."
        >
          <Button
            title="Clear filters"
            variant="secondary"
            onPress={clearFilters}
          />
        </EmptyState>
      ) : (
        groups.map(({ company, items }) => (
          <Card
            key={company}
            title={company.replace(/_/g, ' ')}
            subtitle={`${items.length} saved file${
              items.length === 1 ? '' : 's'
            }`}
            icon="business-outline"
          >
            {items.map((item) => (
              <View
                key={item.path}
                style={styles.fileCard}
              >
                <View style={styles.fileHeader}>
                  <View
                    style={[
                      styles.fileIcon,
                      item.format === 'pdf' && {
                        backgroundColor: '#FEE2E2',
                      },
                      item.format === 'docx' && {
                        backgroundColor: '#DBEAFE',
                      },
                    ]}
                  >
                    <Ionicons
                      name={ICONS[item.format]}
                      size={28}
                      color={
                        item.format === 'pdf'
                          ? '#DC2626'
                          : item.format === 'docx'
                            ? '#2563EB'
                            : colors.primaryDark
                      }
                    />
                  </View>

                  <View style={styles.fileInfo}>
                    <Text
                      style={styles.fileName}
                      numberOfLines={2}
                    >
                      {item.file_name}
                    </Text>

                    <Muted>
                      {formatBytes(item.size_bytes)}
                    </Muted>
                  </View>

                  <Chip
                    label={item.format.toUpperCase()}
                    tone="success"
                  />
                </View>

                <View style={styles.fileDate}>
                  <Ionicons
                    name="calendar-outline"
                    size={17}
                    color={colors.textMuted}
                  />

                  <Text style={styles.fileDateText}>
                    Modified{' '}
                    {formatDate(
                      new Date(
                        item.modified * 1000
                      ).toISOString(),
                      true
                    )}
                  </Text>
                </View>

                <View style={styles.divider} />

                <Row gap={spacing.sm}>
                  <Button
                    title="Download"
                    variant="secondary"
                    icon="download-outline"
                    small
                    loading={busy === item.path}
                    disabled={
                      !!busy && busy !== item.path
                    }
                    onPress={() => download(item)}
                  />

                  <Button
                    title="Delete"
                    variant="danger"
                    icon="trash-outline"
                    small
                    disabled={!!busy}
                    onPress={() => setTarget(item)}
                  />
                </Row>
              </View>
            ))}
          </Card>
        ))
      )}

      {/* Storage information */}

      <View style={styles.infoBox}>
        <Ionicons
          name="information-circle-outline"
          size={24}
          color={colors.primaryDark}
        />

        <View style={{ flex: 1, gap: 4 }}>
          <Text style={styles.infoTitle}>
            About your resume history
          </Text>

          <Muted>
            Tailored resumes are saved in the local
            history folder, organized by company.
            You can download or remove them whenever
            needed.
          </Muted>
        </View>
      </View>

      {/* Delete confirmation */}

      <Dialog
        visible={!!target}
        title={
          target === 'all'
            ? 'Delete every saved resume?'
            : `Delete ${
                target ? target.file_name : ''
              }?`
        }
        onClose={() => {
          if (busy !== 'delete') {
            setTarget(null);
          }
        }}
        footer={
          <>
            <Button
              title="Cancel"
              variant="ghost"
              disabled={busy === 'delete'}
              onPress={() => setTarget(null)}
            />

            <Button
              title={
                target === 'all'
                  ? 'Delete all resumes'
                  : 'Delete resume'
              }
              variant="danger"
              icon="trash-outline"
              loading={busy === 'delete'}
              disabled={busy === 'delete'}
              onPress={remove}
            />
          </>
        }
      >
        <View style={styles.deleteWarning}>
          <Ionicons
            name="warning-outline"
            size={30}
            color={colors.danger}
          />

          <View style={{ flex: 1, gap: 5 }}>
            <Text style={styles.deleteTitle}>
              Permanent deletion
            </Text>

            <Muted>
              {target === 'all'
                ? 'All saved resumes will be removed, including files hidden by the current filters.'
                : 'This resume will be removed from the local history folder.'}
            </Muted>

            <Muted>
              This action cannot be undone.
            </Muted>
          </View>
        </View>
      </Dialog>
    </Screen>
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

  heroBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: spacing.sm,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    backgroundColor: colors.sidebarActive,
    borderRadius: radius.pill,
  },

  heroBadgeText: {
    color: '#6EE7B7',
    fontSize: font.small,
    fontWeight: '600',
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
    fontSize: font.title,
    fontWeight: '800',
    color: colors.text,
  },

  statLabel: {
    color: colors.textMuted,
    fontSize: font.small,
    fontWeight: '500',
  },

  formatOverview: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
  },

  formatStat: {
    flex: 1,
    minWidth: 130,
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.background,
    borderRadius: radius.md,
    padding: spacing.md,
    gap: spacing.md,
  },

  formatIcon: {
    width: 46,
    height: 46,
    borderRadius: radius.md,
    alignItems: 'center',
    justifyContent: 'center',
  },

  formatCount: {
    fontSize: font.h2,
    fontWeight: '800',
    color: colors.text,
  },

  filterRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },

  filter: {
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },

  filterActive: {
    backgroundColor: colors.primaryDark,
    borderColor: colors.primaryDark,
  },

  filterText: {
    fontSize: font.small,
    fontWeight: '600',
    color: colors.textMuted,
  },

  filterTextActive: {
    color: '#FFFFFF',
  },

  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },

  sectionTitle: {
    fontSize: font.h2,
    fontWeight: '800',
    color: colors.text,
  },

  resultBadge: {
    backgroundColor: colors.primarySoft,
    borderRadius: radius.pill,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
  },

  resultText: {
    color: colors.primaryDark,
    fontSize: font.small,
    fontWeight: '700',
  },

  fileCard: {
    backgroundColor: colors.background,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
    gap: spacing.md,
  },

  fileHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: spacing.md,
  },

  fileIcon: {
    width: 56,
    height: 56,
    borderRadius: radius.md,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },

  fileInfo: {
    flex: 1,
    minWidth: 140,
    gap: spacing.xs,
  },

  fileName: {
    fontSize: font.body,
    fontWeight: '700',
    color: colors.text,
  },

  fileDate: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },

  fileDateText: {
    flex: 1,
    fontSize: font.small,
    color: colors.textMuted,
  },

  divider: {
    height: 1,
    backgroundColor: colors.border,
  },

  infoBox: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: spacing.lg,
    backgroundColor: colors.primaryTint,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.primarySoft,
    gap: spacing.md,
  },

  infoTitle: {
    fontSize: font.body,
    fontWeight: '700',
    color: colors.primaryDark,
  },

  deleteWarning: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.dangerSoft,
    padding: spacing.lg,
    borderRadius: radius.md,
    gap: spacing.md,
  },

  deleteTitle: {
    fontSize: font.body,
    fontWeight: '700',
    color: colors.danger,
  },
});
