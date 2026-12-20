import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { COLORS, formatINR, RADIUS } from '../theme/tokens';
import type { OrderData } from '../types/api';

type OrderFilter = 'all' | 'active' | 'delivered' | 'cancelled';

const STEPS = ['Ordered', 'Packed', 'Shipped', 'Delivered'];

export function OrdersScreen() {
  const insets = useSafeAreaInsets();
  const { popScreen, pushScreen, openExplore, showToast, hapticTap, refreshUserAndBag } = useApp();

  const [orders, setOrders] = useState<OrderData[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [filter, setFilter] = useState<OrderFilter>('all');
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [confirmCancelId, setConfirmCancelId] = useState<number | null>(null);

  const loadOrders = useCallback(async () => {
    try {
      const res = await api.getOrders();
      setOrders(res.orders);
    } catch (err: any) {
      showToast(err?.message || 'Could not load orders', 'danger');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const onRefresh = async () => {
    setRefreshing(true);
    await loadOrders();
    setRefreshing(false);
  };

  const counts = useMemo(() => {
    let active = 0;
    let delivered = 0;
    let cancelled = 0;
    for (const o of orders) {
      if (o.status === 'Delivered') delivered++;
      else if (o.status === 'Cancelled') cancelled++;
      else active++;
    }
    return { all: orders.length, active, delivered, cancelled };
  }, [orders]);

  const filteredOrders = useMemo(() => {
    if (filter === 'all') return orders;
    if (filter === 'delivered') return orders.filter((o) => o.status === 'Delivered');
    if (filter === 'cancelled') return orders.filter((o) => o.status === 'Cancelled');
    return orders.filter((o) => o.status !== 'Delivered' && o.status !== 'Cancelled');
  }, [orders, filter]);

  const handleCancelOrder = async (orderId: number) => {
    setCancellingId(orderId);
    try {
      const res = await api.cancelOrder(orderId);
      setOrders((prev) => prev.map((o) => (o.id === orderId ? res.order : o)));
      setConfirmCancelId(null);
      hapticTap('warning');
      showToast(res.message || `Order #${orderId} cancelled`);
      refreshUserAndBag();
    } catch (err: any) {
      showToast(err?.message || 'Unable to cancel order', 'danger');
    } finally {
      setCancellingId(null);
    }
  };

  const statusTone = (status: OrderData['status']) => {
    switch (status) {
      case 'Delivered':
        return { bg: COLORS.emeraldSoft, fg: COLORS.emerald };
      case 'Cancelled':
        return { bg: COLORS.dangerSoft, fg: COLORS.danger };
      case 'Shipped':
      case 'Packed':
        return { bg: COLORS.cobaltSoft, fg: COLORS.cobalt };
      default:
        return { bg: COLORS.warningSoft, fg: COLORS.warning };
    }
  };

  return (
    <View style={[styles.container, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Pressable onPress={popScreen} hitSlop={10} style={styles.backBtn}>
          <Ionicons name="arrow-back" size={22} color={COLORS.obsidian} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={styles.headerTitle}>My Orders</Text>
          <Text style={styles.headerSub}>Track deliveries, cancel pending, or rate items</Text>
        </View>
      </View>

      {/* Filter Pills */}
      <View style={styles.filterWrap}>
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.filterRow}
        >
          {(
            [
              { key: 'all', label: `All (${counts.all})` },
              { key: 'active', label: `Active (${counts.active})` },
              { key: 'delivered', label: `Delivered (${counts.delivered})` },
              { key: 'cancelled', label: `Cancelled (${counts.cancelled})` },
            ] as const
          ).map((f) => {
            const active = filter === f.key;
            return (
              <Pressable
                key={f.key}
                onPress={() => {
                  hapticTap('light');
                  setFilter(f.key);
                }}
                style={[styles.filterPill, active && styles.filterPillActive]}
              >
                <Text style={[styles.filterText, active && styles.filterTextActive]}>
                  {f.label}
                </Text>
              </Pressable>
            );
          })}
        </ScrollView>
      </View>

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color={COLORS.obsidian} />
        </View>
      ) : filteredOrders.length === 0 ? (
        <ScrollView
          contentContainerStyle={styles.center}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          <View style={styles.emptyCircle}>
            <Ionicons name="cube-outline" size={34} color={COLORS.obsidian} />
          </View>
          <Text style={styles.emptyTitle}>No orders found</Text>
          <Text style={styles.emptySub}>
            {filter === 'all'
              ? 'Orders you place on DesiKart will appear here with live status tracking.'
              : `You have no ${filter} orders right now.`}
          </Text>
          {filter === 'all' ? (
            <Pressable onPress={() => openExplore({})} style={styles.shopBtn}>
              <Text style={styles.shopBtnText}>Start Shopping</Text>
            </Pressable>
          ) : null}
        </ScrollView>
      ) : (
        <ScrollView
          style={styles.scroll}
          contentContainerStyle={styles.scrollContent}
          showsVerticalScrollIndicator={false}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
        >
          {filteredOrders.map((order) => {
            const tone = statusTone(order.status);
            const isCancelling = cancellingId === order.id;
            const awaitingConfirm = confirmCancelId === order.id;

            return (
              <View key={order.id} style={styles.card}>
                <View style={styles.cardTop}>
                  <View>
                    <Text style={styles.orderId}>Order #{order.id}</Text>
                    <Text style={styles.orderDate}>{order.created_at}</Text>
                  </View>
                  <View style={[styles.statusBadge, { backgroundColor: tone.bg }]}>
                    <Text style={[styles.statusText, { color: tone.fg }]}>{order.status}</Text>
                  </View>
                </View>

                {/* 4-Step Delivery Progress */}
                {order.status !== 'Cancelled' ? (
                  <View style={styles.stepperWrap}>
                    {STEPS.map((label, idx) => {
                      const reached = idx <= order.step_index;
                      const isLast = idx === STEPS.length - 1;
                      return (
                        <View key={label} style={styles.stepCol}>
                          <View style={styles.stepLineRow}>
                            <View
                              style={[
                                styles.stepDot,
                                reached && styles.stepDotDone,
                                idx === order.step_index && styles.stepDotCurrent,
                              ]}
                            >
                              {reached ? (
                                <Ionicons name="checkmark" size={10} color={COLORS.white} />
                              ) : null}
                            </View>
                            {!isLast ? (
                              <View
                                style={[
                                  styles.stepConnector,
                                  idx < order.step_index && styles.stepConnectorDone,
                                ]}
                              />
                            ) : null}
                          </View>
                          <Text style={[styles.stepLabel, reached && styles.stepLabelDone]}>
                            {label}
                          </Text>
                        </View>
                      );
                    })}
                  </View>
                ) : null}

                {/* Order Line Items */}
                <View style={styles.itemsList}>
                  {order.items.map((item) => (
                    <Pressable
                      key={item.id}
                      onPress={() => {
                        if (item.product_id) {
                          pushScreen({ name: 'product', productId: item.product_id });
                        }
                      }}
                      style={styles.itemRow}
                    >
                      <View style={styles.thumbFrame}>
                        {item.image_url ? (
                          <Image
                            source={{ uri: item.image_url }}
                            style={styles.thumb}
                            resizeMode="contain"
                          />
                        ) : (
                          <Ionicons name="cube-outline" size={20} color={COLORS.borderStrong} />
                        )}
                      </View>
                      <View style={{ flex: 1, minWidth: 0 }}>
                        <Text style={styles.itemName} numberOfLines={2}>
                          {item.name}
                        </Text>
                        <Text style={styles.itemMeta}>
                          Qty {item.quantity} × {formatINR(item.price)}
                          {item.variant_label ? ` • ${item.variant_label}` : ''}
                        </Text>
                      </View>
                      {order.can_review && item.product_id ? (
                        <Pressable
                          onPress={() =>
                            pushScreen({ name: 'product', productId: item.product_id! })
                          }
                          style={styles.ratePill}
                        >
                          <Ionicons name="star" size={11} color={COLORS.goldInk} />
                          <Text style={styles.rateText}>Rate</Text>
                        </Pressable>
                      ) : (
                        <Text style={styles.itemSub}>{formatINR(item.subtotal)}</Text>
                      )}
                    </Pressable>
                  ))}
                </View>

                {/* Destination & Total */}
                <View style={styles.metaFoot}>
                  <View style={styles.addrRow}>
                    <Ionicons name="location-outline" size={14} color={COLORS.inkMuted} />
                    <Text style={styles.addrText} numberOfLines={1}>
                      {order.city} — {order.pincode}
                    </Text>
                  </View>
                  <Text style={styles.orderTotal}>{formatINR(order.total_amount)}</Text>
                </View>

                {order.can_cancel ? (
                  <View style={styles.cancelRow}>
                    {awaitingConfirm ? (
                      <>
                        <Text style={styles.confirmPrompt}>Cancel this order?</Text>
                        <View style={styles.confirmActions}>
                          <Pressable
                            onPress={() => setConfirmCancelId(null)}
                            style={styles.keepBtn}
                          >
                            <Text style={styles.keepBtnText}>Keep</Text>
                          </Pressable>
                          <Pressable
                            onPress={() => handleCancelOrder(order.id)}
                            disabled={isCancelling}
                            style={styles.confirmCancelBtn}
                          >
                            {isCancelling ? (
                              <ActivityIndicator size="small" color={COLORS.white} />
                            ) : (
                              <Text style={styles.confirmCancelText}>Yes, Cancel</Text>
                            )}
                          </Pressable>
                        </View>
                      </>
                    ) : (
                      <Pressable
                        onPress={() => {
                          hapticTap('light');
                          setConfirmCancelId(order.id);
                        }}
                        style={styles.cancelBtn}
                      >
                        <Ionicons name="close-circle-outline" size={15} color={COLORS.danger} />
                        <Text style={styles.cancelBtnText}>Cancel Order</Text>
                      </Pressable>
                    )}
                  </View>
                ) : null}
              </View>
            );
          })}
          <View style={{ height: 24 }} />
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
    fontSize: 17.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  headerSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
  },
  filterWrap: {
    backgroundColor: COLORS.white,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  filterRow: {
    paddingHorizontal: 14,
    paddingVertical: 10,
    gap: 8,
  },
  filterPill: {
    paddingHorizontal: 13,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  filterPillActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  filterText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  filterTextActive: {
    color: COLORS.white,
  },
  center: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 28,
    gap: 10,
  },
  emptyCircle: {
    width: 72,
    height: 72,
    borderRadius: 36,
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  emptyTitle: {
    fontSize: 17,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  emptySub: {
    fontSize: 13,
    color: COLORS.inkMuted,
    textAlign: 'center',
    maxWidth: 270,
    lineHeight: 19,
  },
  shopBtn: {
    marginTop: 6,
    backgroundColor: COLORS.obsidian,
    paddingHorizontal: 22,
    paddingVertical: 12,
    borderRadius: RADIUS.md,
  },
  shopBtnText: {
    color: COLORS.white,
    fontSize: 13.5,
    fontWeight: '800',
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
    gap: 12,
  },
  cardTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
  },
  orderId: {
    fontSize: 15,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  orderDate: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 2,
  },
  statusBadge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  statusText: {
    fontSize: 11.5,
    fontWeight: '800',
  },
  stepperWrap: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    paddingVertical: 4,
  },
  stepCol: {
    flex: 1,
    gap: 5,
  },
  stepLineRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  stepDot: {
    width: 18,
    height: 18,
    borderRadius: 9,
    backgroundColor: COLORS.surfaceMuted,
    borderWidth: 1.5,
    borderColor: COLORS.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepDotDone: {
    backgroundColor: COLORS.emerald,
    borderColor: COLORS.emerald,
  },
  stepDotCurrent: {
    backgroundColor: COLORS.cobalt,
    borderColor: COLORS.cobalt,
  },
  stepConnector: {
    flex: 1,
    height: 2,
    backgroundColor: COLORS.border,
  },
  stepConnectorDone: {
    backgroundColor: COLORS.emerald,
  },
  stepLabel: {
    fontSize: 10.5,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  stepLabelDone: {
    color: COLORS.obsidian,
    fontWeight: '700',
  },
  itemsList: {
    gap: 10,
    borderTopWidth: 1,
    borderTopColor: COLORS.surfaceMuted,
    paddingTop: 10,
  },
  itemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  thumbFrame: {
    width: 48,
    height: 48,
    borderRadius: 8,
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  thumb: {
    width: '100%',
    height: '100%',
  },
  itemName: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  itemMeta: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
    marginTop: 2,
  },
  itemSub: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  ratePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.goldSoft,
    borderWidth: 1,
    borderColor: '#FDE68A',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: RADIUS.pill,
  },
  rateText: {
    fontSize: 11.5,
    fontWeight: '800',
    color: COLORS.goldInk,
  },
  metaFoot: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: COLORS.surfaceMuted,
    paddingTop: 10,
  },
  addrRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    flex: 1,
  },
  addrText: {
    fontSize: 12,
    color: COLORS.inkSecondary,
    flex: 1,
  },
  orderTotal: {
    fontSize: 15.5,
    fontWeight: '900',
    color: COLORS.obsidian,
  },
  cancelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: COLORS.surfaceMuted,
    paddingTop: 10,
  },
  cancelBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingVertical: 4,
  },
  cancelBtnText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.danger,
  },
  confirmPrompt: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  confirmActions: {
    flexDirection: 'row',
    gap: 8,
  },
  keepBtn: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.surfaceMuted,
  },
  keepBtnText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.obsidian,
  },
  confirmCancelBtn: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.danger,
  },
  confirmCancelText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.white,
  },
});
