/**
 * Theme values: colours, spacing, radius, font sizes, shadows, and the colours for each job status.
 */
/**
 * Irish - Modern UI/UX Design System
 * Shared design tokens for Web, Android and iOS.
 */

export const colors = {
  primary: '#087A50',
  primaryDark: '#065C3D',
  primarySoft: '#D1FAE5',
  primaryTint: '#ECFDF5',

  background: '#F4F7F6',
  surface: '#FFFFFF',
  border: '#E1E8E4',

  text: '#132C25',
  textMuted: '#475569',
  textOnPrimary: '#FFFFFF',

  sidebar: '#102C25',
  sidebarActive: '#245B48',
  sidebarText: '#B6CEC5',
  accent: '#20B981',

  danger: '#DC2626',
  dangerSoft: '#FEE2E2',

  warning: '#B45309',
  warningSoft: '#FEF3C7',

  info: '#2563EB',
  infoSoft: '#DBEAFE',

  overlay: 'rgba(10, 25, 18, 0.55)',
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 20,
  xl: 28,
  xxl: 40,
} as const;

export const radius = {
  sm: 8,
  md: 12,
  lg: 18,
  pill: 999,
} as const;

export const font = {
  title: 32,
  h2: 22,
  h3: 18,
  body: 15,
  small: 13,
  tiny: 12,
} as const;

/** Wider content area for modern desktop layouts. */
export const contentMaxWidth = 1440;

export type JobStatus =
  | 'Applied'
  | 'Interview in progress'
  | 'Rejected'
  | 'Successful';

export const statusColors: Record<
  JobStatus,
  { fg: string; bg: string; icon: string }
> = {
  Applied: {
    fg: colors.info,
    bg: colors.infoSoft,
    icon: 'paper-plane-outline',
  },

  'Interview in progress': {
    fg: colors.warning,
    bg: colors.warningSoft,
    icon: 'chatbubbles-outline',
  },

  Rejected: {
    fg: colors.danger,
    bg: colors.dangerSoft,
    icon: 'close-circle-outline',
  },

  Successful: {
    fg: colors.primaryDark,
    bg: colors.primarySoft,
    icon: 'trophy-outline',
  },
};

export const shadow = {
  shadowColor: '#102C25',
  shadowOpacity: 0.08,
  shadowRadius: 16,
  shadowOffset: {
    width: 0,
    height: 4,
  },
  elevation: 3,
} as const;