import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { BuyNowDraft, useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';
import type { OrderData, SavedAddressData } from '../types/api';

interface CheckoutScreenProps {
  buyNow?: BuyNowDraft;
  initialCoupon?: string;
}

export function CheckoutScreen({ buyNow, initialCoupon }: CheckoutScreenProps) {
  const insets = useSafeAreaInsets();
  const {
    user,
    cart,
    popScreen,
    pushScreen,
    resetToTab,
    refreshUserAndBag,
    showToast,
    hapticTap,
  } = useApp();

  const [addresses, setAddresses] = useState<SavedAddressData[]>([]);
  const [selectedAddrId, setSelectedAddrId] = useState<number | null>(null);

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.profile.phone_number || '');
  const [pincode, setPincode] = useState(user?.profile.zip_code || '');
  const [city, setCity] = useState(user?.profile.city || '');
  const [shippingAddress, setShippingAddress] = useState(user?.profile.shipping_address || '');
  const [deliveryEta, setDeliveryEta] = useState(user?.profile.delivery_estimate || '');
  const [lookingUpPin, setLookingUpPin] = useState(false);

  const [couponCode, setCouponCode] = useState(initialCoupon || '');
  const [couponDiscount, setCouponDiscount] = useState(0);
  const [appliedCode, setAppliedCode] = useState('');
  const [checkingCoupon, setCheckingCoupon] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [confirmedOrder, setConfirmedOrder] = useState<OrderData | null>(null);

  const baseSubtotal = buyNow ? buyNow.unitPrice * buyNow.quantity : cart?.subtotal ?? 0;

  useEffect(() => {
    api
      .getAddresses()
      .then((res) => {
        setAddresses(res.addresses);
        const def = res.addresses.find((a) => a.is_default) || res.addresses[0];
        if (def) {
          applyAddress(def);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (initialCoupon && baseSubtotal > 0) {
      validateCouponCode(initialCoupon, true);
    }
  }, [initialCoupon, baseSubtotal]);

  const applyAddress = (addr: SavedAddressData) => {
    setSelectedAddrId(addr.id);
    setFullName(addr.full_name);
    setPhone(addr.phone_number);
    setShippingAddress(addr.shipping_address);
    setCity(addr.city);
    setPincode(addr.zip_code);
  };

  const handlePincodeChange = (val: string) => {
    const digits = val.replace(/\D/g, '').slice(0, 6);
    setPincode(digits);
    setSelectedAddrId(null);
    if (digits.length === 6) {
      setLookingUpPin(true);
      api
        .lookupPincode(digits)
        .then((res) => {
          if (res.location.city) setCity(res.location.city);
          if (res.location.delivery_estimate) setDeliveryEta(res.location.delivery_estimate);
        })
        .catch(() => {})
        .finally(() => setLookingUpPin(false));
    }
  };

  const validateCouponCode = async (rawCode: string, silent = false) => {
    const clean = rawCode.trim().toUpperCase();
    if (!clean) {
      setAppliedCode('');
      setCouponDiscount(0);
      return;
    }
    setCheckingCoupon(true);
    try {
      const res = await api.validateCoupon(clean, baseSubtotal);
      setAppliedCode(res.coupon.code);
      setCouponCode(res.coupon.code);
      setCouponDiscount(res.coupon.discount_amount);
      if (!silent) {
        hapticTap('success');
        showToast(res.message || `Applied ${res.coupon.code}`, 'success');
      }
    } catch (err: any) {
      setAppliedCode('');
      setCouponDiscount(0);
      if (!silent) {
        hapticTap('warning');
        showToast(err?.message || 'Coupon invalid', 'danger');
      }
    } finally {
      setCheckingCoupon(false);
    }
  };

  const handlePlaceOrder = async () => {
    setErrorMsg('');
    const cleanPhone = phone.replace(/\D/g, '');
    if (!fullName.trim()) {
      setErrorMsg('Please enter the recipient full name.');
      return;
    }
    if (cleanPhone.length < 10) {
      setErrorMsg('Please enter a valid 10-digit mobile number.');
      return;
    }
    if (pincode.trim().length !== 6) {
      setErrorMsg('Please enter a valid 6-digit Indian pincode.');
      return;
    }
    if (!city.trim() || !shippingAddress.trim()) {
      setErrorMsg('Please enter your city and complete street address.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await api.checkout({
        full_name: fullName.trim(),
        phone_number: cleanPhone.slice(-10),
        shipping_address: shippingAddress.trim(),
        city: city.trim(),
        pincode: pincode.trim(),
        coupon_code: appliedCode || undefined,
        ...(buyNow
          ? {
              buy_now_product_id: buyNow.productId,
              quantity: buyNow.quantity,
              variant_id: buyNow.variantId ?? null,
            }
          : {}),
      });
      hapticTap('success');
      setConfirmedOrder(res.order);
      await refreshUserAndBag();
    } catch (err: any) {
      hapticTap('warning');
      setErrorMsg(err?.message || 'Could not place order. Please review your details.');
    } finally {
      setSubmitting(false);
    }
  };

  if (confirmedOrder) {
    return (
      <View style={[styles.container, { paddingTop: insets.top }]}>
        <ScrollView contentContainerStyle={styles.successWrap}>
          <View style={styles.successBadge}>
            <Ionicons name="checkmark" size={42} color={COLORS.white} />
          </View>
          <Text style={styles.successTitle}>Order Confirmed!</Text>
          <Text style={styles.successSub}>
            Order #{confirmedOrder.id} has been placed and is being prepared for dispatch.
          </Text>

          <View style={styles.successCard}>
            <View style={styles.successRow}>
              <Text style={styles.successLabel}>Delivering To</Text>
              <Text style={styles.successVal}>{confirmedOrder.full_name}</Text>
            </View>
            <Text style={styles.successAddr}>
              {confirmedOrder.shipping_address}, {confirmedOrder.city} — {confirmedOrder.pincode}
            </Text>
            <View style={styles.divider} />
            <View style={styles.successRow}>
              <Text style={styles.successLabel}>Payment Mode</Text>
              <Text style={styles.successVal}>Cash / UPI on Delivery</Text>
            </View>
            {confirmedOrder.coupon_code ? (
              <View style={styles.successRow}>
                <Text style={styles.successLabel}>Coupon ({confirmedOrder.coupon_code})</Text>
                <Text style={styles.summaryGreen}>
                  −{formatINR(confirmedOrder.discount_amount)}
                </Text>
              </View>
            ) : null}
            <View style={styles.successRow}>
              <Text style={styles.totalLabel}>Total Amount</Text>
              <Text style={styles.totalValue}>{formatINR(confirmedOrder.total_amount)}</Text>
            </View>
          </View>

          <Pressable
            onPress={() => {
              resetToTab('account');
              pushScreen({ name: 'orders' });
            }}
            style={styles.primaryBtn}
          >
            <Text style={styles.primaryBtnText}>Track My Orders</Text>
          </Pressable>
          <Pressable onPress={() => resetToTab('home')} style={styles.secondaryBtn}>
            <Text style={styles.secondaryBtnText}>Continue Shopping</Text>
          </Pressable>
        </ScrollView>
      </View>
    );
  }

  const grandTotal = Math.max(0, baseSubtotal - couponDiscount);

  return (
    <KeyboardAvoidingView
      style={[styles.container, { paddingTop: insets.top }]}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={styles.header}>
        <Pressable onPress={popScreen} hitSlop={10} style={styles.backBtn}>
          <Ionicons name="arrow-back" size={22} color={COLORS.obsidian} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>Secure Checkout</Text>
          <Text style={styles.headerSub}>
            {buyNow
              ? 'Express Buy Now'
              : `${cart?.total_items ?? 0} ${(cart?.total_items ?? 0) === 1 ? 'item' : 'items'} in bag`}
          </Text>
        </View>
        <Ionicons name="lock-closed" size={18} color={COLORS.emerald} />
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        {/* Order Items Preview */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Order Summary</Text>
          {buyNow ? (
            <View style={styles.miniRow}>
              {buyNow.imageUrl ? (
                <Image
                  source={{ uri: buyNow.imageUrl }}
                  style={styles.miniThumb}
                  resizeMode="contain"
                />
              ) : null}
              <View style={{ flex: 1 }}>
                <Text style={styles.miniName} numberOfLines={2}>
                  {buyNow.productName}
                </Text>
                <Text style={styles.miniMeta}>
                  Qty {buyNow.quantity}
                  {buyNow.variantLabel ? ` • ${buyNow.variantLabel}` : ''}
                </Text>
              </View>
              <Text style={styles.miniPrice}>
                {formatINR(buyNow.unitPrice * buyNow.quantity)}
              </Text>
            </View>
          ) : (
            (cart?.items ?? []).map((item) => (
              <View key={item.id} style={styles.miniRow}>
                {item.image_url ? (
                  <Image
                    source={{ uri: item.image_url }}
                    style={styles.miniThumb}
                    resizeMode="contain"
                  />
                ) : null}
                <View style={{ flex: 1 }}>
                  <Text style={styles.miniName} numberOfLines={1}>
                    {item.name}
                  </Text>
                  <Text style={styles.miniMeta}>
                    Qty {item.quantity}
                    {item.variant_label ? ` • ${item.variant_label}` : ''}
                  </Text>
                </View>
                <Text style={styles.miniPrice}>{formatINR(item.subtotal)}</Text>
              </View>
            ))
          )}
        </View>

        {/* Saved Addresses Selector */}
        {addresses.length > 0 ? (
          <View style={styles.card}>
            <View style={styles.rowBetween}>
              <Text style={styles.sectionTitle}>Saved Addresses</Text>
              <Pressable onPress={() => pushScreen({ name: 'addresses' })}>
                <Text style={styles.linkText}>Manage</Text>
              </Pressable>
            </View>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.addrRow}
            >
              {addresses.map((addr) => {
                const active = selectedAddrId === addr.id;
                return (
                  <Pressable
                    key={addr.id}
                    onPress={() => {
                      hapticTap('light');
                      applyAddress(addr);
                    }}
                    style={[styles.addrCard, active && styles.addrCardActive]}
                  >
                    <View style={styles.rowBetween}>
                      <View style={styles.addrTag}>
                        <Text style={styles.addrTagText}>{addr.label}</Text>
                      </View>
                      {active ? (
                        <Ionicons name="checkmark-circle" size={16} color={COLORS.cobalt} />
                      ) : null}
                    </View>
                    <Text style={styles.addrName} numberOfLines={1}>
                      {addr.full_name}
                    </Text>
                    <Text style={styles.addrLine} numberOfLines={2}>
                      {addr.shipping_address}, {addr.city} {addr.zip_code}
                    </Text>
                  </Pressable>
                );
              })}
            </ScrollView>
          </View>
        ) : null}

        {/* Delivery Form */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Delivery Address</Text>

          <View style={styles.field}>
            <Text style={styles.label}>Full Name</Text>
            <TextInput
              value={fullName}
              onChangeText={(t) => {
                setFullName(t);
                setSelectedAddrId(null);
              }}
              placeholder="Recipient name"
              placeholderTextColor={COLORS.inkMuted}
              style={styles.input}
            />
          </View>

          <View style={styles.twoCol}>
            <View style={[styles.field, { flex: 1, minWidth: 0 }]}>
              <Text style={styles.label}>Mobile Number</Text>
              <TextInput
                value={phone}
                onChangeText={(t) => {
                  setPhone(t.replace(/\D/g, '').slice(0, 10));
                  setSelectedAddrId(null);
                }}
                placeholder="10-digit number"
                placeholderTextColor={COLORS.inkMuted}
                keyboardType="phone-pad"
                style={styles.input}
              />
            </View>
            <View style={[styles.field, { width: 118 }]}>
              <Text style={styles.label}>Pincode</Text>
              <View style={styles.pinInputWrap}>
                <TextInput
                  value={pincode}
                  onChangeText={handlePincodeChange}
                  placeholder="700039"
                  placeholderTextColor={COLORS.inkMuted}
                  keyboardType="number-pad"
                  style={[styles.input, { paddingRight: 28 }]}
                />
                {lookingUpPin ? (
                  <ActivityIndicator
                    size="small"
                    color={COLORS.cobalt}
                    style={styles.pinSpinner}
                  />
                ) : null}
              </View>
            </View>
          </View>

          {deliveryEta ? (
            <View style={styles.etaPill}>
              <Ionicons name="flash" size={13} color={COLORS.emerald} />
              <Text style={styles.etaText}>{deliveryEta}</Text>
            </View>
          ) : null}

          <View style={styles.field}>
            <Text style={styles.label}>City / District</Text>
            <TextInput
              value={city}
              onChangeText={(t) => {
                setCity(t);
                setSelectedAddrId(null);
              }}
              placeholder="e.g. Kolkata"
              placeholderTextColor={COLORS.inkMuted}
              style={styles.input}
            />
          </View>

          <View style={styles.field}>
            <Text style={styles.label}>House No, Street & Landmark</Text>
            <TextInput
              value={shippingAddress}
              onChangeText={(t) => {
                setShippingAddress(t);
                setSelectedAddrId(null);
              }}
              placeholder="Flat / House No, Road, Area, Landmark"
              placeholderTextColor={COLORS.inkMuted}
              multiline
              numberOfLines={3}
              style={[styles.input, styles.textArea]}
            />
          </View>
        </View>

        {/* Promo Code */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Promo Code</Text>
          <View style={styles.couponRow}>
            <TextInput
              value={couponCode}
              onChangeText={(t) => setCouponCode(t.toUpperCase())}
              placeholder="Optional coupon code"
              placeholderTextColor={COLORS.inkMuted}
              autoCapitalize="characters"
              style={[styles.input, { flex: 1 }]}
            />
            <Pressable
              onPress={() => validateCouponCode(couponCode)}
              disabled={checkingCoupon}
              style={styles.applyBtn}
            >
              {checkingCoupon ? (
                <ActivityIndicator size="small" color={COLORS.white} />
              ) : (
                <Text style={styles.applyBtnText}>Apply</Text>
              )}
            </Pressable>
          </View>
          {appliedCode ? (
            <Text style={styles.appliedNote}>
              {appliedCode} applied — saving {formatINR(couponDiscount)}
            </Text>
          ) : null}
        </View>

        {/* Payment Mode */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Payment Method</Text>
          <View style={styles.paymentBox}>
            <View style={styles.paymentIcon}>
              <Ionicons name="cash-outline" size={20} color={COLORS.emerald} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.paymentTitle}>Cash / UPI on Delivery</Text>
              <Text style={styles.paymentSub}>Pay securely at your doorstep when delivered</Text>
            </View>
            <Ionicons name="radio-button-on" size={20} color={COLORS.cobalt} />
          </View>
        </View>

        {/* Bill Summary */}
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Bill Summary</Text>
          <View style={styles.rowBetween}>
            <Text style={styles.summaryLabel}>Items Subtotal</Text>
            <Text style={styles.summaryVal}>{formatINR(baseSubtotal)}</Text>
          </View>
          {couponDiscount > 0 ? (
            <View style={styles.rowBetween}>
              <Text style={styles.summaryLabel}>Coupon Discount ({appliedCode})</Text>
              <Text style={styles.summaryGreen}>−{formatINR(couponDiscount)}</Text>
            </View>
          ) : null}
          <View style={styles.rowBetween}>
            <Text style={styles.summaryLabel}>Shipping</Text>
            <Text style={styles.summaryGreen}>FREE</Text>
          </View>
          <View style={styles.divider} />
          <View style={styles.rowBetween}>
            <Text style={styles.totalLabel}>Amount Payable</Text>
            <Text style={styles.totalValue}>{formatINR(grandTotal)}</Text>
          </View>
        </View>

        {errorMsg ? (
          <View style={styles.errorBox}>
            <Ionicons name="alert-circle" size={17} color={COLORS.danger} />
            <Text style={styles.errorText}>{errorMsg}</Text>
          </View>
        ) : null}

        <View style={{ height: 24 }} />
      </ScrollView>

      <View style={[styles.stickyFooter, { paddingBottom: Math.max(insets.bottom, 12) }]}>
        <View>
          <Text style={styles.footerLabel}>Pay on Delivery</Text>
          <Text style={styles.footerTotal}>{formatINR(grandTotal)}</Text>
        </View>
        <Pressable
          onPress={handlePlaceOrder}
          disabled={submitting}
          style={({ pressed }) => [
            styles.placeBtn,
            submitting && { opacity: 0.7 },
            pressed && { opacity: 0.88 },
          ]}
        >
          {submitting ? (
            <ActivityIndicator size="small" color={COLORS.white} />
          ) : (
            <>
              <Text style={styles.placeBtnText}>Place Order</Text>
              <Ionicons name="checkmark-circle" size={18} color={COLORS.gold} />
            </>
          )}
        </Pressable>
      </View>
    </KeyboardAvoidingView>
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
    fontSize: 17,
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
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 10,
  },
  sectionTitle: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  linkText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.cobalt,
  },
  miniRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  miniThumb: {
    width: 44,
    height: 44,
    borderRadius: 8,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  miniName: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  miniMeta: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 2,
  },
  miniPrice: {
    fontSize: 13.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  addrRow: {
    gap: 10,
  },
  addrCard: {
    width: 210,
    padding: 11,
    borderRadius: RADIUS.sm,
    borderWidth: 1.5,
    borderColor: COLORS.border,
    backgroundColor: COLORS.surface,
    gap: 5,
  },
  addrCardActive: {
    borderColor: COLORS.cobalt,
    backgroundColor: COLORS.cobaltSoft,
  },
  addrTag: {
    backgroundColor: COLORS.white,
    borderRadius: 5,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  addrTagText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  addrName: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  addrLine: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
    lineHeight: 16,
  },
  field: {
    gap: 5,
  },
  twoCol: {
    flexDirection: 'row',
    gap: 10,
  },
  label: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  input: {
    height: 43,
    minWidth: 0,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13.5,
    color: COLORS.obsidian,
  },
  textArea: {
    height: 76,
    paddingTop: 10,
    textAlignVertical: 'top',
  },
  pinInputWrap: {
    position: 'relative',
    justifyContent: 'center',
  },
  pinSpinner: {
    position: 'absolute',
    right: 8,
  },
  etaPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: COLORS.emeraldSoft,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
  },
  etaText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  couponRow: {
    flexDirection: 'row',
    gap: 8,
  },
  applyBtn: {
    height: 43,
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
  appliedNote: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.emerald,
  },
  paymentBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 11,
    padding: 12,
    borderRadius: RADIUS.sm,
    borderWidth: 1.5,
    borderColor: COLORS.cobalt,
    backgroundColor: COLORS.cobaltSoft,
  },
  paymentIcon: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: COLORS.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  paymentTitle: {
    fontSize: 13.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  paymentSub: {
    fontSize: 11.5,
    color: COLORS.inkSecondary,
    marginTop: 1,
  },
  summaryLabel: {
    fontSize: 13,
    color: COLORS.inkSecondary,
  },
  summaryVal: {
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
    fontSize: 17,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: COLORS.dangerSoft,
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: RADIUS.sm,
    padding: 11,
  },
  errorText: {
    flex: 1,
    fontSize: 12.5,
    fontWeight: '600',
    color: COLORS.danger,
  },
  stickyFooter: {
    backgroundColor: COLORS.white,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
    paddingHorizontal: 16,
    paddingTop: 12,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  footerLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  footerTotal: {
    fontSize: 18,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  placeBtn: {
    flex: 1,
    maxWidth: 220,
    height: 46,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  placeBtnText: {
    color: COLORS.white,
    fontSize: 14.5,
    fontWeight: '800',
  },
  successWrap: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
    gap: 12,
  },
  successBadge: {
    width: 78,
    height: 78,
    borderRadius: 39,
    backgroundColor: COLORS.emerald,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 4,
  },
  successTitle: {
    fontSize: 22,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  successSub: {
    fontSize: 13.5,
    color: COLORS.inkSecondary,
    textAlign: 'center',
    lineHeight: 20,
    maxWidth: 300,
  },
  successCard: {
    width: '100%',
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 16,
    gap: 8,
    marginVertical: 8,
  },
  successRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  successLabel: {
    fontSize: 12.5,
    color: COLORS.inkMuted,
  },
  successVal: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  successAddr: {
    fontSize: 12.5,
    color: COLORS.inkSecondary,
    lineHeight: 18,
  },
  primaryBtn: {
    width: '100%',
    height: 48,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primaryBtnText: {
    color: COLORS.white,
    fontSize: 14.5,
    fontWeight: '800',
  },
  secondaryBtn: {
    width: '100%',
    height: 46,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  secondaryBtnText: {
    color: COLORS.obsidian,
    fontSize: 14,
    fontWeight: '700',
  },
});
