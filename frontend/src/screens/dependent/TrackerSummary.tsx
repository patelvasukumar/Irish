/**
 * Status summary at the top of the Job Application Tracker:
 * Applied 5 · Interview 2 · Rejected 1 · Successful 0.
 * Counts are over all jobs; tapping a status shows only those jobs (tap again to clear).
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { font, radius, spacing, statusColors } from '@common/dependent';

import type { JobStatus } from '../../services/independent/types';
import { statusSummary } from '../independent/trackerFilters';

const SHORT: Record<JobStatus, string> = {
  Applied: 'Applied',
  'Interview in progress': 'Interview',
  Rejected: 'Rejected',
  Successful: 'Successful',
};

export function TrackerSummary({
  counts,
  selected,
  onSelect,
}: {
  counts?: Partial<Record<JobStatus, number>>;
  selected: string | null;
  onSelect: (status: JobStatus) => void;
}) {
  const { items, total } = statusSummary(counts);
  if (total === 0) return null;
  return (
    <View style={styles.row} accessibilityLabel={`${total} ${total === 1 ? 'job' : 'jobs'} in the tracker`}>
      {items.map(({ status, count }) => {
        const c = statusColors[status];
        const active = selected === status;
        return (
          <Pressable
            key={status}
            onPress={() => onSelect(status)}
            accessibilityRole="button"
            accessibilityLabel={`${status}: ${count} ${count === 1 ? 'job' : 'jobs'}`}
            accessibilityHint={active ? 'Shows all jobs again' : 'Shows only these jobs'}
            accessibilityState={{ selected: active }}
            style={({ pressed }) => [
              styles.tile,
              { backgroundColor: c.bg, borderColor: active ? c.fg : 'transparent' },
              pressed && styles.pressed,
            ]}
          >
            <View style={styles.top}>
              <Ionicons name={c.icon as keyof typeof Ionicons.glyphMap} size={14} color={c.fg} />
              <Text style={[styles.label, { color: c.fg }]} numberOfLines={1}>
                {SHORT[status]}
              </Text>
            </View>
            <Text style={[styles.count, { color: c.fg }]}>{count}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  tile: {
    flexGrow: 1,
    flexBasis: 120,
    minWidth: 120,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    borderRadius: radius.md,
    borderWidth: 2,
    gap: 2,
  },
  top: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  label: { fontSize: font.tiny, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 0.4 },
  count: { fontSize: 26, fontWeight: '800' },
  pressed: { opacity: 0.75 },
});
