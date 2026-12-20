import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { RootTab, useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';

const TABS: { key: RootTab; label: string; icon: keyof typeof Ionicons.glyphMap; activeIcon: keyof typeof Ionicons.glyphMap }[] = [
  { key: 'home', label: 'Home', icon: 'home-outline', activeIcon: 'home' },
  { key: 'explore', label: 'Shop', icon: 'grid-outline', activeIcon: 'grid' },
  { key: 'wishlist', label: 'Saved', icon: 'heart-outline', activeIcon: 'heart' },
  { key: 'cart', label: 'Cart', icon: 'cart-outline', activeIcon: 'cart' },
  { key: 'account', label: 'Account', icon: 'person-outline', activeIcon: 'person' },
];

export function BottomTabBar() {
  const { activeTab, resetToTab, cartCount, wishlistIds, hapticTap } = useApp();
  const insets = useSafeAreaInsets();

  return (
    <View style={[styles.bar, { paddingBottom: Math.max(insets.bottom, 8) }]}>
      {TABS.map((tab) => {
        const isActive = activeTab === tab.key;
        const badgeCount =
          tab.key === 'cart' ? cartCount : tab.key === 'wishlist' ? wishlistIds.size : 0;

        return (
          <Pressable
            key={tab.key}
            onPress={() => {
              hapticTap('light');
              resetToTab(tab.key);
            }}
            style={styles.tabBtn}
            accessibilityRole="tab"
            accessibilityState={{ selected: isActive }}
          >
            <View style={styles.iconWrap}>
              <Ionicons
                name={isActive ? tab.activeIcon : tab.icon}
                size={22}
                color={isActive ? COLORS.obsidian : COLORS.inkMuted}
              />
              {badgeCount > 0 ? (
                <View style={[styles.badge, tab.key === 'cart' ? styles.badgeGold : styles.badgeDark]}>
                  <Text style={[styles.badgeText, tab.key === 'cart' && styles.badgeGoldText]}>
                    {badgeCount > 99 ? '99+' : badgeCount}
                  </Text>
                </View>
              ) : null}
            </View>
            <Text style={[styles.label, isActive && styles.labelActive]}>{tab.label}</Text>
            {isActive ? <View style={styles.activeDot} /> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: COLORS.white,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingTop: 8,
    paddingHorizontal: 4,
  },
  tabBtn: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
    position: 'relative',
  },
  iconWrap: {
    position: 'relative',
    width: 30,
    height: 24,
    alignItems: 'center',
    justifyContent: 'center',
  },
  badge: {
    position: 'absolute',
    top: -5,
    right: -7,
    minWidth: 17,
    height: 17,
    borderRadius: RADIUS.pill,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
  },
  badgeGold: {
    backgroundColor: COLORS.gold,
  },
  badgeDark: {
    backgroundColor: COLORS.obsidian,
  },
  badgeText: {
    fontSize: 9.5,
    fontWeight: '800',
    color: COLORS.white,
  },
  badgeGoldText: {
    color: COLORS.obsidian,
  },
  label: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  labelActive: {
    color: COLORS.obsidian,
    fontWeight: '800',
  },
  activeDot: {
    width: 16,
    height: 2.5,
    borderRadius: 2,
    backgroundColor: COLORS.gold,
    marginTop: 2,
  },
});
