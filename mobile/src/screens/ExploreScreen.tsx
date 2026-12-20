import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  Platform,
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
import { ProductCard } from '../components/ProductCard';
import { useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';
import type { CategoryItem, ProductCardItem } from '../types/api';

const SORT_TABS = [
  { key: 'newest', label: 'Newest' },
  { key: 'price_asc', label: 'Price: Low → High' },
  { key: 'price_desc', label: 'Price: High → Low' },
  { key: 'rating', label: 'Top Rated' },
];

export function ExploreScreen() {
  const { exploreParams, baseUrl, pushScreen, hapticTap } = useApp();
  const insets = useSafeAreaInsets();

  const [query, setQuery] = useState(exploreParams.query || '');
  const [debouncedQuery, setDebouncedQuery] = useState(exploreParams.query || '');
  const [selectedCategory, setSelectedCategory] = useState(exploreParams.category || '');
  const [sortBy, setSortBy] = useState(exploreParams.sort || 'newest');
  const [inStockOnly, setInStockOnly] = useState(false);

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    setSelectedCategory(exploreParams.category || '');
    setQuery(exploreParams.query || '');
    setDebouncedQuery(exploreParams.query || '');
    setSortBy(exploreParams.sort || 'newest');
  }, [exploreParams]);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(query.trim()), 260);
    return () => clearTimeout(t);
  }, [query]);

  useEffect(() => {
    api
      .getHome()
      .then((res) => setCategories(res.categories))
      .catch(() => {});
  }, [baseUrl]);

  const fetchProducts = useCallback(
    async (targetPage = 1, append = false) => {
      if (append) setLoadingMore(true);
      else setLoading(true);
      try {
        const res = await api.getProducts({
          q: debouncedQuery || undefined,
          category: selectedCategory || undefined,
          sort: sortBy,
          in_stock: inStockOnly,
          page: targetPage,
        });
        setTotal(res.total);
        setPage(res.page);
        setHasNext(res.has_next);
        setItems((prev) => (append ? [...prev, ...res.items] : res.items));
      } finally {
        setLoading(false);
        setLoadingMore(false);
        setRefreshing(false);
      }
    },
    [debouncedQuery, selectedCategory, sortBy, inStockOnly]
  );

  useEffect(() => {
    fetchProducts(1, false);
  }, [fetchProducts, baseUrl]);

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <View style={styles.searchWrap}>
          <Ionicons name="search" size={17} color={COLORS.inkMuted} />
          <TextInput
            value={query}
            onChangeText={setQuery}
            placeholder="Search products, brands, categories..."
            placeholderTextColor={COLORS.inkMuted}
            style={styles.searchInput}
            returnKeyType="search"
          />
          {query ? (
            <Pressable onPress={() => setQuery('')} hitSlop={8}>
              <Ionicons name="close-circle" size={18} color={COLORS.inkMuted} />
            </Pressable>
          ) : null}
        </View>

        {/* Department Pills */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.pillRow}
        >
          <Pressable
            onPress={() => {
              hapticTap('light');
              setSelectedCategory('');
            }}
            style={[styles.catPill, !selectedCategory && styles.catPillActive]}
          >
            <Text style={[styles.catPillText, !selectedCategory && styles.catPillTextActive]}>
              All Departments
            </Text>
          </Pressable>
          {categories.map((cat) => {
            const active = selectedCategory === cat.slug;
            return (
              <Pressable
                key={cat.id}
                onPress={() => {
                  hapticTap('light');
                  setSelectedCategory(active ? '' : cat.slug);
                }}
                style={[styles.catPill, active && styles.catPillActive]}
              >
                <Text style={[styles.catPillText, active && styles.catPillTextActive]}>
                  {cat.name}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>

        {/* Sort + In Stock Strip */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.sortRow}
        >
          <Pressable
            onPress={() => {
              hapticTap('light');
              setInStockOnly((v) => !v);
            }}
            style={[styles.sortChip, inStockOnly && styles.stockChipActive]}
          >
            <Ionicons
              name={inStockOnly ? 'checkmark-circle' : 'ellipse-outline'}
              size={14}
              color={inStockOnly ? COLORS.emerald : COLORS.inkMuted}
            />
            <Text style={[styles.sortText, inStockOnly && { color: COLORS.emerald }]}>
              In Stock
            </Text>
          </Pressable>
          {SORT_TABS.map((s) => {
            const active = sortBy === s.key;
            return (
              <Pressable
                key={s.key}
                onPress={() => {
                  hapticTap('light');
                  setSortBy(s.key);
                }}
                style={[styles.sortChip, active && styles.sortChipActive]}
              >
                <Text style={[styles.sortText, active && styles.sortTextActive]}>{s.label}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      <View style={styles.countBar}>
        <Text style={styles.countText}>
          {loading ? 'Searching catalog...' : `${total} product${total === 1 ? '' : 's'} found`}
        </Text>
        {(selectedCategory || query || inStockOnly || sortBy !== 'newest') ? (
          <Pressable
            onPress={() => {
              setSelectedCategory('');
              setQuery('');
              setInStockOnly(false);
              setSortBy('newest');
            }}
          >
            <Text style={styles.resetText}>Reset filters</Text>
          </Pressable>
        ) : null}
      </View>

      {loading && items.length === 0 ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.obsidian} />
        </View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(item) => String(item.id)}
          numColumns={2}
          columnWrapperStyle={styles.gridRow}
          contentContainerStyle={styles.gridContent}
          showsVerticalScrollIndicator={false}
          initialNumToRender={8}
          maxToRenderPerBatch={8}
          windowSize={5}
          removeClippedSubviews={Platform.OS === 'android'}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => {
                setRefreshing(true);
                fetchProducts(1, false);
              }}
            />
          }
          renderItem={({ item }) => (
            <View style={styles.gridItem}>
              <ProductCard
                item={item}
                onPress={() => pushScreen({ name: 'product', productId: item.id })}
              />
            </View>
          )}
          ListEmptyComponent={
            <View style={styles.emptyBox}>
              <Ionicons name="search-outline" size={38} color={COLORS.inkMuted} />
              <Text style={styles.emptyTitle}>No matching products</Text>
              <Text style={styles.emptySub}>Try a different keyword or clear active filters.</Text>
            </View>
          }
          ListFooterComponent={
            hasNext ? (
              <Pressable
                onPress={() => fetchProducts(page + 1, true)}
                disabled={loadingMore}
                style={styles.loadMoreBtn}
              >
                {loadingMore ? (
                  <ActivityIndicator size="small" color={COLORS.obsidian} />
                ) : (
                  <Text style={styles.loadMoreText}>Load More Products</Text>
                )}
              </Pressable>
            ) : undefined
          }
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bg },
  topBar: {
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    paddingTop: 10,
    paddingBottom: 10,
    gap: 9,
  },
  searchWrap: {
    marginHorizontal: 14,
    height: 42,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    gap: 8,
  },
  searchInput: {
    flex: 1,
    fontSize: 13.5,
    color: COLORS.ink,
  },
  pillRow: {
    paddingHorizontal: 14,
    gap: 7,
  },
  catPill: {
    paddingHorizontal: 13,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  catPillActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  catPillText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.ink,
  },
  catPillTextActive: {
    color: COLORS.white,
  },
  sortRow: {
    paddingHorizontal: 14,
    gap: 7,
  },
  sortChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  sortChipActive: {
    backgroundColor: COLORS.cobaltSoft,
    borderColor: COLORS.cobalt,
  },
  stockChipActive: {
    backgroundColor: COLORS.emeraldSoft,
    borderColor: COLORS.emerald,
  },
  sortText: {
    fontSize: 11.5,
    fontWeight: '600',
    color: COLORS.inkSecondary,
  },
  sortTextActive: {
    color: COLORS.cobalt,
    fontWeight: '700',
  },
  countBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 9,
  },
  countText: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  resetText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.cobalt,
  },
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  gridContent: {
    paddingHorizontal: 14,
    paddingBottom: 100,
    gap: 12,
  },
  gridRow: {
    gap: 12,
  },
  gridItem: {
    flex: 1,
    maxWidth: '50%',
  },
  emptyBox: {
    alignItems: 'center',
    paddingVertical: 64,
    gap: 8,
  },
  emptyTitle: {
    fontSize: 16,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  emptySub: {
    fontSize: 13,
    color: COLORS.inkMuted,
  },
  loadMoreBtn: {
    marginTop: 8,
    height: 44,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  loadMoreText: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
});
