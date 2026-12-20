import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { RootTab, useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';

const TABS: {
  key: RootTab;
  label: string;
  icon: keyof typeof Ionicons.glyphMap;
  activeIcon: keyof typeof Ionicons.glyphMap;
}[] = [
  { key: 'home', label: 'Home', icon: 'home-outline', activeIcon: 'home' },
  { key: 'explore', label: 'Shop', icon: 'grid-outline', activeIcon: 'grid' },
  { key: 'wishlist', label: 'Saved', icon: 'heart-outline', activeIcon: 'heart' },
  { key: 'cart', label: 'Cart', icon: 'cart-outline', activeIcon: 'cart' },
  { key: 'account', label: 'Account', icon: 'person-outline', activeIcon: 'person' },
];

export const FLOATING_TAB_CLEARANCE = 96;

export function BottomTabBar({ hasAppUpdate = false }: { hasAppUpdate?: boolean }) {
  const { activeTab, resetToTab, cartCount, wishlistIds, hapticTap } = useApp();
  const insets = useSafeAreaInsets();
  const bottomOffset = Math.max(insets.bottom, 10);

  return (
    <View
      pointerEvents="box-none"
      style={[styles.floatingWrap, { bottom: bottomOffset }]}
    >
      <View style={styles.dock}>
        {TABS.map((tab) => {
          const isActive = activeTab === tab.key;
          const badgeCount =
            tab.key === 'cart' ? cartCount : tab.key === 'wishlist' ? wishlistIds.size : 0;
          const showUpdateDot = tab.key === 'account' && hasAppUpdate;

          return (
            <Pressable
              key={tab.key}
              onPress={() => {
                hapticTap('light');
                resetToTab(tab.key);
              }}
              style={({ pressed }) => [
                styles.tabBtn,
                isActive && styles.tabBtnActive,
                pressed && styles.tabBtnPressed,
              ]}
              accessibilityRole="tab"
              accessibilityState={{ selected: isActive }}
            >
              <View style={styles.iconWrap}>
                <Ionicons
                  name={isActive ? tab.activeIcon : tab.icon}
                  size={20}
                  color={isActive ? COLORS.gold : '#A1A7B3'}
                />
                {badgeCount > 0 ? (
                  <View style={[styles.badge, tab.key === 'cart' ? styles.badgeGold : styles.badgeCobalt]}>
                    <Text style={[styles.badgeText, tab.key === 'cart' && styles.badgeGoldText]}>
                      {badgeCount > 99 ? '99+' : badgeCount}
                    </Text>
                  </View>
                ) : showUpdateDot ? (
                  <View style={styles.updateDot} />
                ) : null}
              </View>
              <Text style={[styles.label, isActive && styles.labelActive]} numberOfLines={1}>
                {tab.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  floatingWrap: {
    position: 'absolute',
    left: 14,
    right: 14,
    zIndex: 45,
    alignItems: 'center',
  },
  dock: {
    width: '100%',
    height: 64,
    borderRadius: 32,
    backgroundColor: COLORS.obsidian,
    borderWidth: 1,
    borderColor: 'rgba(255, 255, 255, 0.12)',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 6,
    paddingVertical: 6,
    ...Platform.select({
      ios: {
        shadowColor: '#0A0B0D',
        shadowOffset: { width: 0, height: 10 },
        shadowOpacity: 0.28,
        shadowRadius: 20,
      },
      android: {
        elevation: 12,
      },
      default: {
        boxShadow: '0 10px 28px rgba(10, 11, 13, 0.26)',
      },
    }),
  },
  tabBtn: {
    flex: 1,
    height: 50,
    borderRadius: 25,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  tabBtnActive: {
    backgroundColor: 'rgba(255, 255, 255, 0.12)',
  },
  tabBtnPressed: {
    opacity: 0.8,
  },
  iconWrap: {
    position: 'relative',
    width: 28,
    height: 22,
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
    borderWidth: 1.5,
    borderColor: COLORS.obsidian,
  },
  badgeGold: {
    backgroundColor: COLORS.gold,
  },
  badgeCobalt: {
    backgroundColor: COLORS.cobalt,
  },
  badgeText: {
    fontSize: 9.5,
    fontWeight: '800',
    color: COLORS.white,
  },
  badgeGoldText: {
    color: COLORS.obsidian,
  },
  updateDot: {
    position: 'absolute',
    top: -1,
    right: -1,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: COLORS.gold,
    borderWidth: 1.5,
    borderColor: COLORS.obsidian,
  },
  label: {
    fontSize: 10,
    fontWeight: '600',
    color: '#A1A7B3',
    letterSpacing: 0.1,
  },
  labelActive: {
    color: COLORS.white,
    fontWeight: '800',
  },
});
