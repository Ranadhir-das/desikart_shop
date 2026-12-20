import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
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
import { COLORS, formatINR, RADIUS } from '../theme/tokens';

export function CartScreen() {
  const insets = useSafeAreaInsets();
  const {
    token,
    user,
    cart,
    setCartState,
    updateCartQty,
    refreshUserAndBag,
    pushScreen,
    openExplore,
    showToast,
    hapticTap,
  } = useApp();

  const [refreshing, setRefreshing] = useState(false);
  const [busyItemId, setBusyItemId] = useState<number | null>(null);
  const [couponInput, setCouponInput] = useState('');
  const [applyingCoupon, setApplyingCoupon] = useState(false);
  const [appliedCoupon, setAppliedCoupon] = useState<{
    code: string;
    description: string;
    discount_amount: number;
    final_total: number;
  } | null>(null);

  const loadCart = useCallback(async () => {
    if (!token) return;
    try {
      const res = await api.getCart();
      setCartState(res.cart);
    } catch {
      // keep existing cart state
    }
  }, [token, setCartState]);

  useEffect(() => {
    if (token) {
      loadCart();
    }
  }, [token, loadCart]);

  // Re-validate applied coupon whenever subtotal changes
  useEffect(() => {
    if (!appliedCoupon || !cart) return;
    if (cart.subtotal <= 0) {
      setAppliedCoupon(null);
      return;
    }
    let cancelled = false;
    api
      .validateCoupon(appliedCoupon.code, cart.subtotal)
      .then((res) => {
        if (!cancelled) setAppliedCoupon(res.coupon);
      })
      .catch(() => {
        if (!cancelled) setAppliedCoupon(null);
      });
    return () => {
      cancelled = true;
    };
  }, [cart?.subtotal]);

  const onRefresh = async () => {
    setRefreshing(true);
    await refreshUserAndBag();
    setRefreshing(false);
  };

  const handleQty = async (itemId: number, action: 'increment' | 'decrement' | 'remove') => {
    setBusyItemId(itemId);
    await updateCartQty(itemId, action);
    setBusyItemId(null);
  };

  const handleApplyCoupon = async (codeOverride?: string) => {
    const code = (codeOverride ?? couponInput).trim().toUpperCase();
    if (!code) {
      showToast('Enter a coupon code', 'danger');
      return;
    }
    setApplyingCoupon(true);
    try {
      const res = await api.validateCoupon(code, cart?.subtotal);
      setAppliedCoupon(res.coupon);
      setCouponInput(res.coupon.code);
      hapticTap('success');
      showToast(res.message || `Coupon ${res.coupon.code} applied!`, 'success');
    } catch (err: any) {
      hapticTap('warning');
      showToast(err?.message || 'Coupon is not valid for this cart', 'danger');
    } finally {
      setApplyingCoupon(false);
    }
  };

  const clearCoupon = () => {
    setAppliedCoupon(null);
    setCouponInput('');
    hapticTap('light');
  };

  if (!token) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <View style={styles.topBar}>
          <Text style={styles.topTitle}>Shopping Cart</Text>
        </View>
        <View style={styles.emptyState}>
          <View style={styles.emptyCircle}>
            <Ionicons name="bag-handle-outline" size={38} color={COLORS.cobalt} />
          </View>
          <Text style={styles.emptyTitle}>Sign in to view your cart</Text>
          <Text style={styles.emptySubtitle}>
            Your cart stays synced across mobile and web with automatic coupon alerts.
          </Text>
          <Pressable
            onPress={() => pushScreen({ name: 'auth', mode: 'login' })}
            style={styles.primaryBtn}
          >
            <Text style={styles.primaryBtnText}>Sign In / Create Account</Text>
          </Pressable>
          <Pressable onPress={() => openExplore({})} style={styles.ghostBtn}>
            <Text style={styles.ghostBtnText}>Continue Browsing</Text>
          </Pressable>
        </View>
      </View>
    );
  }

  const items = cart?.items ?? [];
  const subtotal = cart?.subtotal ?? 0;
  const couponDiscount = appliedCoupon?.discount_amount ?? 0;
  const payable = Math.max(0, subtotal - couponDiscount);
  const totalSavings = (cart?.product_savings ?? 0) + couponDiscount;

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <View style={styles.topTitleRow}>
          <Text style={styles.topTitle}>Shopping Cart</Text>
          {cart && cart.total_items > 0 ? (
            <View style={styles.countPill}>
              <Text style={styles.countPillText}>
                {cart.total_items} {cart.total_items === 1 ? 'item' : 'items'}
              </Text>
            </View>
          ) : null}
        </View>
        {user?.profile.location_summary ? (
          <Pressable
            onPress={() => pushScreen({ name: 'addresses' })}
            style={styles.locChip}
          >
            <Ionicons name="location-sharp" size={13} color={COLORS.cobalt} />
            <Text style={styles.locChipText} numberOfLines={1}>
              {user.profile.zip_code || user.profile.city}
            </Text>
          </Pressable>
        ) : null}
      </View>

      {items.length === 0 ? (
        <ScrollView
          contentContainerStyle={styles.emptyScroll}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          <View style={styles.emptyState}>
            <View style={styles.emptyCircle}>
              <Ionicons name="cart-outline" size={38} color={COLORS.obsidian} />
            </View>
            <Text style={styles.emptyTitle}>Your DesiKart bag is empty</Text>
            <Text style={styles.emptySubtitle}>
              Discover curated everyday essentials, flash deals, and smart budget picks.
            </Text>
            <Pressable onPress={() => openExplore({ sort: 'deals' })} style={styles.primaryBtn}>
              <Text style={styles.primaryBtnText}>Explore Top Deals</Text>
            </Pressable>
          </View>
        </ScrollView>
      ) : (
        <>
          <ScrollView
            style={styles.scroll}
            contentContainerStyle={styles.scrollContent}
            showsVerticalScrollIndicator={false}
            refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
          >
            {cart?.has_stock_issues ? (
              <View style={styles.alertBanner}>
                <Ionicons name="warning" size={18} color={COLORS.danger} />
                <Text style={styles.alertText}>
                  One or more items exceed available stock. Please adjust quantities to checkout.
                </Text>
              </View>
            ) : null}

            {/* Coupon Unlock Nudge */}
            {cart?.next_coupon ? (
              <View style={styles.nudgeCard}>
                <View style={styles.nudgeIcon}>
                  <Ionicons name="sparkles" size={16} color={COLORS.goldInk} />
                </View>
                <View style={styles.nudgeBody}>
                  <Text style={styles.nudgeTitle}>
                    Add {formatINR(cart.next_coupon.gap)} more to unlock{' '}
                    <Text style={styles.nudgeCode}>{cart.next_coupon.code}</Text>
                  </Text>
                  <Text style={styles.nudgeSub}>{cart.next_coupon.label}</Text>
                </View>
              </View>
            ) : null}

            {/* Cart Items */}
            <View style={styles.section}>
              {items.map((item) => {
                const isBusy = busyItemId === item.id;
                return (
                  <View
                    key={item.id}
                    style={[styles.itemCard, item.stock_issue && styles.itemCardError]}
                  >
                    <Pressable
                      onPress={() => pushScreen({ name: 'product', productId: item.product_id })}
                      style={styles.thumbFrame}
                    >
                      {item.image_url ? (
                        <Image
                          source={{ uri: item.image_url }}
                          style={styles.thumb}
                          resizeMode="contain"
                        />
                      ) : (
                        <Ionicons name="cube-outline" size={24} color={COLORS.borderStrong} />
                      )}
                    </Pressable>

                    <View style={styles.itemBody}>
                      <Pressable
                        onPress={() => pushScreen({ name: 'product', productId: item.product_id })}
                      >
                        <Text style={styles.itemName} numberOfLines={2}>
                          {item.name}
                        </Text>
                      </Pressable>

                      <View style={styles.itemTagsRow}>
                        <Text style={styles.itemCat}>{item.category}</Text>
                        {item.variant_label ? (
                          <View style={styles.variantChip}>
                            <Text style={styles.variantChipText}>{item.variant_label}</Text>
                          </View>
                        ) : null}
                      </View>

                      <View style={styles.itemPriceRow}>
                        <Text style={styles.itemPrice}>{formatINR(item.unit_price)}</Text>
                        {item.mrp > item.unit_price ? (
                          <>
                            <Text style={styles.itemMrp}>{formatINR(item.mrp)}</Text>
                            <Text style={styles.itemPct}>{item.discount_percentage}% off</Text>
                          </>
                        ) : null}
                      </View>

                      {item.stock_issue ? (
                        <Text style={styles.stockErrText}>
                          Only {item.available_stock} available in stock
                        </Text>
                      ) : null}

                      <View style={styles.itemControls}>
                        <View style={styles.stepper}>
                          <Pressable
                            onPress={() => handleQty(item.id, 'decrement')}
                            disabled={isBusy}
                            style={styles.stepBtn}
                            hitSlop={6}
                          >
                            <Ionicons
                              name={item.quantity <= 1 ? 'trash-outline' : 'remove'}
                              size={15}
                              color={item.quantity <= 1 ? COLORS.danger : COLORS.obsidian}
                            />
                          </Pressable>
                          <View style={styles.qtyBox}>
                            {isBusy ? (
                              <ActivityIndicator size="small" color={COLORS.obsidian} />
                            ) : (
                              <Text style={styles.qtyText}>{item.quantity}</Text>
                            )}
                          </View>
                          <Pressable
                            onPress={() => handleQty(item.id, 'increment')}
                            disabled={isBusy || item.quantity >= item.available_stock}
                            style={[
                              styles.stepBtn,
                              item.quantity >= item.available_stock && styles.stepBtnDisabled,
                            ]}
                            hitSlop={6}
                          >
                            <Ionicons name="add" size={16} color={COLORS.obsidian} />
                          </Pressable>
                        </View>

                        <Text style={styles.lineTotal}>{formatINR(item.subtotal)}</Text>

                        <Pressable
                          onPress={() => handleQty(item.id, 'remove')}
                          disabled={isBusy}
                          hitSlop={8}
                          style={styles.removeBtn}
                        >
                          <Text style={styles.removeBtnText}>Remove</Text>
                        </Pressable>
                      </View>
                    </View>
                  </View>
                );
              })}
            </View>

            {/* Coupons Card */}
            <View style={styles.card}>
              <View style={styles.cardHeader}>
                <Ionicons name="pricetag-outline" size={17} color={COLORS.obsidian} />
                <Text style={styles.cardTitle}>Offers & Coupons</Text>
              </View>

              {appliedCoupon ? (
                <View style={styles.appliedPill}>
                  <View style={styles.appliedLeft}>
                    <Ionicons name="checkmark-circle" size={18} color={COLORS.emerald} />
                    <View>
                      <Text style={styles.appliedCode}>{appliedCoupon.code} applied</Text>
                      <Text style={styles.appliedDesc}>
                        You save {formatINR(appliedCoupon.discount_amount)} on this order
                      </Text>
                    </View>
                  </View>
                  <Pressable onPress={clearCoupon} hitSlop={8}>
                    <Text style={styles.removeCouponText}>Remove</Text>
                  </Pressable>
                </View>
              ) : (
                <View style={styles.couponRow}>
                  <TextInput
                    value={couponInput}
                    onChangeText={(t) => setCouponInput(t.toUpperCase())}
                    placeholder="Enter coupon code"
                    placeholderTextColor={COLORS.inkMuted}
                    autoCapitalize="characters"
                    style={styles.couponInput}
                    returnKeyType="done"
                    onSubmitEditing={() => handleApplyCoupon()}
                  />
                  <Pressable
                    onPress={() => handleApplyCoupon()}
                    disabled={applyingCoupon}
                    style={styles.applyBtn}
                  >
                    {applyingCoupon ? (
                      <ActivityIndicator size="small" color={COLORS.white} />
                    ) : (
                      <Text style={styles.applyBtnText}>Apply</Text>
                    )}
                  </Pressable>
                </View>
              )}

              {cart && cart.available_coupons.length > 0 ? (
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.couponChips}
                >
                  {cart.available_coupons.map((c) => {
                    const isSelected = appliedCoupon?.code === c.code;
                    return (
                      <Pressable
                        key={c.code}
                        onPress={() => handleApplyCoupon(c.code)}
                        disabled={!c.eligible || applyingCoupon}
                        style={[
                          styles.couponChip,
                          isSelected && styles.couponChipActive,
                          !c.eligible && styles.couponChipLocked,
                        ]}
                      >
                        <Text style={styles.couponChipCode}>{c.code}</Text>
                        <Text style={styles.couponChipDesc} numberOfLines={1}>
                          {c.eligible
                            ? c.description
                            : `Min order ${formatINR(c.min_order_amount)}`}
                        </Text>
                      </Pressable>
                    );
                  })}
                </ScrollView>
              ) : null}
            </View>

            {/* Price Summary */}
            <View style={styles.card}>
              <Text style={styles.cardTitle}>Price Details</Text>
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>
                  MRP ({cart?.total_items} {cart?.total_items === 1 ? 'item' : 'items'})
                </Text>
                <Text style={styles.summaryValue}>{formatINR(cart?.mrp_total)}</Text>
              </View>
              {(cart?.product_savings ?? 0) > 0 ? (
                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Product Discount</Text>
                  <Text style={styles.summaryGreen}>−{formatINR(cart?.product_savings)}</Text>
                </View>
              ) : null}
              {couponDiscount > 0 ? (
                <View style={styles.summaryRow}>
                  <Text style={styles.summaryLabel}>Coupon ({appliedCoupon?.code})</Text>
                  <Text style={styles.summaryGreen}>−{formatINR(couponDiscount)}</Text>
                </View>
              ) : null}
              <View style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>Delivery Charges</Text>
                <Text style={styles.summaryGreen}>FREE</Text>
              </View>
              <View style={styles.divider} />
              <View style={styles.summaryRow}>
                <Text style={styles.totalLabel}>Total Payable</Text>
                <Text style={styles.totalValue}>{formatINR(payable)}</Text>
              </View>
              {totalSavings > 0 ? (
                <View style={styles.savingsPill}>
                  <Ionicons name="shield-checkmark" size={14} color={COLORS.emerald} />
                  <Text style={styles.savingsText}>
                    You’re saving {formatINR(totalSavings)} on this order
                  </Text>
                </View>
              ) : null}
            </View>

            {/* Complete Your Cart AI Carousel */}
            {cart && cart.recommendations.length > 0 ? (
              <View style={styles.recSection}>
                <Text style={styles.recTitle}>Complete Your Cart</Text>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  contentContainerStyle={styles.recRow}
                >
                  {cart.recommendations.map((rec) => (
                    <ProductCard
                      key={rec.id}
                      item={rec}
                      width={162}
                      onPress={() => pushScreen({ name: 'product', productId: rec.id })}
                    />
                  ))}
                </ScrollView>
              </View>
            ) : null}

            <View style={{ height: 24 }} />
          </ScrollView>

          {/* Sticky Checkout Bar floating cleanly above the rounded dock */}
          <View
            style={[
              styles.stickyFooter,
              { marginBottom: Math.max(insets.bottom, 10) + 74 },
            ]}
          >
            <View>
              <Text style={styles.footerTotal}>{formatINR(payable)}</Text>
              <Text style={styles.footerSub}>
                {totalSavings > 0 ? `Saved ${formatINR(totalSavings)}` : 'Free pan-India delivery'}
              </Text>
            </View>
            <Pressable
              onPress={() => {
                hapticTap('light');
                pushScreen({
                  name: 'checkout',
                  initialCoupon: appliedCoupon?.code,
                });
              }}
              disabled={cart?.has_stock_issues}
              style={({ pressed }) => [
                styles.checkoutBtn,
                cart?.has_stock_issues && styles.checkoutBtnDisabled,
                pressed && { opacity: 0.88 },
              ]}
            >
              <Text style={styles.checkoutBtnText}>Proceed to Checkout</Text>
              <Ionicons name="arrow-forward" size={16} color={COLORS.gold} />
            </Pressable>
          </View>
        </>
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
    justifyContent: 'space-between',
    gap: 10,
  },
  topTitleRow: {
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
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  locChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.cobaltSoft,
    maxWidth: 130,
  },
  locChipText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: COLORS.cobalt,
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
    textAlign: 'center',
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
    paddingHorizontal: 22,
    paddingVertical: 13,
    borderRadius: RADIUS.md,
    minWidth: 220,
    alignItems: 'center',
  },
  primaryBtnText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: '700',
  },
  ghostBtn: {
    paddingHorizontal: 18,
    paddingVertical: 10,
  },
  ghostBtnText: {
    color: COLORS.cobalt,
    fontSize: 13.5,
    fontWeight: '700',
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    padding: 14,
    gap: 12,
  },
  alertBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: COLORS.dangerSoft,
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: RADIUS.md,
    padding: 12,
  },
  alertText: {
    flex: 1,
    fontSize: 12.5,
    fontWeight: '600',
    color: COLORS.danger,
  },
  nudgeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: COLORS.goldSoft,
    borderWidth: 1,
    borderColor: '#FDE68A',
    borderRadius: RADIUS.md,
    padding: 12,
  },
  nudgeIcon: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: COLORS.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  nudgeBody: {
    flex: 1,
  },
  nudgeTitle: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  nudgeCode: {
    color: COLORS.cobalt,
    fontWeight: '800',
  },
  nudgeSub: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
    marginTop: 2,
  },
  section: {
    gap: 10,
  },
  itemCard: {
    flexDirection: 'row',
    gap: 12,
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 12,
  },
  itemCardError: {
    borderColor: COLORS.danger,
  },
  thumbFrame: {
    width: 82,
    height: 88,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 6,
    alignItems: 'center',
    justifyContent: 'center',
  },
  thumb: {
    width: '100%',
    height: '100%',
  },
  itemBody: {
    flex: 1,
    minWidth: 0,
  },
  itemName: {
    fontSize: 13.5,
    fontWeight: '700',
    color: COLORS.obsidian,
    lineHeight: 18,
  },
  itemTagsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 4,
  },
  itemCat: {
    fontSize: 11,
    color: COLORS.inkMuted,
    fontWeight: '600',
  },
  variantChip: {
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: 5,
  },
  variantChipText: {
    fontSize: 10.5,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  itemPriceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 6,
  },
  itemPrice: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  itemMrp: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    textDecorationLine: 'line-through',
  },
  itemPct: {
    fontSize: 11,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  stockErrText: {
    fontSize: 11,
    fontWeight: '700',
    color: COLORS.danger,
    marginTop: 4,
  },
  itemControls: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 10,
    gap: 8,
  },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.surface,
    overflow: 'hidden',
  },
  stepBtn: {
    width: 30,
    height: 30,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepBtnDisabled: {
    opacity: 0.35,
  },
  qtyBox: {
    minWidth: 28,
    alignItems: 'center',
    justifyContent: 'center',
  },
  qtyText: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  lineTotal: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  removeBtn: {
    paddingHorizontal: 4,
    paddingVertical: 4,
  },
  removeBtnText: {
    fontSize: 11.5,
    fontWeight: '700',
    color: COLORS.inkMuted,
  },
  card: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 10,
  },
  cardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
  },
  cardTitle: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  couponRow: {
    flexDirection: 'row',
    gap: 8,
  },
  couponInput: {
    flex: 1,
    minWidth: 0,
    height: 42,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  applyBtn: {
    height: 42,
    paddingHorizontal: 18,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  applyBtnText: {
    color: COLORS.white,
    fontSize: 13,
    fontWeight: '800',
  },
  appliedPill: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    backgroundColor: COLORS.emeraldSoft,
    borderWidth: 1,
    borderColor: '#BBF7D0',
    borderRadius: RADIUS.sm,
    padding: 10,
  },
  appliedLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    flex: 1,
  },
  appliedCode: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.emerald,
  },
  appliedDesc: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
  },
  removeCouponText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.danger,
  },
  couponChips: {
    gap: 8,
    paddingTop: 2,
  },
  couponChip: {
    paddingHorizontal: 11,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: COLORS.cobalt,
    backgroundColor: COLORS.cobaltSoft,
    maxWidth: 195,
  },
  couponChipActive: {
    borderStyle: 'solid',
    borderColor: COLORS.emerald,
    backgroundColor: COLORS.emeraldSoft,
  },
  couponChipLocked: {
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    opacity: 0.72,
  },
  couponChipCode: {
    fontSize: 12,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  couponChipDesc: {
    fontSize: 10.5,
    color: COLORS.inkSecondary,
    marginTop: 2,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  summaryLabel: {
    fontSize: 13,
    color: COLORS.inkSecondary,
  },
  summaryValue: {
    fontSize: 13.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  summaryGreen: {
    fontSize: 13.5,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  divider: {
    height: 1,
    backgroundColor: COLORS.border,
    marginVertical: 2,
  },
  totalLabel: {
    fontSize: 15,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  totalValue: {
    fontSize: 16.5,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  savingsPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: COLORS.emeraldSoft,
    borderRadius: RADIUS.sm,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  savingsText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  recSection: {
    gap: 10,
    marginTop: 4,
  },
  recTitle: {
    fontSize: 15.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  recRow: {
    gap: 10,
    paddingRight: 10,
  },
  stickyFooter: {
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 20,
    marginHorizontal: 14,
    paddingHorizontal: 14,
    paddingVertical: 11,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  footerTotal: {
    fontSize: 17.5,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  footerSub: {
    fontSize: 11,
    fontWeight: '600',
    color: COLORS.emerald,
  },
  checkoutBtn: {
    flex: 1,
    maxWidth: 230,
    height: 46,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingHorizontal: 16,
  },
  checkoutBtnDisabled: {
    backgroundColor: COLORS.borderStrong,
  },
  checkoutBtnText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: '800',
  },
});
