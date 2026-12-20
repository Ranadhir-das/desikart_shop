import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useRef } from 'react';
import { Animated, StyleSheet, Text } from 'react-native';

import { useApp } from '../context/AppContext';
import { COLORS, RADIUS, SHADOWS } from '../theme/tokens';

export function ToastHost() {
  const { toast } = useApp();
  const translateY = useRef(new Animated.Value(28)).current;
  const opacity = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    if (toast) {
      translateY.setValue(24);
      opacity.setValue(0);
      Animated.parallel([
        Animated.spring(translateY, { toValue: 0, useNativeDriver: true, speed: 24 }),
        Animated.timing(opacity, { toValue: 1, duration: 180, useNativeDriver: true }),
      ]).start();
    }
  }, [toast, translateY, opacity]);

  if (!toast) return null;

  const bg =
    toast.tone === 'success'
      ? COLORS.emerald
      : toast.tone === 'danger'
        ? COLORS.danger
        : COLORS.obsidian;

  const iconName =
    toast.tone === 'success'
      ? 'checkmark-circle'
      : toast.tone === 'danger'
        ? 'alert-circle'
        : 'sparkles';

  return (
    <Animated.View
      pointerEvents="none"
      style={[styles.pill, { backgroundColor: bg, opacity, transform: [{ translateY }] }, SHADOWS.floating]}
    >
      <Ionicons name={iconName} size={16} color={COLORS.white} />
      <Text style={styles.text} numberOfLines={2}>
        {toast.text}
      </Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  pill: {
    position: 'absolute',
    bottom: 92,
    left: 16,
    right: 16,
    paddingHorizontal: 14,
    paddingVertical: 11,
    borderRadius: RADIUS.md,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 9,
    zIndex: 99,
  },
  text: {
    flex: 1,
    color: COLORS.white,
    fontSize: 13,
    fontWeight: '600',
  },
});
