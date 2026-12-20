import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { APP_VERSION } from '../config/appInfo';
import { useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';

export function AccountScreen() {
  const insets = useSafeAreaInsets();
  const {
    token,
    user,
    setUserState,
    cartCount,
    wishlistIds,
    baseUrl,
    updateInfo,
    pushScreen,
    resetToTab,
    logout,
    refreshUserAndBag,
    showToast,
    hapticTap,
  } = useApp();

  const [refreshing, setRefreshing] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [editName, setEditName] = useState(user?.full_name || '');
  const [editPhone, setEditPhone] = useState(user?.profile.phone_number || '');
  const [savingProfile, setSavingProfile] = useState(false);

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshUserAndBag();
    setRefreshing(false);
  };

  const openAuthOr = (action: () => void) => {
    hapticTap('light');
    if (!token) {
      pushScreen({ name: 'auth', mode: 'login' });
      return;
    }
    action();
  };

  const handleSaveProfile = async () => {
    setSavingProfile(true);
    try {
      const res = await api.updateProfile({
        full_name: editName.trim(),
        phone_number: editPhone.replace(/\D/g, '').slice(0, 10),
      });
      setUserState(res.user);
      setEditingProfile(false);
      hapticTap('success');
      showToast('Profile details saved', 'success');
    } catch (err: any) {
      showToast(err?.message || 'Could not update profile', 'danger');
    } finally {
      setSavingProfile(false);
    }
  };

  const initials = (user?.full_name || user?.username || 'D')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');

  const isLiveCloud = baseUrl.includes('pythonanywhere.com');
  const hasUpdate = Boolean(updateInfo?.update_available);

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <Text style={styles.topTitle}>My Account</Text>
        <View style={styles.topRight}>
          <Pressable
            onPress={() => {
              hapticTap('light');
              pushScreen({ name: 'settings' });
            }}
            style={styles.envPill}
          >
            <View
              style={[styles.envDot, { backgroundColor: isLiveCloud ? COLORS.emerald : COLORS.gold }]}
            />
            <Text style={styles.envText}>{isLiveCloud ? 'Live API' : 'Local Dev'}</Text>
          </Pressable>
          <Pressable
            onPress={() => {
              hapticTap('light');
              pushScreen({ name: 'settings' });
            }}
            style={styles.gearBtn}
            accessibilityLabel="Settings and App Updates"
          >
            <Ionicons name="settings-outline" size={20} color={COLORS.obsidian} />
            {hasUpdate ? <View style={styles.gearDot} /> : null}
          </Pressable>
        </View>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      >
        {/* Profile Identity Card */}
        {token && user ? (
          <View style={styles.profileCard}>
            <View style={styles.profileTop}>
              <View style={styles.avatar}>
                <Text style={styles.avatarText}>{initials || 'U'}</Text>
              </View>
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text style={styles.userName} numberOfLines={1}>
                  {user.full_name}
                </Text>
                <Text style={styles.userEmail} numberOfLines={1}>
                  {user.email || `@${user.username}`}
                </Text>
                {user.profile.phone_number ? (
                  <Text style={styles.userPhone}>+91 {user.profile.phone_number}</Text>
                ) : null}
              </View>
              <Pressable
                onPress={() => {
                  setEditName(user.full_name);
                  setEditPhone(user.profile.phone_number || '');
                  setEditingProfile((v) => !v);
                }}
                style={styles.editIconBtn}
              >
                <Ionicons
                  name={editingProfile ? 'close' : 'create-outline'}
                  size={18}
                  color={COLORS.obsidian}
                />
              </Pressable>
            </View>

            {editingProfile ? (
              <View style={styles.editForm}>
                <TextInput
                  value={editName}
                  onChangeText={setEditName}
                  placeholder="Full Name"
                  placeholderTextColor={COLORS.inkMuted}
                  style={styles.input}
                />
                <TextInput
                  value={editPhone}
                  onChangeText={(t) => setEditPhone(t.replace(/\D/g, '').slice(0, 10))}
                  placeholder="10-digit Mobile Number"
                  placeholderTextColor={COLORS.inkMuted}
                  keyboardType="phone-pad"
                  style={styles.input}
                />
                <Pressable
                  onPress={handleSaveProfile}
                  disabled={savingProfile}
                  style={styles.saveProfileBtn}
                >
                  {savingProfile ? (
                    <ActivityIndicator size="small" color={COLORS.white} />
                  ) : (
                    <Text style={styles.saveProfileText}>Save Changes</Text>
                  )}
                </Pressable>
              </View>
            ) : (
              <Pressable
                onPress={() => pushScreen({ name: 'addresses' })}
                style={styles.locationStrip}
              >
                <Ionicons name="location-sharp" size={14} color={COLORS.cobalt} />
                <Text style={styles.locationText} numberOfLines={1}>
                  {user.profile.location_summary || 'Set your delivery city & pincode'}
                </Text>
                <Ionicons name="chevron-forward" size={14} color={COLORS.inkMuted} />
              </Pressable>
            )}

            {/* Quick Stats Tiles */}
            <View style={styles.statsRow}>
              <Pressable
                onPress={() => pushScreen({ name: 'orders' })}
                style={styles.statTile}
              >
                <Text style={styles.statNum}>{user.counts.orders}</Text>
                <Text style={styles.statLabel}>Orders</Text>
              </Pressable>
              <Pressable
                onPress={() => pushScreen({ name: 'addresses' })}
                style={styles.statTile}
              >
                <Text style={styles.statNum}>{user.counts.addresses}</Text>
                <Text style={styles.statLabel}>Addresses</Text>
              </Pressable>
              <Pressable
                onPress={() => resetToTab('wishlist')}
                style={styles.statTile}
              >
                <Text style={styles.statNum}>{wishlistIds.size}</Text>
                <Text style={styles.statLabel}>Saved</Text>
              </Pressable>
            </View>
          </View>
        ) : (
          <View style={styles.guestCard}>
            <View style={styles.guestIcon}>
              <Ionicons name="person-outline" size={26} color={COLORS.white} />
            </View>
            <Text style={styles.guestTitle}>Sign in to DesiKart</Text>
            <Text style={styles.guestSub}>
              Track orders, save multiple delivery addresses, and unlock personalized AI deals.
            </Text>
            <View style={styles.guestBtns}>
              <Pressable
                onPress={() => pushScreen({ name: 'auth', mode: 'login' })}
                style={styles.guestPrimary}
              >
                <Text style={styles.guestPrimaryText}>Sign In</Text>
              </Pressable>
              <Pressable
                onPress={() => pushScreen({ name: 'auth', mode: 'register' })}
                style={styles.guestSecondary}
              >
                <Text style={styles.guestSecondaryText}>Create Account</Text>
              </Pressable>
            </View>
          </View>
        )}

        {/* Master-Detail Menu List */}
        <View style={styles.menuCard}>
          <MenuRow
            icon="cube-outline"
            title="My Orders"
            subtitle="Track packages, cancel, or rate items"
            badge={user?.counts.orders}
            onPress={() => openAuthOr(() => pushScreen({ name: 'orders' }))}
          />
          <View style={styles.menuDivider} />
          <MenuRow
            icon="location-outline"
            title="Saved Addresses & GPS"
            subtitle="Manage shipping addresses & current zone"
            badge={user?.counts.addresses}
            onPress={() => openAuthOr(() => pushScreen({ name: 'addresses' }))}
          />
          <View style={styles.menuDivider} />
          <MenuRow
            icon="heart-outline"
            title="Saved Items"
            subtitle="Your bookmarked products & deals"
            badge={wishlistIds.size}
            onPress={() => resetToTab('wishlist')}
          />
          <View style={styles.menuDivider} />
          <MenuRow
            icon="cart-outline"
            title="Shopping Cart"
            subtitle="Review bag, coupons & checkout"
            badge={cartCount}
            onPress={() => resetToTab('cart')}
          />
          <View style={styles.menuDivider} />
          <MenuRow
            icon="settings-outline"
            title="Settings & App Updates"
            subtitle={
              hasUpdate
                ? `New version v${updateInfo?.latest_version} ready to install`
                : `In-app updates (v${APP_VERSION}), server & haptics`
            }
            tag={hasUpdate ? 'UPDATE' : `v${APP_VERSION}`}
            tagHighlight={hasUpdate}
            onPress={() => {
              hapticTap('light');
              pushScreen({ name: 'settings' });
            }}
          />
        </View>

        {hasUpdate && updateInfo ? (
          <Pressable
            onPress={() => {
              hapticTap('light');
              pushScreen({ name: 'settings' });
            }}
            style={styles.updateBanner}
          >
            <View style={styles.updateBannerIcon}>
              <Ionicons name="cloud-download" size={18} color={COLORS.obsidian} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.updateBannerTitle}>
                DesiKart v{updateInfo.latest_version} Available
              </Text>
              <Text style={styles.updateBannerSub} numberOfLines={1}>
                Tap to view changelog &amp; install direct update
              </Text>
            </View>
            <Ionicons name="chevron-forward" size={17} color={COLORS.gold} />
          </Pressable>
        ) : null}

        {token ? (
          <Pressable
            onPress={() => {
              hapticTap('warning');
              logout();
            }}
            style={styles.logoutBtn}
          >
            <Ionicons name="log-out-outline" size={18} color={COLORS.danger} />
            <Text style={styles.logoutText}>Sign Out</Text>
          </Pressable>
        ) : null}

        <Text style={styles.footerCredit}>
          DesiKart Mobile v{APP_VERSION} • Built by Ranadhir
        </Text>
        <View style={{ height: 100 }} />
      </ScrollView>
    </View>
  );
}

function MenuRow({
  icon,
  title,
  subtitle,
  badge,
  tag,
  tagHighlight,
  onPress,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  title: string;
  subtitle: string;
  badge?: number;
  tag?: string;
  tagHighlight?: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      style={({ pressed }) => [styles.menuRow, pressed && { backgroundColor: COLORS.surface }]}
    >
      <View style={styles.menuIconWrap}>
        <Ionicons name={icon} size={20} color={COLORS.obsidian} />
      </View>
      <View style={{ flex: 1, minWidth: 0 }}>
        <Text style={styles.menuTitle}>{title}</Text>
        <Text style={styles.menuSub} numberOfLines={1}>
          {subtitle}
        </Text>
      </View>
      {tag ? (
        <View style={[styles.menuTag, tagHighlight && styles.menuTagGold]}>
          <Text style={[styles.menuTagText, tagHighlight && styles.menuTagGoldText]}>{tag}</Text>
        </View>
      ) : badge && badge > 0 ? (
        <View style={styles.menuBadge}>
          <Text style={styles.menuBadgeText}>{badge}</Text>
        </View>
      ) : null}
      <Ionicons name="chevron-forward" size={17} color={COLORS.inkMuted} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.surface,
  },
  topBar: {
    backgroundColor: COLORS.white,
    paddingHorizontal: 16,
    paddingVertical: 13,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  topTitle: {
    fontSize: 19,
    fontWeight: '800',
    color: COLORS.obsidian,
    letterSpacing: -0.3,
  },
  topRight: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  gearBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  gearDot: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: COLORS.gold,
    borderWidth: 1.5,
    borderColor: COLORS.white,
  },
  envPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  envDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
  },
  envText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    padding: 14,
    gap: 12,
  },
  profileCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 16,
    gap: 12,
  },
  profileTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  avatar: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarText: {
    color: COLORS.gold,
    fontSize: 18,
    fontWeight: '900',
  },
  userName: {
    fontSize: 17,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  userEmail: {
    fontSize: 12.5,
    color: COLORS.inkMuted,
    marginTop: 1,
  },
  userPhone: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
    fontWeight: '600',
    marginTop: 2,
  },
  editIconBtn: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  editForm: {
    gap: 8,
    paddingTop: 4,
  },
  input: {
    height: 42,
    minWidth: 0,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13.5,
    color: COLORS.obsidian,
  },
  saveProfileBtn: {
    height: 42,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  saveProfileText: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '800',
  },
  locationStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    backgroundColor: COLORS.cobaltSoft,
    borderRadius: RADIUS.sm,
    paddingHorizontal: 11,
    paddingVertical: 9,
  },
  locationText: {
    flex: 1,
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.cobaltDark,
  },
  statsRow: {
    flexDirection: 'row',
    gap: 8,
  },
  statTile: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    paddingVertical: 10,
    alignItems: 'center',
  },
  statNum: {
    fontSize: 16,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  statLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: COLORS.inkMuted,
    marginTop: 1,
  },
  guestCard: {
    backgroundColor: COLORS.obsidian,
    borderRadius: RADIUS.lg,
    padding: 18,
    gap: 8,
  },
  guestIcon: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: 'rgba(255,255,255,0.14)',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 2,
  },
  guestTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: COLORS.white,
  },
  guestSub: {
    fontSize: 13,
    color: '#D1D5DB',
    lineHeight: 19,
    marginBottom: 6,
  },
  guestBtns: {
    flexDirection: 'row',
    gap: 10,
  },
  guestPrimary: {
    flex: 1,
    height: 42,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.gold,
    alignItems: 'center',
    justifyContent: 'center',
  },
  guestPrimaryText: {
    color: COLORS.obsidian,
    fontSize: 13.5,
    fontWeight: '800',
  },
  guestSecondary: {
    flex: 1,
    height: 42,
    borderRadius: RADIUS.sm,
    backgroundColor: 'rgba(255,255,255,0.12)',
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,0.22)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  guestSecondaryText: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '700',
  },
  menuCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    overflow: 'hidden',
  },
  menuRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 14,
  },
  menuIconWrap: {
    width: 38,
    height: 38,
    borderRadius: 11,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuTitle: {
    fontSize: 14.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  menuSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 1,
  },
  menuBadge: {
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  menuBadgeText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  menuTag: {
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  menuTagGold: {
    backgroundColor: COLORS.gold,
  },
  menuTagText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.inkSecondary,
  },
  menuTagGoldText: {
    color: COLORS.obsidian,
  },
  menuDivider: {
    height: 1,
    backgroundColor: COLORS.surfaceMuted,
    marginLeft: 64,
  },
  updateBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
    backgroundColor: COLORS.obsidian,
    borderRadius: RADIUS.md,
    padding: 13,
  },
  updateBannerIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.gold,
    alignItems: 'center',
    justifyContent: 'center',
  },
  updateBannerTitle: {
    fontSize: 13.5,
    fontWeight: '800',
    color: COLORS.white,
  },
  updateBannerSub: {
    fontSize: 11.5,
    color: '#D1D5DB',
    marginTop: 1,
  },
  logoutBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: '#FECACA',
    paddingVertical: 13,
  },
  logoutText: {
    fontSize: 14,
    fontWeight: '800',
    color: COLORS.danger,
  },
  footerCredit: {
    textAlign: 'center',
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 6,
  },
});
