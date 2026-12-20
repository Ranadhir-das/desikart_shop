import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { COLORS } from '../theme/tokens';

export function BrandLogo({ dark = false, compact = false }: { dark?: boolean; compact?: boolean }) {
  return (
    <View style={styles.wrap}>
      <View style={[styles.badge, dark && styles.badgeDark, compact && styles.badgeCompact]}>
        <Ionicons name="bag-handle" size={compact ? 15 : 18} color={dark ? COLORS.obsidian : COLORS.gold} />
      </View>
      <View>
        <View style={styles.wordRow}>
          <Text style={[styles.desi, dark && styles.desiDark, compact && styles.wordCompact]}>
            DESI
          </Text>
          <Text style={[styles.kart, dark && styles.kartDark, compact && styles.wordCompact]}>
            KART
          </Text>
        </View>
        <View style={styles.underline} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  badge: {
    width: 32,
    height: 32,
    borderRadius: 9,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badgeDark: {
    backgroundColor: COLORS.gold,
  },
  badgeCompact: {
    width: 28,
    height: 28,
    borderRadius: 8,
  },
  wordRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  desi: {
    fontSize: 18,
    fontWeight: '900',
    letterSpacing: -0.4,
    color: COLORS.obsidian,
  },
  desiDark: {
    color: COLORS.white,
  },
  kart: {
    fontSize: 18,
    fontWeight: '900',
    letterSpacing: -0.4,
    color: COLORS.cobalt,
  },
  kartDark: {
    color: COLORS.gold,
  },
  wordCompact: {
    fontSize: 16,
  },
  underline: {
    height: 2.5,
    width: 34,
    borderRadius: 2,
    backgroundColor: COLORS.gold,
    marginTop: 1,
  },
});
