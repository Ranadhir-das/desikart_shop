import { Ionicons } from '@expo/vector-icons';
import React, { useRef } from 'react';
import { Animated, Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';
import type { ProductCardItem } from '../types/api';

interface ProductCardProps {
  item: ProductCardItem;
  width?: number;
  onPress: () => void;
}

export const ProductCard = React.memo(function ProductCard({
  item,
  width,
  onPress,
}: ProductCardProps) {
  const { addToCart, toggleWishlist, wishlistIds, hapticTap } = useApp();
  const isSaved = wishlistIds.has(item.id) || item.wishlisted;

  const scaleAnim = useRef(new Animated.Value(1)).current;
  const heartAnim = useRef(new Animated.Value(1)).current;

  const handlePressIn = () => {
    Animated.spring(scaleAnim, {
      toValue: 0.97,
      useNativeDriver: true,
      speed: 35,
      bounciness: 4,
    }).start();
  };

  const handlePressOut = () => {
    Animated.spring(scaleAnim, {
      toValue: 1,
      useNativeDriver: true,
      speed: 28,
      bounciness: 6,
    }).start();
  };

  const handleHeart = () => {
    Animated.sequence([
      Animated.spring(heartAnim, { toValue: 1.32, useNativeDriver: true, speed: 50 }),
      Animated.spring(heartAnim, { toValue: 1, useNativeDriver: true, speed: 30 }),
    ]).start();
    toggleWishlist(item.id);
  };

  const handleAdd = () => {
    hapticTap('light');
    if (item.has_variants) {
      // Open PDP so user chooses size/color cleanly
      onPress();
      return;
    }
    addToCart(item.id, 1);
  };

  return (
    <Animated.View style={[styles.outer, width ? { width } : styles.flexFull, { transform: [{ scale: scaleAnim }] }]}>
      <Pressable
        onPress={onPress}
        onPressIn={handlePressIn}
        onPressOut={handlePressOut}
        style={styles.card}
      >
        <View style={styles.frame}>
          {item.image_url ? (
            <Image source={{ uri: item.image_url }} style={styles.img} resizeMode="contain" />
          ) : (
            <Ionicons name="image-outline" size={32} color={COLORS.borderStrong} />
          )}

          {!item.is_in_stock ? (
            <View style={[styles.cornerBadge, styles.cornerOos]}>
              <Text style={styles.cornerOosText}>SOLD OUT</Text>
            </View>
          ) : item.discount_percentage > 0 ? (
            <View style={styles.cornerBadge}>
              <Text style={styles.cornerText}>{item.discount_percentage}% OFF</Text>
            </View>
          ) : null}

          {item.review_count > 0 ? (
            <View style={styles.ratingChip}>
              <Ionicons name="star" size={10} color={COLORS.goldInk} />
              <Text style={styles.ratingText}>{item.rating.toFixed(1)}</Text>
            </View>
          ) : null}

          <Pressable
            onPress={handleHeart}
            hitSlop={8}
            style={styles.heartBtn}
            accessibilityLabel={isSaved ? 'Remove from wishlist' : 'Save to wishlist'}
          >
            <Animated.View style={{ transform: [{ scale: heartAnim }] }}>
              <Ionicons
                name={isSaved ? 'heart' : 'heart-outline'}
                size={16}
                color={isSaved ? COLORS.danger : COLORS.inkSecondary}
              />
            </Animated.View>
          </Pressable>
        </View>

        <View style={styles.metaRow}>
          <Text
            style={[styles.stockMeta, item.stock > 0 && item.stock <= 5 && styles.urgentMeta]}
            numberOfLines={1}
          >
            {!item.is_in_stock
              ? 'Out of stock'
              : item.stock <= 5
                ? `Only ${item.stock} left!`
                : item.category.name}
          </Text>
          {item.review_count > 0 ? (
            <Text style={styles.revCount}>({item.review_count})</Text>
          ) : null}
        </View>

        <Text style={styles.title} numberOfLines={2}>
          {item.name}
        </Text>

        {item.rec_reason ? (
          <Text style={styles.reason} numberOfLines={1}>
            {item.rec_reason}
          </Text>
        ) : null}

        <View style={styles.priceRow}>
          {item.discount_price !== null ? (
            <>
              <Text style={styles.mrp}>MRP {formatINR(item.price)}</Text>
              <Text style={styles.savePct}>Save {item.discount_percentage}%</Text>
            </>
          ) : (
            <Text style={styles.everyday}>Best everyday price</Text>
          )}
        </View>

        <Pressable
          onPress={handleAdd}
          disabled={!item.is_in_stock}
          style={({ pressed }) => [
            styles.ctaBtn,
            !item.is_in_stock && styles.ctaDisabled,
            pressed && item.is_in_stock && styles.ctaPressed,
          ]}
        >
          <Text style={styles.ctaVerb}>
            {!item.is_in_stock ? 'OUT OF STOCK' : item.has_variants ? 'OPTIONS' : 'ADD'}
          </Text>
          {item.is_in_stock ? (
            <Text style={styles.ctaPrice}>{formatINR(item.effective_price)}</Text>
          ) : null}
        </Pressable>
      </Pressable>
    </Animated.View>
  );
});

const styles = StyleSheet.create({
  outer: {
    minWidth: 0,
  },
  flexFull: {
    flex: 1,
  },
  card: {
    flex: 1,
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
  },
  frame: {
    height: 146,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 10,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    position: 'relative',
    marginBottom: 8,
  },
  img: {
    width: '100%',
    height: '100%',
  },
  cornerBadge: {
    position: 'absolute',
    top: 0,
    left: 0,
    backgroundColor: COLORS.gold,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderBottomRightRadius: 10,
  },
  cornerOos: {
    backgroundColor: COLORS.obsidian,
  },
  cornerText: {
    fontSize: 9.5,
    fontWeight: '800',
    color: COLORS.obsidian,
    letterSpacing: 0.3,
  },
  cornerOosText: {
    fontSize: 9.5,
    fontWeight: '800',
    color: COLORS.white,
  },
  ratingChip: {
    position: 'absolute',
    top: 7,
    right: 7,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    paddingHorizontal: 6,
    paddingVertical: 2.5,
    borderRadius: RADIUS.pill,
    backgroundColor: 'rgba(255,255,255,0.95)',
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  ratingText: {
    fontSize: 10,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  heartBtn: {
    position: 'absolute',
    bottom: 7,
    right: 7,
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: 'rgba(255,255,255,0.95)',
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 4,
    marginBottom: 3,
  },
  stockMeta: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.inkMuted,
    flex: 1,
  },
  urgentMeta: {
    color: COLORS.danger,
  },
  revCount: {
    fontSize: 10.5,
    color: COLORS.inkMuted,
  },
  title: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    lineHeight: 17,
    minHeight: 34,
    marginBottom: 3,
  },
  reason: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.cobalt,
    marginBottom: 4,
  },
  priceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 7,
  },
  mrp: {
    fontSize: 10.5,
    color: COLORS.inkMuted,
    textDecorationLine: 'line-through',
  },
  savePct: {
    fontSize: 10.5,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  everyday: {
    fontSize: 10.5,
    color: COLORS.inkMuted,
  },
  ctaBtn: {
    marginTop: 'auto',
    height: 36,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingHorizontal: 8,
  },
  ctaPressed: {
    opacity: 0.86,
  },
  ctaDisabled: {
    backgroundColor: COLORS.borderStrong,
  },
  ctaVerb: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.white,
    letterSpacing: 0.4,
  },
  ctaPrice: {
    fontSize: 11.5,
    fontWeight: '800',
    color: COLORS.gold,
  },
});
