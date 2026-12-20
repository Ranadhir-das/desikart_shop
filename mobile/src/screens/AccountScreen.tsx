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

import { api, DEFAULT_API_BASE_URL } from '../api/client';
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
    setServerBaseUrl,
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

  const [showServerPanel, setShowServerPanel] = useState(false);
  const [customUrl, setCustomUrl] = useState(baseUrl);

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

  const handleApplyServer = async (url: string) => {
    const clean = url.trim();
    if (!clean.startsWith('http://') && !clean.startsWith('https://')) {
      showToast('URL must start with http:// or https://', 'danger');
      return;
    }
    await setServerBaseUrl(clean);
    setCustomUrl(clean);
    setShowServerPanel(false);
  };

  const initials = (user?.full_name || user?.username || 'D')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');

  const isLiveCloud = baseUrl.includes('pythonanywhere.com');

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <Text style={styles.topTitle}>My Account</Text>
        <Pressable
          onPress={() => {
            hapticTap('light');
            setCustomUrl(baseUrl);
            setShowServerPanel((v) => !v);
          }}
          style={styles.envPill}
        >
          <View style={[styles.envDot, { backgroundColor: isLiveCloud ? COLORS.emerald : COLORS.gold }]} />
          <Text style={styles.envText}>{isLiveCloud ? 'Live API' : 'Local Dev'}</Text>
        </Pressable>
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
        </View>

        {/* Server Switcher Panel */}
        {showServerPanel ? (
          <View style={styles.serverCard}>
            <Text style={styles.serverTitle}>Backend API Server</Text>
            <Text style={styles.serverSub}>
              Switch between live PythonAnywhere production and your local Django server for testing.
            </Text>
            <View style={styles.presetRow}>
              <Pressable
                onPress={() => handleApplyServer(DEFAULT_API_BASE_URL)}
                style={[
                  styles.presetBtn,
                  baseUrl === DEFAULT_API_BASE_URL && styles.presetBtnActive,
                ]}
              >
                <Text
                  style={[
                    styles.presetText,
                    baseUrl === DEFAULT_API_BASE_URL && styles.presetTextActive,
                  ]}
                >
                  Live PythonAnywhere
                </Text>
              </Pressable>
              <Pressable
                onPress={() => handleApplyServer('http://127.0.0.1:8000')}
                style={[
                  styles.presetBtn,
                  baseUrl === 'http://127.0.0.1:8000' && styles.presetBtnActive,
                ]}
              >
                <Text
                  style={[
                    styles.presetText,
                    baseUrl === 'http://127.0.0.1:8000' && styles.presetTextActive,
                  ]}
                >
                  Local (127.0.0.1)
                </Text>
              </Pressable>
            </View>
            <View style={styles.customRow}>
              <TextInput
                value={customUrl}
                onChangeText={setCustomUrl}
                placeholder="https://desikart2.pythonanywhere.com"
                placeholderTextColor={COLORS.inkMuted}
                autoCapitalize="none"
                autoCorrect={false}
                style={[styles.input, { flex: 1 }]}
              />
              <Pressable
                onPress={() => handleApplyServer(customUrl)}
                style={styles.applyUrlBtn}
              >
                <Text style={styles.applyUrlText}>Save</Text>
              </Pressable>
            </View>
          </View>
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
          DesiKart Mobile • Built by Ranadhir
        </Text>
        <View style={{ height: 18 }} />
      </ScrollView>
    </View>
  );
}

function MenuRow({
  icon,
  title,
  subtitle,
  badge,
  onPress,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  title: string;
  subtitle: string;
  badge?: number;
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
      {badge && badge > 0 ? (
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
  menuDivider: {
    height: 1,
    backgroundColor: COLORS.surfaceMuted,
    marginLeft: 64,
  },
  serverCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 10,
  },
  serverTitle: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  serverSub: {
    fontSize: 12,
    color: COLORS.inkMuted,
    lineHeight: 17,
  },
  presetRow: {
    flexDirection: 'row',
    gap: 8,
  },
  presetBtn: {
    flex: 1,
    paddingVertical: 9,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
  },
  presetBtnActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  presetText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  presetTextActive: {
    color: COLORS.white,
  },
  customRow: {
    flexDirection: 'row',
    gap: 8,
  },
  applyUrlBtn: {
    height: 42,
    paddingHorizontal: 16,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.cobalt,
    alignItems: 'center',
    justifyContent: 'center',
  },
  applyUrlText: {
    color: COLORS.white,
    fontSize: 13,
    fontWeight: '800',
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
