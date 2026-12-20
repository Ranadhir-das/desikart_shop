import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { AnimatedPressable } from '../components/AnimatedPressable';
import { ProductCard } from '../components/ProductCard';
import { useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';
import type { ProductCardItem, ProductDetailResponse, ProductVariantItem } from '../types/api';

function GalleryPhoto({
  uri,
  width,
  height,
  onPress,
}: {
  uri: string;
  width: number;
  height: number;
  onPress?: () => void;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setLoaded(false);
    setFailed(false);
  }, [uri]);

  return (
    <Pressable
      onPress={onPress}
      style={[styles.photoStage, { width, height }]}
      accessibilityRole="button"
      accessibilityLabel="View full size product image"
    >
      {!uri || failed ? (
        <View style={styles.photoFallback}>
          <Ionicons name="image-outline" size={44} color={COLORS.borderStrong} />
          <Text style={styles.photoFallbackText}>Image unavailable</Text>
        </View>
      ) : (
        <>
          {!loaded ? (
            <ActivityIndicator
              size="small"
              color={COLORS.inkMuted}
              style={styles.photoLoader}
            />
          ) : null}
          <Image
            source={{ uri }}
            style={{ width: width - 20, height: height - 20 }}
            resizeMode="contain"
            onLoadEnd={() => setLoaded(true)}
            onError={() => {
              setLoaded(true);
              setFailed(true);
            }}
          />
        </>
      )}
    </Pressable>
  );
}

export function ProductDetailScreen({ productId }: { productId: number }) {
  const {
    popScreen,
    pushScreen,
    resetToTab,
    openExplore,
    addToCart,
    toggleWishlist,
    wishlistIds,
    cartCount,
    token,
    user,
    showToast,
    hapticTap,
  } = useApp();
  const insets = useSafeAreaInsets();
  const { width: winWidth, height: winHeight } = useWindowDimensions();
  const initialGalleryWidth = Platform.OS === 'web' && winWidth > 520 ? 430 : winWidth;
  const [galleryWidth, setGalleryWidth] = useState(initialGalleryWidth);
  const galleryScrollRef = useRef<React.ComponentRef<typeof ScrollView> | null>(null);

  const [data, setData] = useState<ProductDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [activePhoto, setActivePhoto] = useState(0);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [selectedVariant, setSelectedVariant] = useState<ProductVariantItem | null>(null);
  const [qty, setQty] = useState(1);
  const [adding, setAdding] = useState(false);

  // Delivery pincode check
  const [pincode, setPincode] = useState(user?.profile.zip_code || '');
  const [pinMsg, setPinMsg] = useState(user?.profile.delivery_estimate || '');
  const [pinLoading, setPinLoading] = useState(false);

  // Review modal
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewStars, setReviewStars] = useState(5);
  const [reviewText, setReviewText] = useState('');
  const [submittingReview, setSubmittingReview] = useState(false);

  // Explore More 2-column shop grid below recommendations
  const [moreProducts, setMoreProducts] = useState<ProductCardItem[]>([]);
  const [morePage, setMorePage] = useState(1);
  const [moreHasNext, setMoreHasNext] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getProductDetail(productId);
      setData(res);
      setActivePhoto(0);
      setQty(1);
      if (res.product.variants.length > 0) {
        const firstInStock = res.product.variants.find((v) => v.in_stock) || res.product.variants[0];
        setSelectedVariant(firstInStock);
      } else {
        setSelectedVariant(null);
      }

      if (res.more_products && res.more_products.length > 0) {
        setMoreProducts(res.more_products);
        setMorePage(1);
        setMoreHasNext(true);
      } else {
        // Fallback if backend hasn't deployed more_products yet
        api
          .getProducts({ page: 1 })
          .then((cat) => {
            setMoreProducts(cat.items.filter((i) => i.id !== productId));
            setMorePage(1);
            setMoreHasNext(cat.has_next);
          })
          .catch(() => {});
      }
    } catch (err: any) {
      showToast(err?.message || 'Could not load product details', 'danger');
    } finally {
      setLoading(false);
    }
  }, [productId, showToast]);

  const handleLoadMoreCatalog = async () => {
    if (loadingMore || !moreHasNext) return;
    setLoadingMore(true);
    try {
      const nextPage = morePage + 1;
      const res = await api.getProducts({ page: nextPage });
      setMoreProducts((prev) => {
        const existing = new Set(prev.map((p) => p.id));
        existing.add(productId);
        const added = res.items.filter((p) => !existing.has(p.id));
        return [...prev, ...added];
      });
      setMorePage(nextPage);
      setMoreHasNext(res.has_next);
    } catch {
      setMoreHasNext(false);
    } finally {
      setLoadingMore(false);
    }
  };

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const product = data?.product;

  const galleryItems = useMemo(() => {
    if (!product) return [];
    const base = api.getBaseUrl();
    const normalizeUrl = (raw?: string) => {
      const clean = (raw || '').trim();
      if (!clean) return '';
      if (clean.startsWith('http://') || clean.startsWith('https://')) return clean;
      return `${base}${clean.startsWith('/') ? '' : '/'}${clean}`;
    };

    const rawList =
      product.gallery && product.gallery.length > 0
        ? product.gallery
        : product.image_url
          ? [{ url: product.image_url, alt: product.name, is_primary: true }]
          : [];

    const seen = new Set<string>();
    const out: { url: string; alt: string; is_primary: boolean }[] = [];
    for (const item of rawList) {
      const url = normalizeUrl(item.url);
      if (!url || seen.has(url)) continue;
      seen.add(url);
      out.push({ url, alt: item.alt || product.name, is_primary: Boolean(item.is_primary) });
    }
    if (out.length === 0) {
      out.push({ url: '', alt: product.name, is_primary: true });
    }
    return out;
  }, [product]);

  const goToPhoto = useCallback(
    (index: number) => {
      if (galleryItems.length === 0) return;
      const clamped = Math.max(0, Math.min(index, galleryItems.length - 1));
      setActivePhoto(clamped);
      hapticTap('light');
      galleryScrollRef.current?.scrollTo({ x: clamped * galleryWidth, animated: true });
    },
    [galleryItems.length, galleryWidth, hapticTap]
  );

  useEffect(() => {
    galleryScrollRef.current?.scrollTo({ x: 0, animated: false });
    setActivePhoto(0);
  }, [productId]);

  const activePrice = selectedVariant ? selectedVariant.price : product?.effective_price ?? 0;
  const activeStock = selectedVariant ? selectedVariant.stock : product?.stock ?? 0;
  const canBuy = Boolean(product?.is_in_stock && activeStock > 0);
  const isSaved = product ? wishlistIds.has(product.id) || product.wishlisted : false;

  const handleAddToCart = async () => {
    if (!product || !canBuy) return;
    setAdding(true);
    await addToCart(product.id, qty, selectedVariant?.id ?? null);
    setAdding(false);
  };

  const handleBuyNow = () => {
    if (!product || !canBuy) return;
    hapticTap('light');
    if (!token) {
      showToast('Sign in to complete instant Buy Now');
      pushScreen({ name: 'auth', mode: 'login' });
      return;
    }
    pushScreen({
      name: 'checkout',
      buyNow: {
        productId: product.id,
        productName: product.name,
        imageUrl: product.image_url,
        unitPrice: activePrice,
        quantity: qty,
        variantId: selectedVariant?.id ?? null,
        variantLabel: selectedVariant?.label,
      },
    });
  };

  const handleCheckPincode = async () => {
    const clean = pincode.replace(/\D/g, '').slice(0, 6);
    if (clean.length !== 6) {
      setPinMsg('Enter a valid 6-digit Indian pincode.');
      return;
    }
    setPinLoading(true);
    try {
      const res = await api.lookupPincode(clean);
      const loc = res.location;
      setPinMsg(
        `Deliverable to ${loc.city || clean}${loc.state ? `, ${loc.state}` : ''} · ${loc.delivery_estimate || 'Free Delivery'}`
      );
    } catch (err: any) {
      setPinMsg(err?.message || 'Standard pan-India delivery in 3–5 days · COD available');
    } finally {
      setPinLoading(false);
    }
  };

  const handleReviewSubmit = async () => {
    if (!product) return;
    setSubmittingReview(true);
    try {
      const res = await api.submitReview(product.id, reviewStars, reviewText);
      showToast(res.message, 'success');
      setReviewOpen(false);
      setReviewText('');
      loadDetail();
    } catch (err: any) {
      showToast(err?.message || 'Could not submit review', 'danger');
    } finally {
      setSubmittingReview(false);
    }
  };

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      {/* Sticky Top Action Bar */}
      <View style={styles.navBar}>
        <Pressable onPress={popScreen} style={styles.navIconBtn} accessibilityLabel="Back">
          <Ionicons name="arrow-back" size={20} color={COLORS.obsidian} />
        </Pressable>
        <Text style={styles.navTitle} numberOfLines={1}>
          {product?.category.name || 'Product Details'}
        </Text>
        <View style={styles.navRight}>
          {product ? (
            <Pressable
              onPress={() => toggleWishlist(product.id)}
              style={styles.navIconBtn}
              accessibilityLabel="Save to wishlist"
            >
              <Ionicons
                name={isSaved ? 'heart' : 'heart-outline'}
                size={20}
                color={isSaved ? COLORS.danger : COLORS.obsidian}
              />
            </Pressable>
          ) : null}
          <Pressable
            onPress={() => resetToTab('cart')}
            style={styles.navIconBtn}
            accessibilityLabel="Cart"
          >
            <Ionicons name="cart-outline" size={20} color={COLORS.obsidian} />
            {cartCount > 0 ? (
              <View style={styles.cartBadge}>
                <Text style={styles.cartBadgeText}>{cartCount}</Text>
              </View>
            ) : null}
          </Pressable>
        </View>
      </View>

      {loading || !product ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.obsidian} />
        </View>
      ) : (
        <>
          <ScrollView contentContainerStyle={styles.scrollBody} showsVerticalScrollIndicator={false}>
            {/* Swipeable Multi-Image Gallery */}
            <View
              style={styles.galleryWrap}
              onLayout={(e) => {
                const w = Math.round(e.nativeEvent.layout.width);
                if (w > 0 && Math.abs(w - galleryWidth) > 1) {
                  setGalleryWidth(w);
                }
              }}
            >
              <View style={styles.galleryStageBox}>
                <ScrollView
                  ref={galleryScrollRef}
                  horizontal
                  pagingEnabled
                  snapToInterval={galleryWidth}
                  decelerationRate="fast"
                  showsHorizontalScrollIndicator={false}
                  scrollEventThrottle={16}
                  onScroll={(e) => {
                    if (galleryWidth <= 0) return;
                    const idx = Math.round(e.nativeEvent.contentOffset.x / galleryWidth);
                    if (idx >= 0 && idx < galleryItems.length && idx !== activePhoto) {
                      setActivePhoto(idx);
                    }
                  }}
                  onMomentumScrollEnd={(e) => {
                    if (galleryWidth <= 0) return;
                    const idx = Math.round(e.nativeEvent.contentOffset.x / galleryWidth);
                    if (idx >= 0 && idx < galleryItems.length) {
                      setActivePhoto(idx);
                    }
                  }}
                >
                  {galleryItems.map((img, i) => (
                    <View
                      key={`${img.url}-${i}`}
                      style={[styles.gallerySlide, { width: galleryWidth }]}
                    >
                      <GalleryPhoto
                        uri={img.url}
                        width={Math.max(galleryWidth - 28, 220)}
                        height={272}
                        onPress={() => {
                          if (img.url) {
                            hapticTap('light');
                            setLightboxOpen(true);
                          }
                        }}
                      />
                    </View>
                  ))}
                </ScrollView>

                {galleryItems.length > 1 ? (
                  <>
                    <Pressable
                      onPress={() => goToPhoto(activePhoto - 1)}
                      disabled={activePhoto === 0}
                      hitSlop={8}
                      style={[
                        styles.galleryArrow,
                        styles.galleryArrowLeft,
                        activePhoto === 0 && styles.galleryArrowDisabled,
                      ]}
                      accessibilityLabel="Previous photo"
                    >
                      <Ionicons name="chevron-back" size={18} color={COLORS.obsidian} />
                    </Pressable>
                    <Pressable
                      onPress={() => goToPhoto(activePhoto + 1)}
                      disabled={activePhoto >= galleryItems.length - 1}
                      hitSlop={8}
                      style={[
                        styles.galleryArrow,
                        styles.galleryArrowRight,
                        activePhoto >= galleryItems.length - 1 && styles.galleryArrowDisabled,
                      ]}
                      accessibilityLabel="Next photo"
                    >
                      <Ionicons name="chevron-forward" size={18} color={COLORS.obsidian} />
                    </Pressable>
                  </>
                ) : null}

                {galleryItems.length > 1 ? (
                  <View style={styles.photoCounter}>
                    <Text style={styles.photoCounterText}>
                      {activePhoto + 1} / {galleryItems.length}
                    </Text>
                  </View>
                ) : null}

                {galleryItems[activePhoto]?.url ? (
                  <Pressable
                    onPress={() => {
                      hapticTap('light');
                      setLightboxOpen(true);
                    }}
                    style={styles.zoomBadge}
                    accessibilityLabel="Expand photo"
                  >
                    <Ionicons name="expand-outline" size={15} color={COLORS.obsidian} />
                  </Pressable>
                ) : null}
              </View>

              {/* Multi-image dots & interactive thumbnail strip */}
              {galleryItems.length > 1 ? (
                <View style={styles.galleryControls}>
                  <View style={styles.dotsRow}>
                    {galleryItems.map((_, idx) => (
                      <Pressable
                        key={idx}
                        onPress={() => goToPhoto(idx)}
                        hitSlop={6}
                        style={[styles.dot, idx === activePhoto && styles.dotActive]}
                      />
                    ))}
                  </View>

                  <ScrollView
                    horizontal
                    showsHorizontalScrollIndicator={false}
                    contentContainerStyle={styles.thumbStrip}
                  >
                    {galleryItems.map((img, idx) => {
                      const selected = idx === activePhoto;
                      return (
                        <Pressable
                          key={`thumb-${img.url}-${idx}`}
                          onPress={() => goToPhoto(idx)}
                          style={[styles.thumbBox, selected && styles.thumbBoxActive]}
                        >
                          {img.url ? (
                            <Image
                              source={{ uri: img.url }}
                              style={styles.thumbImg}
                              resizeMode="contain"
                            />
                          ) : (
                            <Ionicons name="image-outline" size={20} color={COLORS.borderStrong} />
                          )}
                        </Pressable>
                      );
                    })}
                  </ScrollView>
                </View>
              ) : null}
            </View>

            {/* Core Info Card */}
            <View style={styles.bodyPad}>
              <Text style={styles.title}>{product.name}</Text>

              <View style={styles.badgeRow}>
                {product.review_count > 0 ? (
                  <View style={styles.ratingPill}>
                    <Text style={styles.ratingPillText}>{product.rating.toFixed(1)} ★</Text>
                  </View>
                ) : null}
                <Text style={styles.revSummary}>
                  {product.review_count > 0
                    ? `${product.review_count} Rating${product.review_count === 1 ? '' : 's'}`
                    : 'New Arrival'}
                </Text>
                <View style={styles.verifiedPill}>
                  <Text style={styles.verifiedText}>DesiKart Verified</Text>
                </View>
                <View style={[styles.stockPill, !canBuy && styles.stockOos]}>
                  <Text style={[styles.stockPillText, !canBuy && styles.stockOosText]}>
                    {canBuy ? `In Stock (${activeStock})` : 'Out of Stock'}
                  </Text>
                </View>
              </View>

              {product.discount_price !== null ? (
                <View style={styles.specialPill}>
                  <Text style={styles.specialText}>SPECIAL PRICE</Text>
                </View>
              ) : null}

              <View style={styles.priceStrip}>
                <Text style={styles.priceNow}>{formatINR(activePrice)}</Text>
                {product.price > activePrice ? (
                  <>
                    <Text style={styles.priceMrp}>{formatINR(product.price)}</Text>
                    {product.discount_percentage > 0 ? (
                      <Text style={styles.priceOff}>{product.discount_percentage}% off</Text>
                    ) : null}
                  </>
                ) : null}
              </View>

              {/* Size / Color Variant Picker */}
              {product.variants.length > 0 ? (
                <View style={styles.box}>
                  <View style={styles.boxHead}>
                    <Text style={styles.boxTitle}>
                      Option: <Text style={{ color: COLORS.obsidian }}>{selectedVariant?.label}</Text>
                    </Text>
                    {selectedVariant?.sku ? (
                      <Text style={styles.skuTag}>SKU: {selectedVariant.sku}</Text>
                    ) : null}
                  </View>
                  <View style={styles.variantGrid}>
                    {product.variants.map((v) => {
                      const active = selectedVariant?.id === v.id;
                      return (
                        <Pressable
                          key={v.id}
                          onPress={() => {
                            hapticTap('light');
                            setSelectedVariant(v);
                            setQty(1);
                          }}
                          style={[
                            styles.variantChip,
                            active && styles.variantChipActive,
                            !v.in_stock && styles.variantOos,
                          ]}
                        >
                          <Text
                            style={[
                              styles.variantChipText,
                              active && styles.variantChipTextActive,
                            ]}
                          >
                            {v.label}
                          </Text>
                        </Pressable>
                      );
                    })}
                  </View>
                </View>
              ) : null}

              {/* Quantity Stepper Row */}
              {canBuy ? (
                <View style={styles.qtyStrip}>
                  <Text style={styles.qtyLabel}>Quantity</Text>
                  <View style={styles.stepper}>
                    <Pressable
                      onPress={() => {
                        hapticTap('light');
                        setQty((q) => Math.max(1, q - 1));
                      }}
                      style={styles.stepBtn}
                    >
                      <Text style={styles.stepText}>−</Text>
                    </Pressable>
                    <Text style={styles.stepVal}>{qty}</Text>
                    <Pressable
                      onPress={() => {
                        hapticTap('light');
                        setQty((q) => Math.min(activeStock, q + 1));
                      }}
                      style={styles.stepBtn}
                    >
                      <Text style={styles.stepText}>+</Text>
                    </Pressable>
                  </View>
                </View>
              ) : null}

              {/* Pincode Delivery Checker */}
              <View style={styles.box}>
                <Text style={styles.boxTitle}>Check Delivery &amp; COD</Text>
                <View style={styles.pinRow}>
                  <TextInput
                    value={pincode}
                    onChangeText={setPincode}
                    placeholder="Enter 6-digit pincode"
                    placeholderTextColor={COLORS.inkMuted}
                    keyboardType="numeric"
                    maxLength={6}
                    style={styles.pinInput}
                  />
                  <Pressable onPress={handleCheckPincode} style={styles.pinBtn}>
                    {pinLoading ? (
                      <ActivityIndicator size="small" color={COLORS.white} />
                    ) : (
                      <Text style={styles.pinBtnText}>Check</Text>
                    )}
                  </Pressable>
                </View>
                {pinMsg ? <Text style={styles.pinMsg}>{pinMsg}</Text> : null}
              </View>

              {/* Product Highlights */}
              {product.description ? (
                <View style={styles.box}>
                  <Text style={styles.boxTitle}>Product Highlights</Text>
                  <Text style={styles.desc}>{product.description}</Text>
                </View>
              ) : null}

              {/* Ratings & Verified Buyer Reviews */}
              <View style={styles.box}>
                <View style={styles.boxHead}>
                  <Text style={styles.boxTitle}>Ratings &amp; Reviews ({product.review_count})</Text>
                  {product.can_review ? (
                    <Pressable onPress={() => setReviewOpen(true)} style={styles.writeRevBtn}>
                      <Text style={styles.writeRevText}>Write Review</Text>
                    </Pressable>
                  ) : null}
                </View>

                {product.review_count > 0 ? (
                  <View style={styles.histWrap}>
                    <View style={styles.histScore}>
                      <Text style={styles.histBig}>{product.rating.toFixed(1)}</Text>
                      <Ionicons name="star" size={16} color={COLORS.goldInk} />
                    </View>
                    <View style={styles.histBars}>
                      {product.rating_breakdown.map((row) => (
                        <View key={row.star} style={styles.histRow}>
                          <Text style={styles.histStar}>{row.star}★</Text>
                          <View style={styles.histTrack}>
                            <View style={[styles.histFill, { width: `${row.pct}%` }]} />
                          </View>
                          <Text style={styles.histCnt}>{row.count}</Text>
                        </View>
                      ))}
                    </View>
                  </View>
                ) : null}

                {product.reviews.length > 0 ? (
                  <View style={styles.revList}>
                    {product.reviews.map((rev) => (
                      <View key={rev.id} style={styles.revItem}>
                        <View style={styles.revTop}>
                          <View style={styles.ratingPill}>
                            <Text style={styles.ratingPillText}>{rev.stars} ★</Text>
                          </View>
                          <Text style={styles.revAuthor}>{rev.author}</Text>
                          <Text style={styles.revDate}>{rev.created_at}</Text>
                        </View>
                        {rev.review_text ? (
                          <Text style={styles.revBody}>{rev.review_text}</Text>
                        ) : null}
                      </View>
                    ))}
                  </View>
                ) : (
                  <Text style={styles.emptyRev}>No reviews yet — be the first verified buyer!</Text>
                )}
              </View>
            </View>

            {/* 1. Similar Products (FIRST) */}
            {data.similar.length > 0 ? (
              <View style={styles.shelfWrap}>
                <Text style={styles.shelfTitle}>
                  SIMILAR <Text style={{ color: COLORS.goldInk }}>PRODUCTS</Text>
                </Text>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.shelfList}
                >
                  {data.similar.map((item) => (
                    <ProductCard
                      key={item.id}
                      item={item}
                      width={154}
                      onPress={() => pushScreen({ name: 'product', productId: item.id })}
                    />
                  ))}
                </ScrollView>
              </View>
            ) : null}

            {/* 2. Pair It With / Frequently Bought Together (SECOND) */}
            {data.frequently_bought.length > 0 || data.pair_with.length > 0 ? (
              <View style={styles.shelfWrap}>
                <Text style={styles.shelfTitle}>
                  {data.frequently_bought.length > 0 ? 'FREQUENTLY BOUGHT ' : 'PAIR IT '}
                  <Text style={{ color: COLORS.goldInk }}>
                    {data.frequently_bought.length > 0 ? 'TOGETHER' : 'WITH'}
                  </Text>
                </Text>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.shelfList}
                >
                  {(data.frequently_bought.length > 0 ? data.frequently_bought : data.pair_with).map(
                    (item) => (
                      <ProductCard
                        key={item.id}
                        item={item}
                        width={154}
                        onPress={() => pushScreen({ name: 'product', productId: item.id })}
                      />
                    )
                  )}
                </ScrollView>
              </View>
            ) : null}

            {/* 3. Explore More Products — Full 2-Column Shop Grid (THIRD) */}
            {moreProducts.length > 0 ? (
              <View style={styles.moreWrap}>
                <View style={styles.moreHead}>
                  <Text style={styles.shelfTitleInline}>
                    MORE FROM <Text style={{ color: COLORS.goldInk }}>DESIKART</Text>
                  </Text>
                  <Pressable
                    onPress={() => {
                      hapticTap('light');
                      openExplore({});
                    }}
                    style={styles.viewAllPill}
                  >
                    <Text style={styles.viewAllText}>VIEW ALL</Text>
                  </Pressable>
                </View>

                <View style={styles.moreGrid}>
                  {moreProducts.map((item) => (
                    <View key={`more-${item.id}`} style={styles.moreGridItem}>
                      <ProductCard
                        item={item}
                        onPress={() => pushScreen({ name: 'product', productId: item.id })}
                      />
                    </View>
                  ))}
                </View>

                {moreHasNext ? (
                  <Pressable
                    onPress={handleLoadMoreCatalog}
                    disabled={loadingMore}
                    style={styles.loadMoreBtn}
                  >
                    {loadingMore ? (
                      <ActivityIndicator size="small" color={COLORS.obsidian} />
                    ) : (
                      <Text style={styles.loadMoreText}>Load More Products</Text>
                    )}
                  </Pressable>
                ) : null}
              </View>
            ) : null}
          </ScrollView>

          {/* Sticky Bottom Flipkart-Grade Conversion Bar */}
          <View style={[styles.stickyBar, { paddingBottom: Math.max(insets.bottom, 10) }]}>
            <View style={{ flex: 1 }}>
              <AnimatedPressable
                onPress={handleAddToCart}
                disabled={!canBuy || adding}
                style={[styles.btnCart, !canBuy && styles.btnDisabled]}
              >
                {adding ? (
                  <ActivityIndicator size="small" color={COLORS.white} />
                ) : (
                  <>
                    <Ionicons name="cart-outline" size={18} color={COLORS.white} />
                    <Text style={styles.btnCartText}>Add to Cart</Text>
                  </>
                )}
              </AnimatedPressable>
            </View>
            <View style={{ flex: 1 }}>
              <AnimatedPressable
                onPress={handleBuyNow}
                disabled={!canBuy}
                style={[styles.btnBuy, !canBuy && styles.btnDisabled]}
              >
                <Ionicons name="flash" size={17} color={COLORS.obsidian} />
                <Text style={styles.btnBuyText}>Buy Now</Text>
              </AnimatedPressable>
            </View>
          </View>
        </>
      )}

      {/* Fullscreen Image Lightbox Modal */}
      <Modal
        visible={lightboxOpen}
        transparent
        animationType="fade"
        onRequestClose={() => setLightboxOpen(false)}
      >
        <View style={styles.lightboxBackdrop}>
          <View style={[styles.lightboxTop, { paddingTop: Math.max(insets.top, 14) }]}>
            <Text style={styles.lightboxCounter}>
              {galleryItems.length > 1
                ? `${activePhoto + 1} / ${galleryItems.length}`
                : 'Product Photo'}
            </Text>
            <Pressable
              onPress={() => setLightboxOpen(false)}
              style={styles.lightboxClose}
              accessibilityLabel="Close full image"
            >
              <Ionicons name="close" size={22} color={COLORS.white} />
            </Pressable>
          </View>

          <View style={styles.lightboxBody}>
            {galleryItems[activePhoto]?.url ? (
              <Image
                source={{ uri: galleryItems[activePhoto].url }}
                style={{
                  width: Math.min(winWidth - 28, 520),
                  height: Math.min(winHeight * 0.62, 520),
                }}
                resizeMode="contain"
              />
            ) : null}
          </View>

          {galleryItems[activePhoto]?.alt ? (
            <Text style={styles.lightboxCaption} numberOfLines={2}>
              {galleryItems[activePhoto].alt}
            </Text>
          ) : null}

          {galleryItems.length > 1 ? (
            <View style={[styles.lightboxNav, { paddingBottom: Math.max(insets.bottom, 20) }]}>
              <Pressable
                onPress={() => goToPhoto(activePhoto - 1)}
                disabled={activePhoto === 0}
                style={[styles.lightboxNavBtn, activePhoto === 0 && { opacity: 0.35 }]}
              >
                <Ionicons name="chevron-back" size={20} color={COLORS.white} />
                <Text style={styles.lightboxNavText}>Prev</Text>
              </Pressable>
              <Pressable
                onPress={() => goToPhoto(activePhoto + 1)}
                disabled={activePhoto >= galleryItems.length - 1}
                style={[
                  styles.lightboxNavBtn,
                  activePhoto >= galleryItems.length - 1 && { opacity: 0.35 },
                ]}
              >
                <Text style={styles.lightboxNavText}>Next</Text>
                <Ionicons name="chevron-forward" size={20} color={COLORS.white} />
              </Pressable>
            </View>
          ) : (
            <View style={{ height: Math.max(insets.bottom, 24) }} />
          )}
        </View>
      </Modal>

      {/* Write Verified Review Modal */}
      <Modal visible={reviewOpen} transparent animationType="slide" onRequestClose={() => setReviewOpen(false)}>
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <View style={styles.boxHead}>
              <Text style={styles.modalTitle}>Rate this product</Text>
              <Pressable onPress={() => setReviewOpen(false)}>
                <Ionicons name="close" size={22} color={COLORS.ink} />
              </Pressable>
            </View>
            <View style={styles.starsPicker}>
              {[1, 2, 3, 4, 5].map((s) => (
                <Pressable key={s} onPress={() => setReviewStars(s)} hitSlop={6}>
                  <Ionicons
                    name={s <= reviewStars ? 'star' : 'star-outline'}
                    size={32}
                    color={COLORS.gold}
                  />
                </Pressable>
              ))}
            </View>
            <TextInput
              value={reviewText}
              onChangeText={setReviewText}
              placeholder="Share quality, fit, or delivery feedback..."
              placeholderTextColor={COLORS.inkMuted}
              multiline
              numberOfLines={4}
              style={styles.reviewInput}
            />
            <Pressable
              onPress={handleReviewSubmit}
              disabled={submittingReview}
              style={styles.submitRevBtn}
            >
              {submittingReview ? (
                <ActivityIndicator size="small" color={COLORS.white} />
              ) : (
                <Text style={styles.btnCartText}>Submit Review</Text>
              )}
            </Pressable>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: COLORS.bg },
  navBar: {
    height: 52,
    paddingHorizontal: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
    backgroundColor: COLORS.white,
  },
  navIconBtn: {
    width: 38,
    height: 38,
    borderRadius: 19,
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
  },
  navTitle: {
    flex: 1,
    fontSize: 14.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    textAlign: 'center',
    marginHorizontal: 8,
  },
  navRight: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  cartBadge: {
    position: 'absolute',
    top: 2,
    right: 2,
    minWidth: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: COLORS.gold,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 3,
  },
  cartBadgeText: { fontSize: 9.5, fontWeight: '800', color: COLORS.obsidian },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  scrollBody: { paddingBottom: 28 },
  galleryWrap: {
    backgroundColor: COLORS.surface,
    paddingTop: 12,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  galleryStageBox: {
    position: 'relative',
  },
  gallerySlide: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 14,
  },
  photoStage: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.lg,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    position: 'relative',
  },
  photoLoader: {
    position: 'absolute',
    zIndex: 2,
  },
  photoFallback: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  photoFallbackText: {
    fontSize: 12,
    color: COLORS.inkMuted,
    fontWeight: '600',
  },
  galleryArrow: {
    position: 'absolute',
    top: '50%',
    marginTop: -18,
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: 'rgba(255,255,255,0.94)',
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 5,
  },
  galleryArrowLeft: {
    left: 22,
  },
  galleryArrowRight: {
    right: 22,
  },
  galleryArrowDisabled: {
    opacity: 0.35,
  },
  photoCounter: {
    position: 'absolute',
    bottom: 10,
    left: 24,
    backgroundColor: 'rgba(20,20,20,0.82)',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  photoCounterText: { color: COLORS.white, fontSize: 11, fontWeight: '700' },
  zoomBadge: {
    position: 'absolute',
    bottom: 10,
    right: 24,
    width: 30,
    height: 30,
    borderRadius: 15,
    backgroundColor: 'rgba(255,255,255,0.94)',
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  galleryControls: {
    paddingTop: 10,
    gap: 10,
  },
  dotsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    backgroundColor: COLORS.borderStrong,
  },
  dotActive: {
    width: 18,
    backgroundColor: COLORS.obsidian,
  },
  thumbStrip: {
    paddingHorizontal: 14,
    gap: 8,
  },
  thumbBox: {
    width: 58,
    height: 58,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.white,
    borderWidth: 1.5,
    borderColor: COLORS.border,
    padding: 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  thumbBoxActive: {
    borderColor: COLORS.obsidian,
    borderWidth: 2,
  },
  thumbImg: {
    width: 46,
    height: 46,
  },
  lightboxBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(12, 13, 16, 0.96)',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
  },
  lightboxTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  lightboxCounter: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '700',
  },
  lightboxClose: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: 'rgba(255,255,255,0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  lightboxBody: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  lightboxCaption: {
    color: '#D1D5DB',
    fontSize: 12.5,
    textAlign: 'center',
    marginBottom: 14,
    paddingHorizontal: 16,
  },
  lightboxNav: {
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 14,
  },
  lightboxNavBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: RADIUS.pill,
    backgroundColor: 'rgba(255,255,255,0.14)',
  },
  lightboxNavText: {
    color: COLORS.white,
    fontSize: 13,
    fontWeight: '700',
  },
  bodyPad: { padding: 14, gap: 12 },
  title: { fontSize: 19, fontWeight: '800', color: COLORS.obsidian, lineHeight: 25 },
  badgeRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8 },
  ratingPill: {
    backgroundColor: COLORS.obsidian,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  ratingPillText: { color: COLORS.gold, fontSize: 11.5, fontWeight: '800' },
  revSummary: { fontSize: 12.5, fontWeight: '600', color: COLORS.inkMuted },
  verifiedPill: {
    backgroundColor: COLORS.cobaltSoft,
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  verifiedText: { fontSize: 11, fontWeight: '700', color: COLORS.cobalt },
  stockPill: {
    backgroundColor: COLORS.emeraldSoft,
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  stockPillText: { fontSize: 11, fontWeight: '700', color: COLORS.emerald },
  stockOos: { backgroundColor: COLORS.dangerSoft },
  stockOosText: { color: COLORS.danger },
  specialPill: {
    alignSelf: 'flex-start',
    backgroundColor: COLORS.gold,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.xs,
  },
  specialText: { fontSize: 10.5, fontWeight: '800', color: COLORS.obsidian },
  priceStrip: { flexDirection: 'row', alignItems: 'baseline', gap: 10 },
  priceNow: { fontSize: 28, fontWeight: '900', color: COLORS.obsidian },
  priceMrp: { fontSize: 15, color: COLORS.inkMuted, textDecorationLine: 'line-through' },
  priceOff: { fontSize: 14, fontWeight: '800', color: COLORS.emerald },
  box: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: RADIUS.md,
    padding: 13,
    backgroundColor: COLORS.white,
    gap: 10,
  },
  boxHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  boxTitle: { fontSize: 13.5, fontWeight: '800', color: COLORS.obsidian },
  skuTag: { fontSize: 11, color: COLORS.inkMuted, fontWeight: '600' },
  variantGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  variantChip: {
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: RADIUS.sm,
    borderWidth: 1.5,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.white,
  },
  variantChipActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  variantOos: { opacity: 0.45 },
  variantChipText: { fontSize: 13, fontWeight: '700', color: COLORS.obsidian },
  variantChipTextActive: { color: COLORS.white },
  qtyStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 13,
    paddingVertical: 9,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  qtyLabel: { fontSize: 13.5, fontWeight: '700', color: COLORS.inkSecondary },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.white,
    overflow: 'hidden',
  },
  stepBtn: { width: 36, height: 34, alignItems: 'center', justifyContent: 'center', backgroundColor: COLORS.surface },
  stepText: { fontSize: 17, fontWeight: '800', color: COLORS.obsidian },
  stepVal: { minWidth: 36, textAlign: 'center', fontSize: 14, fontWeight: '800', color: COLORS.obsidian },
  pinRow: { flexDirection: 'row', gap: 8 },
  pinInput: {
    flex: 1,
    minWidth: 0,
    height: 40,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    paddingHorizontal: 12,
    fontSize: 13.5,
    color: COLORS.ink,
  },
  pinBtn: {
    height: 40,
    paddingHorizontal: 16,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pinBtnText: { color: COLORS.white, fontSize: 13, fontWeight: '700' },
  pinMsg: { fontSize: 12.5, fontWeight: '600', color: COLORS.emerald, lineHeight: 18 },
  desc: { fontSize: 13.5, color: COLORS.inkSecondary, lineHeight: 21 },
  writeRevBtn: {
    backgroundColor: COLORS.cobaltSoft,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.xs,
  },
  writeRevText: { fontSize: 12, fontWeight: '700', color: COLORS.cobalt },
  histWrap: { flexDirection: 'row', alignItems: 'center', gap: 16 },
  histScore: { alignItems: 'center', minWidth: 56 },
  histBig: { fontSize: 28, fontWeight: '900', color: COLORS.obsidian },
  histBars: { flex: 1, gap: 4 },
  histRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  histStar: { width: 24, fontSize: 11.5, fontWeight: '700', color: COLORS.inkSecondary },
  histTrack: { flex: 1, height: 6, borderRadius: 3, backgroundColor: COLORS.surfaceMuted, overflow: 'hidden' },
  histFill: { height: '100%', backgroundColor: COLORS.emerald, borderRadius: 3 },
  histCnt: { width: 22, fontSize: 11, color: COLORS.inkMuted, textAlign: 'right' },
  revList: { gap: 10, paddingTop: 6, borderTopWidth: 1, borderTopColor: COLORS.border },
  revItem: { gap: 4, paddingBottom: 8, borderBottomWidth: 1, borderBottomColor: COLORS.surfaceMuted },
  revTop: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  revAuthor: { fontSize: 13, fontWeight: '700', color: COLORS.obsidian, flex: 1 },
  revDate: { fontSize: 11, color: COLORS.inkMuted },
  revBody: { fontSize: 13, color: COLORS.inkSecondary, lineHeight: 19 },
  emptyRev: { fontSize: 13, color: COLORS.inkMuted },
  shelfWrap: { marginTop: 18, gap: 10 },
  shelfTitle: { paddingHorizontal: 14, fontSize: 15.5, fontWeight: '900', color: COLORS.obsidian },
  shelfTitleInline: { fontSize: 15.5, fontWeight: '900', color: COLORS.obsidian },
  shelfList: { paddingHorizontal: 14, gap: 10 },
  moreWrap: {
    marginTop: 22,
    paddingHorizontal: 14,
    gap: 12,
  },
  moreHead: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  viewAllPill: {
    backgroundColor: COLORS.gold,
    paddingHorizontal: 11,
    paddingVertical: 5,
    borderRadius: RADIUS.xs,
  },
  viewAllText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.obsidian,
    letterSpacing: 0.4,
  },
  moreGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    rowGap: 14,
  },
  moreGridItem: {
    width: '48.2%',
  },
  loadMoreBtn: {
    height: 44,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 2,
  },
  loadMoreText: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  stickyBar: {
    flexDirection: 'row',
    gap: 10,
    paddingHorizontal: 12,
    paddingTop: 10,
    backgroundColor: COLORS.white,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  btnCart: {
    width: '100%',
    height: 48,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 7,
  },
  btnCartText: { color: COLORS.white, fontSize: 14, fontWeight: '800' },
  btnBuy: {
    width: '100%',
    height: 48,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.gold,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  btnBuyText: { color: COLORS.obsidian, fontSize: 14, fontWeight: '800' },
  btnDisabled: { opacity: 0.45 },
  modalBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.45)',
    justifyContent: 'flex-end',
  },
  modalCard: {
    backgroundColor: COLORS.white,
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    gap: 14,
  },
  modalTitle: { fontSize: 17, fontWeight: '800', color: COLORS.obsidian },
  starsPicker: { flexDirection: 'row', justifyContent: 'center', gap: 12, paddingVertical: 6 },
  reviewInput: {
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: RADIUS.md,
    padding: 12,
    fontSize: 14,
    minHeight: 96,
    textAlignVertical: 'top',
    color: COLORS.ink,
  },
  submitRevBtn: {
    height: 46,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
