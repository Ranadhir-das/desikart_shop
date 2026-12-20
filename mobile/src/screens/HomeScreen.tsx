import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { BrandLogo } from '../components/BrandLogo';
import { ProductCard } from '../components/ProductCard';
import { Skeleton } from '../components/Skeleton';
import { useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';
import type { HomePayload, ProductCardItem } from '../types/api';

const TRUST_ITEMS: { icon: keyof typeof Ionicons.glyphMap; title: string; sub: string }[] = [
  { icon: 'cube-outline', title: 'Fast Delivery', sub: 'Free shipping across India' },
  { icon: 'refresh-outline', title: '1-Tap Cancel', sub: 'Instant cancel while pending' },
  { icon: 'cash-outline', title: 'Pay on Delivery', sub: 'Trusted COD checkout' },
  { icon: 'shield-checkmark-outline', title: 'Verified Reviews', sub: 'Real buyer ratings only' },
];

const BUDGET_PRESETS: { key: string; label: string; min?: string; max?: string }[] = [
  { key: 'auto', label: 'Smart Auto' },
  { key: 'u500', label: 'Under ₹500', max: '500' },
  { key: 'u1000', label: 'Under ₹1,000', max: '1000' },
  { key: 'u2000', label: 'Under ₹2,000', max: '2000' },
  { key: '2k5k', label: '₹2K – ₹5K', min: '2000', max: '5000' },
];

export function HomeScreen() {
  const { user, baseUrl, pushScreen, openExplore, hapticTap, showToast, token } = useApp();
  const insets = useSafeAreaInsets();
  const { width: winWidth } = useWindowDimensions();
  const effectiveWidth = Platform.OS === 'web' && winWidth > 520 ? 430 : winWidth;
  const heroCardWidth = Math.min(effectiveWidth - 28, 402);

  const [data, setData] = useState<HomePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSlide, setActiveSlide] = useState(0);

  // Interactive Smart Budget Finder state
  const [budgetPreset, setBudgetPreset] = useState('auto');
  const [customMax, setCustomMax] = useState('');
  const [budgetSummary, setBudgetSummary] = useState('');
  const [budgetItems, setBudgetItems] = useState<ProductCardItem[]>([]);
  const [budgetLoading, setBudgetLoading] = useState(false);

  const loadHome = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const res = await api.getHome();
      setData(res);
      setBudgetSummary(res.budget.summary_label);
      setBudgetItems(res.budget.items);
      setBudgetPreset('auto');
      setCustomMax('');
    } catch (err: any) {
      setError(err?.message || 'Could not load DesiKart storefront.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadHome(false);
  }, [loadHome, baseUrl, token]);

  const applyBudgetFilter = async (presetKey: string, min?: string, max?: string) => {
    hapticTap('light');
    setBudgetPreset(presetKey);
    if (presetKey !== 'custom') setCustomMax(max || '');
    setBudgetLoading(true);
    try {
      const res = await api.getBudgetRecommendations({
        min_budget: min,
        max_budget: max,
        limit: 6,
      });
      setBudgetSummary(res.summary_label);
      setBudgetItems(res.items);
    } catch (err: any) {
      showToast(err?.message || 'Could not refresh budget picks', 'danger');
    } finally {
      setBudgetLoading(false);
    }
  };

  const handleCustomBudgetSubmit = () => {
    const clean = customMax.replace(/[^\d]/g, '');
    if (!clean) {
      applyBudgetFilter('auto');
      return;
    }
    applyBudgetFilter('custom', undefined, clean);
  };

  const deliveryLabel = user?.profile.location_summary || 'Pan-India Delivery';

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      {/* Compact Sticky Top Brand + Location + Search Bar */}
      <View style={styles.header}>
        <View style={styles.headerTopRow}>
          <BrandLogo compact />
          <Pressable
            onPress={() => {
              hapticTap('light');
              if (user) pushScreen({ name: 'addresses' });
              else pushScreen({ name: 'auth', mode: 'login' });
            }}
            style={styles.locPill}
          >
            <Ionicons name="location" size={13} color={COLORS.gold} />
            <Text style={styles.locText} numberOfLines={1}>
              {deliveryLabel}
            </Text>
            <Ionicons name="chevron-down" size={12} color={COLORS.inkMuted} />
          </Pressable>
        </View>

        <Pressable
          onPress={() => {
            hapticTap('light');
            openExplore({});
          }}
          style={styles.searchBar}
        >
          <Ionicons name="search" size={17} color={COLORS.inkMuted} />
          <Text style={styles.searchPlaceholder}>Search electronics, fashion, footwear &amp; more...</Text>
        </Pressable>
      </View>

      {loading && !data ? (
        <ScrollView contentContainerStyle={styles.scrollBody} showsVerticalScrollIndicator={false}>
          <Skeleton height={180} radius={RADIUS.lg} style={{ marginBottom: 14 }} />
          <View style={styles.skelRow}>
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} width={68} height={68} radius={34} />
            ))}
          </View>
          <Skeleton width="55%" height={18} style={{ marginTop: 22, marginBottom: 12 }} />
          <View style={styles.skelRow}>
            <Skeleton width={156} height={220} radius={RADIUS.md} />
            <Skeleton width={156} height={220} radius={RADIUS.md} />
          </View>
        </ScrollView>
      ) : error && !data ? (
        <View style={styles.errorBox}>
          <Ionicons name="cloud-offline-outline" size={44} color={COLORS.inkMuted} />
          <Text style={styles.errorTitle}>Couldn&apos;t connect to DesiKart</Text>
          <Text style={styles.errorSub}>{error}</Text>
          <Pressable onPress={() => loadHome(false)} style={styles.retryBtn}>
            <Text style={styles.retryText}>Try Again</Text>
          </Pressable>
        </View>
      ) : data ? (
        <ScrollView
          contentContainerStyle={styles.scrollBody}
          showsVerticalScrollIndicator={false}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => loadHome(true)}
              tintColor={COLORS.obsidian}
            />
          }
        >
          {/* 1. Swipeable Hero Promo Carousel */}
          <ScrollView
            horizontal
            pagingEnabled={false}
            snapToInterval={heroCardWidth + 12}
            decelerationRate="fast"
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.heroList}
            onMomentumScrollEnd={(e) => {
              const idx = Math.round(e.nativeEvent.contentOffset.x / (heroCardWidth + 12));
              setActiveSlide(Math.max(0, Math.min(idx, data.hero_banners.length - 1)));
            }}
          >
            {data.hero_banners.map((banner) => (
              <Pressable
                key={banner.id}
                onPress={() => {
                  hapticTap('light');
                  if (banner.product_id) pushScreen({ name: 'product', productId: banner.product_id });
                  else openExplore({ category: banner.category_slug });
                }}
                style={[styles.heroCard, { width: heroCardWidth, backgroundColor: banner.bg_start }]}
              >
                <View style={styles.heroCopy}>
                  <Text style={styles.heroKicker}>{banner.kicker}</Text>
                  <Text style={styles.heroTitle}>{banner.title}</Text>
                  <Text style={styles.heroOffer}>{banner.offer}</Text>
                  <View style={styles.heroCta}>
                    <Text style={styles.heroCtaText}>Shop Now</Text>
                    <Ionicons name="arrow-forward" size={13} color={COLORS.obsidian} />
                  </View>
                </View>

                {banner.product_image_url ? (
                  <View style={styles.heroThumbCard}>
                    <Image
                      source={{ uri: banner.product_image_url }}
                      style={styles.heroThumbImg}
                      resizeMode="contain"
                    />
                    {banner.product_price ? (
                      <Text style={styles.heroThumbPrice}>{formatINR(banner.product_price)}</Text>
                    ) : null}
                  </View>
                ) : null}
              </Pressable>
            ))}
          </ScrollView>

          <View style={styles.heroDots}>
            {data.hero_banners.map((b, i) => (
              <View key={b.id} style={[styles.dot, activeSlide === i && styles.dotActive]} />
            ))}
          </View>

          {/* 2. Swipeable Trust Guarantees */}
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.trustList}
          >
            {TRUST_ITEMS.map((t) => (
              <View key={t.title} style={styles.trustCard}>
                <View style={styles.trustIcon}>
                  <Ionicons name={t.icon} size={17} color={COLORS.obsidian} />
                </View>
                <View>
                  <Text style={styles.trustTitle}>{t.title}</Text>
                  <Text style={styles.trustSub}>{t.sub}</Text>
                </View>
              </View>
            ))}
          </ScrollView>

          {/* 3. Circular Top Categories Strip */}
          <View style={styles.sectionHead}>
            <View>
              <Text style={styles.sectionTitle}>
                Shop By <Text style={styles.sectionAccent}>Category</Text>
              </Text>
            </View>
            <Pressable onPress={() => openExplore({})} style={styles.viewAllPill}>
              <Text style={styles.viewAllText}>VIEW ALL</Text>
            </Pressable>
          </View>

          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.catList}
          >
            {data.categories.map((cat) => (
              <Pressable
                key={cat.id}
                onPress={() => {
                  hapticTap('light');
                  openExplore({ category: cat.slug });
                }}
                style={styles.catItem}
              >
                <View style={styles.catAvatar}>
                  {cat.image_url ? (
                    <Image source={{ uri: cat.image_url }} style={styles.catImg} resizeMode="cover" />
                  ) : (
                    <Ionicons name="pricetags-outline" size={24} color={COLORS.cobalt} />
                  )}
                </View>
                <Text style={styles.catLabel} numberOfLines={1}>
                  {cat.name}
                </Text>
              </Pressable>
            ))}
          </ScrollView>

          {/* 4. Today's Deals (Hybrid AI Top Picks) */}
          {data.deals.length > 0 ? (
            <View style={styles.section}>
              <View style={styles.sectionHead}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.sectionTitle}>
                    Today&apos;s <Text style={styles.sectionAccent}>Deals</Text>
                  </Text>
                  <Text style={styles.sectionSub}>AI-ranked essentials matched to ratings &amp; value</Text>
                </View>
                <Pressable onPress={() => openExplore({ sort: 'rating' })} style={styles.viewAllPill}>
                  <Text style={styles.viewAllText}>VIEW ALL</Text>
                </Pressable>
              </View>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carouselList}
              >
                {data.deals.map((item) => (
                  <ProductCard
                    key={item.id}
                    item={item}
                    width={156}
                    onPress={() => pushScreen({ name: 'product', productId: item.id })}
                  />
                ))}
              </ScrollView>
            </View>
          ) : null}

          {/* 5. Interactive Smart Budget Finder */}
          <View style={styles.section}>
            <View style={styles.sectionHead}>
              <View style={{ flex: 1 }}>
                <Text style={styles.sectionTitle}>
                  Within Your <Text style={styles.sectionAccent}>Budget</Text>
                </Text>
                <Text style={styles.sectionSub}>{budgetSummary}</Text>
              </View>
              {budgetLoading ? <ActivityIndicator size="small" color={COLORS.obsidian} /> : null}
            </View>

            <View style={styles.budgetBox}>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.budgetChipRow}
              >
                {BUDGET_PRESETS.map((preset) => {
                  const active = budgetPreset === preset.key;
                  const label =
                    preset.key === 'auto' &&
                    data.budget.has_personal_budget &&
                    data.budget.overall_budget
                      ? `Smart Auto (~${formatINR(data.budget.overall_budget)})`
                      : preset.label;
                  return (
                    <Pressable
                      key={preset.key}
                      onPress={() => applyBudgetFilter(preset.key, preset.min, preset.max)}
                      style={[styles.budgetChip, active && styles.budgetChipActive]}
                    >
                      <Text style={[styles.budgetChipText, active && styles.budgetChipTextActive]}>
                        {label}
                      </Text>
                    </Pressable>
                  );
                })}
              </ScrollView>

              <View style={styles.customBudgetRow}>
                <TextInput
                  value={customMax}
                  onChangeText={setCustomMax}
                  placeholder="Custom max budget (e.g. 1500)"
                  placeholderTextColor={COLORS.inkMuted}
                  keyboardType="numeric"
                  returnKeyType="done"
                  onSubmitEditing={handleCustomBudgetSubmit}
                  style={styles.customBudgetInput}
                />
                <Pressable onPress={handleCustomBudgetSubmit} style={styles.customBudgetBtn}>
                  <Text style={styles.customBudgetBtnText}>Apply</Text>
                </Pressable>
              </View>
            </View>

            {budgetItems.length > 0 ? (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={[styles.carouselList, budgetLoading && { opacity: 0.5 }]}
              >
                {budgetItems.map((item) => (
                  <ProductCard
                    key={item.id}
                    item={item}
                    width={156}
                    onPress={() => pushScreen({ name: 'product', productId: item.id })}
                  />
                ))}
              </ScrollView>
            ) : (
              <View style={styles.emptyBudget}>
                <Text style={styles.emptyBudgetText}>No in-stock products under that cap.</Text>
                <Pressable onPress={() => applyBudgetFilter('auto')}>
                  <Text style={styles.emptyBudgetLink}>Reset to Smart Auto</Text>
                </Pressable>
              </View>
            )}
          </View>

          {/* 6. Recommended For You (Collaborative AI) */}
          {data.recommended.length > 0 ? (
            <View style={styles.section}>
              <View style={styles.sectionHead}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.sectionTitle}>
                    Recommended <Text style={styles.sectionAccent}>For You</Text>
                  </Text>
                  <Text style={styles.sectionSub}>Matched from shoppers with similar taste</Text>
                </View>
              </View>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carouselList}
              >
                {data.recommended.map((item) => (
                  <ProductCard
                    key={item.id}
                    item={item}
                    width={156}
                    onPress={() => pushScreen({ name: 'product', productId: item.id })}
                  />
                ))}
              </ScrollView>
            </View>
          ) : null}

          {/* 7. Recently Viewed */}
          {data.recently_viewed.length >= 2 ? (
            <View style={styles.section}>
              <View style={styles.sectionHead}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.sectionTitle}>
                    Recently <Text style={styles.sectionAccent}>Viewed</Text>
                  </Text>
                  <Text style={styles.sectionSub}>Pick up right where you left off</Text>
                </View>
              </View>
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.carouselList}
              >
                {data.recently_viewed.map((item) => (
                  <ProductCard
                    key={item.id}
                    item={item}
                    width={156}
                    onPress={() => pushScreen({ name: 'product', productId: item.id })}
                  />
                ))}
              </ScrollView>
            </View>
          ) : null}

          {/* 8. 2-Column Trending Arrivals Grid */}
          {data.trending.length > 0 ? (
            <View style={styles.section}>
              <View style={styles.sectionHead}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.sectionTitle}>
                    Explore <Text style={styles.sectionAccent}>Catalog</Text>
                  </Text>
                  <Text style={styles.sectionSub}>Fresh arrivals ready to ship today</Text>
                </View>
                <Pressable onPress={() => openExplore({})} style={styles.viewAllPill}>
                  <Text style={styles.viewAllText}>SEE ALL</Text>
                </Pressable>
              </View>
              <View style={styles.twoColGrid}>
                {data.trending.slice(0, 6).map((item) => (
                  <View key={item.id} style={styles.twoColCell}>
                    <ProductCard
                      item={item}
                      onPress={() => pushScreen({ name: 'product', productId: item.id })}
                    />
                  </View>
                ))}
              </View>
            </View>
          ) : null}
        </ScrollView>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: COLORS.bg,
  },
  header: {
    paddingHorizontal: 14,
    paddingTop: 8,
    paddingBottom: 10,
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    gap: 10,
  },
  headerTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  locPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    maxWidth: '52%',
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADIUS.pill,
  },
  locText: {
    fontSize: 11.5,
    fontWeight: '600',
    color: COLORS.ink,
    flexShrink: 1,
  },
  searchBar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    height: 42,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    paddingHorizontal: 14,
  },
  searchPlaceholder: {
    fontSize: 13,
    color: COLORS.inkMuted,
    flex: 1,
  },
  scrollBody: {
    paddingTop: 14,
    paddingBottom: 104,
  },
  skelRow: {
    flexDirection: 'row',
    gap: 12,
    paddingHorizontal: 14,
  },
  errorBox: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 28,
    gap: 10,
  },
  errorTitle: {
    fontSize: 17,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  errorSub: {
    fontSize: 13,
    color: COLORS.inkMuted,
    textAlign: 'center',
    lineHeight: 19,
  },
  retryBtn: {
    marginTop: 6,
    backgroundColor: COLORS.obsidian,
    paddingHorizontal: 22,
    paddingVertical: 11,
    borderRadius: RADIUS.sm,
  },
  retryText: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '700',
  },
  heroList: {
    paddingHorizontal: 14,
    gap: 12,
  },
  heroCard: {
    borderRadius: RADIUS.lg,
    padding: 18,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    minHeight: 168,
  },
  heroCopy: {
    flex: 1,
    gap: 5,
  },
  heroKicker: {
    fontSize: 11,
    fontWeight: '700',
    color: 'rgba(255,255,255,0.82)',
  },
  heroTitle: {
    fontSize: 19,
    fontWeight: '900',
    color: COLORS.white,
    lineHeight: 23,
  },
  heroOffer: {
    fontSize: 11.5,
    fontWeight: '800',
    color: COLORS.gold,
    marginBottom: 6,
  },
  heroCta: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: COLORS.white,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
  },
  heroCtaText: {
    fontSize: 12,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  heroThumbCard: {
    width: 96,
    height: 120,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.white,
    padding: 8,
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  heroThumbImg: {
    width: '100%',
    height: 82,
  },
  heroThumbPrice: {
    fontSize: 12,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  heroDots: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 6,
    marginTop: 10,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: COLORS.borderStrong,
  },
  dotActive: {
    width: 20,
    backgroundColor: COLORS.obsidian,
  },
  trustList: {
    paddingHorizontal: 14,
    paddingTop: 14,
    paddingBottom: 6,
    gap: 10,
  },
  trustCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: RADIUS.md,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  trustIcon: {
    width: 34,
    height: 34,
    borderRadius: 10,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  trustTitle: {
    fontSize: 12,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  trustSub: {
    fontSize: 10.5,
    color: COLORS.inkMuted,
  },
  section: {
    marginTop: 22,
  },
  sectionHead: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 10,
    paddingHorizontal: 14,
    marginBottom: 10,
    marginTop: 12,
  },
  sectionTitle: {
    fontSize: 16.5,
    fontWeight: '900',
    color: COLORS.obsidian,
    textTransform: 'uppercase',
    letterSpacing: -0.2,
  },
  sectionAccent: {
    color: COLORS.goldInk,
  },
  sectionSub: {
    fontSize: 12,
    color: COLORS.inkMuted,
    marginTop: 2,
  },
  viewAllPill: {
    backgroundColor: COLORS.gold,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.xs,
  },
  viewAllText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  catList: {
    paddingHorizontal: 14,
    gap: 14,
  },
  catItem: {
    width: 74,
    alignItems: 'center',
    gap: 6,
  },
  catAvatar: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: COLORS.surface,
    borderWidth: 1.5,
    borderColor: COLORS.border,
    overflow: 'hidden',
    alignItems: 'center',
    justifyContent: 'center',
  },
  catImg: {
    width: '100%',
    height: '100%',
  },
  catLabel: {
    fontSize: 11.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    textAlign: 'center',
  },
  carouselList: {
    paddingHorizontal: 14,
    gap: 10,
  },
  budgetBox: {
    marginHorizontal: 14,
    marginBottom: 12,
    padding: 10,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    gap: 8,
  },
  budgetChipRow: {
    gap: 7,
  },
  budgetChip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
  },
  budgetChipActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  budgetChipText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.ink,
  },
  budgetChipTextActive: {
    color: COLORS.white,
  },
  customBudgetRow: {
    flexDirection: 'row',
    gap: 8,
  },
  customBudgetInput: {
    flex: 1,
    minWidth: 0,
    height: 36,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    paddingHorizontal: 10,
    fontSize: 12.5,
    color: COLORS.ink,
  },
  customBudgetBtn: {
    height: 36,
    paddingHorizontal: 14,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  customBudgetBtnText: {
    fontSize: 12,
    fontWeight: '800',
    color: COLORS.white,
  },
  emptyBudget: {
    marginHorizontal: 14,
    padding: 20,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    gap: 6,
  },
  emptyBudgetText: {
    fontSize: 13,
    color: COLORS.inkMuted,
  },
  emptyBudgetLink: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.cobalt,
  },
  twoColGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    paddingHorizontal: 14,
    gap: 12,
  },
  twoColCell: {
    width: '48%',
  },
});
