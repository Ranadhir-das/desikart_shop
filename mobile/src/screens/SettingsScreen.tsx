import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { DEFAULT_API_BASE_URL } from '../api/client';
import {
  APP_BUILD_NUMBER,
  APP_DISTRIBUTION_CHANNEL,
  APP_VERSION,
} from '../config/appInfo';
import { useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';

export function SettingsScreen() {
  const insets = useSafeAreaInsets();
  const {
    popScreen,
    baseUrl,
    setServerBaseUrl,
    hapticsEnabled,
    setHapticsEnabled,
    autoCheckUpdates,
    setAutoCheckUpdates,
    updateInfo,
    checkingUpdate,
    lastUpdateCheckedAt,
    checkForUpdates,
    refreshUserAndBag,
    showToast,
    hapticTap,
  } = useApp();

  const [customUrl, setCustomUrl] = useState(baseUrl);
  const [syncingData, setSyncingData] = useState(false);

  useEffect(() => {
    setCustomUrl(baseUrl);
  }, [baseUrl]);

  useEffect(() => {
    if (!updateInfo) {
      checkForUpdates(true);
    }
  }, [updateInfo, checkForUpdates]);

  const handleOpenUpdateLink = async () => {
    const target = updateInfo?.download_url || updateInfo?.apk_download_url || '';
    if (!target) {
      showToast(
        'No APK download URL attached yet. Add one in Django Admin → App Releases.',
        'danger'
      );
      return;
    }
    try {
      hapticTap('success');
      const supported = await Linking.canOpenURL(target);
      if (supported) {
        await Linking.openURL(target);
      } else {
        showToast(`Open this link to install: ${target}`);
      }
    } catch {
      showToast('Could not open the update download link.', 'danger');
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
  };

  const handleSyncNow = async () => {
    setSyncingData(true);
    await Promise.all([refreshUserAndBag(), checkForUpdates(true)]);
    setSyncingData(false);
    hapticTap('success');
    showToast('App data refreshed from server', 'success');
  };

  const platformLabel =
    Platform.OS === 'android' ? 'Android' : Platform.OS === 'ios' ? 'iOS' : 'Web Preview';
  const hasUpdate = Boolean(updateInfo?.update_available);

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Pressable onPress={popScreen} hitSlop={10} style={styles.backBtn} accessibilityLabel="Back">
          <Ionicons name="arrow-back" size={22} color={COLORS.obsidian} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Settings</Text>
          <Text style={styles.headerSub}>In-app updates, server & preferences</Text>
        </View>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={[
          styles.scrollContent,
          { paddingBottom: Math.max(insets.bottom, 20) + 16 },
        ]}
        showsVerticalScrollIndicator={false}
      >
        {/* 1. In-App Software Update Card */}
        <View style={styles.card}>
          <View style={styles.cardTitleRow}>
            <View style={styles.sectionIconWrap}>
              <Ionicons name="cloud-download-outline" size={18} color={COLORS.cobalt} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.cardTitle}>In-App Updates</Text>
              <Text style={styles.cardSub}>Direct release channel (no Play Store needed)</Text>
            </View>
            <View style={[styles.statusPill, hasUpdate ? styles.statusGold : styles.statusGreen]}>
              <Text
                style={[
                  styles.statusPillText,
                  hasUpdate ? styles.statusGoldText : styles.statusGreenText,
                ]}
              >
                {hasUpdate ? `v${updateInfo?.latest_version} Ready` : 'Up to Date'}
              </Text>
            </View>
          </View>

          <View style={styles.versionMetaRow}>
            <View style={styles.metaChip}>
              <Text style={styles.metaChipLabel}>Installed</Text>
              <Text style={styles.metaChipVal}>
                v{APP_VERSION} (Build {APP_BUILD_NUMBER})
              </Text>
            </View>
            <View style={styles.metaChip}>
              <Text style={styles.metaChipLabel}>Platform</Text>
              <Text style={styles.metaChipVal}>{platformLabel}</Text>
            </View>
          </View>

          {hasUpdate && updateInfo ? (
            <View style={styles.updateHighlight}>
              <View style={styles.updateHeadRow}>
                <View style={styles.newTag}>
                  <Ionicons name="sparkles" size={11} color={COLORS.obsidian} />
                  <Text style={styles.newTagText}>
                    {updateInfo.is_mandatory ? 'IMPORTANT UPDATE' : 'NEW RELEASE AVAILABLE'}
                  </Text>
                </View>
                {updateInfo.released_at ? (
                  <Text style={styles.releaseDate}>{updateInfo.released_at}</Text>
                ) : null}
              </View>

              <Text style={styles.updateTitle}>
                DesiKart v{updateInfo.latest_version} (Build {updateInfo.build_number})
              </Text>
              <Text style={styles.updateNotes}>{updateInfo.release_notes}</Text>

              <Pressable
                onPress={handleOpenUpdateLink}
                style={({ pressed }) => [styles.installBtn, pressed && { opacity: 0.88 }]}
              >
                <Ionicons name="download-outline" size={17} color={COLORS.obsidian} />
                <Text style={styles.installBtnText}>Download & Install Update</Text>
              </Pressable>

              <Text style={styles.sideloadHint}>
                Downloads the latest signed APK directly. On Android, tap the downloaded file to
                update in place.
              </Text>
            </View>
          ) : (
            <View style={styles.upToDateBox}>
              <Ionicons name="checkmark-circle" size={19} color={COLORS.emerald} />
              <View style={{ flex: 1 }}>
                <Text style={styles.upToDateTitle}>DesiKart v{APP_VERSION} is up to date</Text>
                <Text style={styles.upToDateSub}>
                  {updateInfo?.release_notes ||
                    'Future direct APK releases published in Django Admin will appear here.'}
                  {lastUpdateCheckedAt ? ` · Checked ${lastUpdateCheckedAt}` : ''}
                </Text>
              </View>
            </View>
          )}

          <Pressable
            onPress={() => checkForUpdates(false)}
            disabled={checkingUpdate}
            style={({ pressed }) => [styles.checkBtn, pressed && { opacity: 0.85 }]}
          >
            {checkingUpdate ? (
              <ActivityIndicator size="small" color={COLORS.white} />
            ) : (
              <>
                <Ionicons name="refresh" size={16} color={COLORS.gold} />
                <Text style={styles.checkBtnText}>Check for Updates</Text>
              </>
            )}
          </Pressable>

          <View style={styles.divider} />

          <View style={styles.switchRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>Auto-check on app launch</Text>
              <Text style={styles.rowSub}>Notify automatically when a new build is live</Text>
            </View>
            <Switch
              value={autoCheckUpdates}
              onValueChange={(val) => {
                hapticTap('light');
                setAutoCheckUpdates(val);
              }}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.cobalt }}
              thumbColor={COLORS.white}
            />
          </View>

          <View style={styles.tipBox}>
            <Ionicons name="information-circle-outline" size={16} color={COLORS.cobalt} />
            <Text style={styles.tipText}>
              Admin tip: Publish future updates from{' '}
              <Text style={styles.tipBold}>Django Admin → App Releases</Text> with your new version
              number &amp; APK download link.
            </Text>
          </View>
        </View>

        {/* 2. Preferences Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>App Preferences</Text>

          <View style={styles.switchRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>Haptic Feedback</Text>
              <Text style={styles.rowSub}>Subtle vibrations on button presses &amp; cart actions</Text>
            </View>
            <Switch
              value={hapticsEnabled}
              onValueChange={(val) => {
                setHapticsEnabled(val);
              }}
              trackColor={{ false: COLORS.borderStrong, true: COLORS.cobalt }}
              thumbColor={COLORS.white}
            />
          </View>

          <View style={styles.divider} />

          <Pressable
            onPress={handleSyncNow}
            disabled={syncingData}
            style={({ pressed }) => [styles.actionRow, pressed && { opacity: 0.7 }]}
          >
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle}>Refresh Synced Data</Text>
              <Text style={styles.rowSub}>Re-sync profile, cart, wishlist &amp; release status</Text>
            </View>
            {syncingData ? (
              <ActivityIndicator size="small" color={COLORS.cobalt} />
            ) : (
              <Ionicons name="sync-outline" size={19} color={COLORS.cobalt} />
            )}
          </Pressable>
        </View>

        {/* 3. Backend Server Connection */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Backend API Server</Text>
          <Text style={styles.cardSub}>
            Connect to live PythonAnywhere or switch to your local Django server during development.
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
              style={styles.urlInput}
            />
            <Pressable onPress={() => handleApplyServer(customUrl)} style={styles.saveUrlBtn}>
              <Text style={styles.saveUrlText}>Save</Text>
            </Pressable>
          </View>
        </View>

        {/* 4. About Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>About DesiKart Mobile</Text>
          <View style={styles.aboutRow}>
            <Text style={styles.aboutLabel}>App Version</Text>
            <Text style={styles.aboutVal}>
              v{APP_VERSION} (Build {APP_BUILD_NUMBER})
            </Text>
          </View>
          <View style={styles.aboutRow}>
            <Text style={styles.aboutLabel}>Release Channel</Text>
            <Text style={styles.aboutVal}>{APP_DISTRIBUTION_CHANNEL}</Text>
          </View>
          <View style={styles.aboutRow}>
            <Text style={styles.aboutLabel}>Active Server</Text>
            <Text style={styles.aboutVal} numberOfLines={1}>
              {baseUrl.replace(/^https?:\/\//, '')}
            </Text>
          </View>
          <View style={styles.aboutRow}>
            <Text style={styles.aboutLabel}>Built By</Text>
            <Text style={styles.aboutVal}>Ranadhir</Text>
          </View>
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.surface,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  backBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  headerSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    padding: 14,
    gap: 12,
  },
  card: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 15,
    gap: 11,
  },
  cardTitleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  sectionIconWrap: {
    width: 36,
    height: 36,
    borderRadius: 12,
    backgroundColor: COLORS.cobaltSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cardTitle: {
    fontSize: 15,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  cardSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 1,
    lineHeight: 16,
  },
  statusPill: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  statusGreen: {
    backgroundColor: COLORS.emeraldSoft,
  },
  statusGold: {
    backgroundColor: COLORS.gold,
  },
  statusPillText: {
    fontSize: 11,
    fontWeight: '800',
  },
  statusGreenText: {
    color: COLORS.emerald,
  },
  statusGoldText: {
    color: COLORS.obsidian,
  },
  versionMetaRow: {
    flexDirection: 'row',
    gap: 8,
  },
  metaChip: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.border,
    paddingHorizontal: 11,
    paddingVertical: 8,
  },
  metaChipLabel: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  metaChipVal: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.obsidian,
    marginTop: 2,
  },
  updateHighlight: {
    backgroundColor: COLORS.obsidian,
    borderRadius: RADIUS.md,
    padding: 14,
    gap: 8,
  },
  updateHeadRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  newTag: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.gold,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  newTagText: {
    fontSize: 9.5,
    fontWeight: '900',
    color: COLORS.obsidian,
    letterSpacing: 0.4,
  },
  releaseDate: {
    fontSize: 11,
    color: '#9CA3AF',
    fontWeight: '600',
  },
  updateTitle: {
    fontSize: 16,
    fontWeight: '900',
    color: COLORS.white,
  },
  updateNotes: {
    fontSize: 12.5,
    color: '#D1D5DB',
    lineHeight: 18,
  },
  installBtn: {
    marginTop: 4,
    height: 44,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.gold,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 7,
  },
  installBtnText: {
    fontSize: 13.5,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  sideloadHint: {
    fontSize: 11,
    color: '#9CA3AF',
    lineHeight: 16,
  },
  upToDateBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 9,
    backgroundColor: COLORS.emeraldSoft,
    borderWidth: 1,
    borderColor: '#BBF7D0',
    borderRadius: RADIUS.sm,
    padding: 11,
  },
  upToDateTitle: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.emerald,
  },
  upToDateSub: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
    lineHeight: 17,
    marginTop: 2,
  },
  checkBtn: {
    height: 43,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 7,
  },
  checkBtnText: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '800',
  },
  divider: {
    height: 1,
    backgroundColor: COLORS.surfaceMuted,
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  actionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    paddingVertical: 2,
  },
  rowTitle: {
    fontSize: 13.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  rowSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 1,
  },
  tipBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 7,
    backgroundColor: COLORS.cobaltSoft,
    borderRadius: RADIUS.sm,
    padding: 10,
  },
  tipText: {
    flex: 1,
    fontSize: 11.5,
    color: COLORS.cobaltDark,
    lineHeight: 16,
  },
  tipBold: {
    fontWeight: '800',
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
  urlInput: {
    flex: 1,
    minWidth: 0,
    height: 42,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13,
    color: COLORS.obsidian,
  },
  saveUrlBtn: {
    height: 42,
    paddingHorizontal: 16,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.cobalt,
    alignItems: 'center',
    justifyContent: 'center',
  },
  saveUrlText: {
    color: COLORS.white,
    fontSize: 13,
    fontWeight: '800',
  },
  aboutRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  aboutLabel: {
    fontSize: 12.5,
    color: COLORS.inkMuted,
  },
  aboutVal: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    flexShrink: 1,
    textAlign: 'right',
  },
});
