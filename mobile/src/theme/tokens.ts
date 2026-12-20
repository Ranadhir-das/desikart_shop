import { Platform } from 'react-native';

export const COLORS = {
  obsidian: '#141414',
  obsidianSoft: '#1E2025',
  gold: '#F5B700',
  goldSoft: '#FFF8DF',
  goldInk: '#B87C00',
  cobalt: '#135BC6',
  cobaltDark: '#0C4194',
  cobaltSoft: '#EDF4FF',
  emerald: '#15803D',
  emeraldSoft: '#ECFDF3',
  danger: '#DC2626',
  dangerSoft: '#FEF2F2',
  warning: '#D97706',
  warningSoft: '#FFFBEB',

  bg: '#FFFFFF',
  surface: '#F6F7F9',
  surfaceMuted: '#EFF1F5',
  border: '#E5E7EB',
  borderStrong: '#D1D5DB',

  ink: '#141414',
  inkSecondary: '#4B5563',
  inkMuted: '#6B7280',
  white: '#FFFFFF',
} as const;

export const RADIUS = {
  xs: 6,
  sm: 10,
  md: 14,
  lg: 18,
  xl: 24,
  pill: 999,
} as const;

export const SPACING = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 28,
} as const;

export const SHADOWS = {
  card: Platform.select({
    ios: {
      shadowColor: '#111215',
      shadowOffset: { width: 0, height: 4 },
      shadowOpacity: 0.06,
      shadowRadius: 12,
    },
    android: { elevation: 2 },
    default: {
      boxShadow: '0 4px 12px rgba(17, 18, 21, 0.06)',
    },
  }),
  floating: Platform.select({
    ios: {
      shadowColor: '#111215',
      shadowOffset: { width: 0, height: 8 },
      shadowOpacity: 0.14,
      shadowRadius: 20,
    },
    android: { elevation: 8 },
    default: {
      boxShadow: '0 8px 24px rgba(17, 18, 21, 0.14)',
    },
  }),
};

export function formatINR(amount: number | string | null | undefined): string {
  const num = Number(amount ?? 0);
  if (!Number.isFinite(num)) return '₹0';
  return `₹${Math.round(num).toLocaleString('en-IN')}`;
}

export function formatINRDecimal(amount: number | string | null | undefined): string {
  const num = Number(amount ?? 0);
  if (!Number.isFinite(num)) return '₹0.00';
  return `₹${num.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
