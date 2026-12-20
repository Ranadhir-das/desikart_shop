import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import {
  Image,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';

export function WishlistScreen() {
  const insets = useSafeAreaInsets();
  const {
    token,
    wishlistItems,
    toggleWishlist,
    moveWishlistItemToCart,
    refreshUserAndBag,
    pushScreen,
    openExplore,
    hapticTap,
  } = useApp();

  const [refreshing, setRefreshing] = useState(false);

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshUserAndBag();
    setRefreshing(false);
  };

  if (!token) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <View style={styles.topBar}>
          <Text style={styles.topTitle}>Saved Items</Text>
        </View>
        <View style={styles.emptyState}>
          <View style={styles.emptyCircle}>
            <Ionicons name="heart-outline" size={38} color={COLORS.danger} />
          </View>
          <Text style={styles.emptyTitle}>Save favorites for later</Text>
          <Text style={styles.emptySubtitle}>
            Sign in to bookmark deals, compare items, and move them to cart in one tap.
          </Text>
          <Pressable
            onPress={() => pushScreen({ name: 'auth', mode: 'login' })}
            style={styles.primaryBtn}
          >
            <Text style={styles.primaryBtnText}>Sign In</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <Text style={styles.topTitle}>Saved Items</Text>
        <View style={styles.countPill}>
          <Text style={styles.countPillText}>{wishlistItems.length}</Text>
        </View>
      </View>

      {wishlistItems.length === 0 ? (
        <ScrollView
          contentContainerStyle={styles.emptyScroll}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          <View style={styles.emptyState}>
            <View style={styles.emptyCircle}>
              <Ionicons name="heart-outline" size={38} color={COLORS.obsidian} />
            </View>
            <Text style={styles.emptyTitle}>No saved items yet</Text>
            <Text style={styles.emptySubtitle}>
              Tap the heart icon on any DesiKart product to keep it handy here.
            </Text>
            <Pressable onPress={() => openExplore({})} style={styles.primaryBtn}>
              <Text style={styles.primaryBtnText}>Discover Products</Text>
            </Pressable>
          </View>
        </ScrollView>
      ) : (
        <ScrollView
          style={styles.scroll}
          contentContainerStyle={styles.grid}
          showsVerticalScrollIndicator={false}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          {wishlistItems.map((item) => (
            <View key={item.id} style={styles.card}>
              <Pressable
                onPress={() => pushScreen({ name: 'product', productId: item.id })}
                style={styles.frame}
              >
                {item.image_url ? (
                  <Image
                    source={{ uri: item.image_url }}
                    style={styles.img}
                    resizeMode="contain"
                  />
                ) : (
                  <Ionicons name="image-outline" size={30} color={COLORS.borderStrong} />
                )}
                {item.discount_percentage > 0 ? (
                  <View style={styles.badge}>
                    <Text style={styles.badgeText}>{item.discount_percentage}% OFF</Text>
                  </View>
                ) : null}
                <Pressable
                  onPress={() => toggleWishlist(item.id)}
                  hitSlop={8}
                  style={styles.removeCircle}
                  accessibilityLabel="Remove from wishlist"
                >
                  <Ionicons name="close" size={14} color={COLORS.inkSecondary} />
                </Pressable>
              </Pressable>

              <Pressable onPress={() => pushScreen({ name: 'product', productId: item.id })}>
                <Text style={styles.category} numberOfLines={1}>
                  {item.category.name}
                </Text>
                <Text style={styles.title} numberOfLines={2}>
                  {item.name}
                </Text>
              </Pressable>

              <View style={styles.priceRow}>
                <Text style={styles.price}>{formatINR(item.effective_price)}</Text>
                {item.discount_price !== null ? (
                  <Text style={styles.mrp}>{formatINR(item.price)}</Text>
                ) : null}
              </View>

              <Pressable
                onPress={() => {
                  hapticTap('light');
                  if (item.has_variants) {
                    pushScreen({ name: 'product', productId: item.id });
                  } else {
                    moveWishlistItemToCart(item.id);
                  }
                }}
                disabled={!item.is_in_stock}
                style={({ pressed }) => [
                  styles.moveBtn,
                  !item.is_in_stock && styles.moveBtnDisabled,
                  pressed && { opacity: 0.86 },
                ]}
              >
                <Ionicons name="bag-add-outline" size={14} color={COLORS.gold} />
                <Text style={styles.moveBtnText}>
                  {!item.is_in_stock
                    ? 'Out of Stock'
                    : item.has_variants
                      ? 'Choose Options'
                      : 'Move to Cart'}
                </Text>
              </Pressable>
            </View>
          ))}
        </ScrollView>
      )}
    </View>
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
    gap: 8,
  },
  topTitle: {
    fontSize: 19,
    fontWeight: '800',
    color: COLORS.obsidian,
    letterSpacing: -0.3,
  },
  countPill: {
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  countPillText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  emptyScroll: {
    flexGrow: 1,
  },
  emptyState: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 28,
    gap: 10,
  },
  emptyCircle: {
    width: 78,
    height: 78,
    borderRadius: 39,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  emptyTitle: {
    fontSize: 18,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  emptySubtitle: {
    fontSize: 13.5,
    color: COLORS.inkMuted,
    textAlign: 'center',
    lineHeight: 20,
    maxWidth: 280,
    marginBottom: 6,
  },
  primaryBtn: {
    backgroundColor: COLORS.obsidian,
    paddingHorizontal: 24,
    paddingVertical: 13,
    borderRadius: RADIUS.md,
    minWidth: 200,
    alignItems: 'center',
  },
  primaryBtnText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: '700',
  },
  scroll: {
    flex: 1,
  },
  grid: {
    padding: 14,
    paddingBottom: 104,
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
  },
  card: {
    width: '48%',
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 10,
  },
  frame: {
    height: 134,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.surface,
    padding: 10,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    marginBottom: 8,
    overflow: 'hidden',
  },
  img: {
    width: '100%',
    height: '100%',
  },
  badge: {
    position: 'absolute',
    top: 0,
    left: 0,
    backgroundColor: COLORS.gold,
    paddingHorizontal: 7,
    paddingVertical: 3,
    borderBottomRightRadius: 8,
  },
  badgeText: {
    fontSize: 9.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  removeCircle: {
    position: 'absolute',
    top: 6,
    right: 6,
    width: 26,
    height: 26,
    borderRadius: 13,
    backgroundColor: 'rgba(255,255,255,0.95)',
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  category: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  title: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    lineHeight: 17,
    minHeight: 34,
    marginTop: 2,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: 6,
    marginTop: 6,
    marginBottom: 10,
  },
  price: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  mrp: {
    fontSize: 11,
    color: COLORS.inkMuted,
    textDecorationLine: 'line-through',
  },
  moveBtn: {
    marginTop: 'auto',
    height: 36,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  moveBtnDisabled: {
    backgroundColor: COLORS.borderStrong,
  },
  moveBtnText: {
    color: COLORS.white,
    fontSize: 11.5,
    fontWeight: '800',
  },
});
