import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useRef } from 'react';
import { Animated, Easing, StyleSheet, Text, View } from 'react-native';

import { COLORS, RADIUS } from '../theme/tokens';

interface AnimatedSplashProps {
  ready: boolean;
  onFinish: () => void;
}

export function AnimatedSplash({ ready, onFinish }: AnimatedSplashProps) {
  const containerOpacity = useRef(new Animated.Value(1)).current;
  const containerScale = useRef(new Animated.Value(1)).current;

  const ringScale = useRef(new Animated.Value(0.6)).current;
  const ringOpacity = useRef(new Animated.Value(0.55)).current;

  const badgeScale = useRef(new Animated.Value(0.55)).current;
  const badgeRotate = useRef(new Animated.Value(0)).current;

  const titleOpacity = useRef(new Animated.Value(0)).current;
  const titleY = useRef(new Animated.Value(18)).current;
  const underlineScale = useRef(new Animated.Value(0)).current;

  const tagOpacity = useRef(new Animated.Value(0)).current;
  const barScale = useRef(new Animated.Value(0.05)).current;

  const introFinished = useRef(false);
  const dismissed = useRef(false);
  const readyRef = useRef(ready);
  readyRef.current = ready;

  const dismiss = () => {
    if (dismissed.current) return;
    dismissed.current = true;
    Animated.parallel([
      Animated.timing(containerOpacity, {
        toValue: 0,
        duration: 280,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }),
      Animated.timing(containerScale, {
        toValue: 1.04,
        duration: 280,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }),
    ]).start(() => onFinish());
  };

  useEffect(() => {
    const failsafe = setTimeout(() => {
      introFinished.current = true;
      dismiss();
    }, 2200);

    Animated.parallel([
      // Ambient expanding ring
      Animated.timing(ringScale, {
        toValue: 1.7,
        duration: 1050,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: true,
      }),
      Animated.timing(ringOpacity, {
        toValue: 0,
        duration: 1050,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }),
      // Bag emblem spring entrance
      Animated.spring(badgeScale, {
        toValue: 1,
        tension: 65,
        friction: 7,
        useNativeDriver: true,
      }),
      Animated.spring(badgeRotate, {
        toValue: 1,
        tension: 60,
        friction: 7,
        useNativeDriver: true,
      }),
      // Brand title reveal
      Animated.sequence([
        Animated.delay(140),
        Animated.parallel([
          Animated.timing(titleOpacity, {
            toValue: 1,
            duration: 360,
            easing: Easing.out(Easing.cubic),
            useNativeDriver: true,
          }),
          Animated.timing(titleY, {
            toValue: 0,
            duration: 360,
            easing: Easing.out(Easing.cubic),
            useNativeDriver: true,
          }),
        ]),
      ]),
      // Gold underline sweep
      Animated.sequence([
        Animated.delay(320),
        Animated.timing(underlineScale, {
          toValue: 1,
          duration: 380,
          easing: Easing.out(Easing.cubic),
          useNativeDriver: true,
        }),
      ]),
      // Tagline fade
      Animated.sequence([
        Animated.delay(420),
        Animated.timing(tagOpacity, {
          toValue: 1,
          duration: 340,
          useNativeDriver: true,
        }),
      ]),
      // Bottom sleek loader bar
      Animated.timing(barScale, {
        toValue: 1,
        duration: 1050,
        easing: Easing.inOut(Easing.cubic),
        useNativeDriver: true,
      }),
    ]).start(() => {
      clearTimeout(failsafe);
      introFinished.current = true;
      if (readyRef.current) dismiss();
    });

    return () => clearTimeout(failsafe);
  }, []);

  useEffect(() => {
    if (ready && introFinished.current) {
      dismiss();
    }
  }, [ready]);

  const spin = badgeRotate.interpolate({
    inputRange: [0, 1],
    outputRange: ['-10deg', '0deg'],
  });

  return (
    <Animated.View
      pointerEvents="auto"
      style={[
        styles.overlay,
        { opacity: containerOpacity, transform: [{ scale: containerScale }] },
      ]}
    >
      <View style={styles.center}>
        <View style={styles.emblemWrap}>
          <Animated.View
            style={[
              styles.pulseRing,
              { opacity: ringOpacity, transform: [{ scale: ringScale }] },
            ]}
          />
          <Animated.View
            style={[
              styles.logoBadge,
              { transform: [{ scale: badgeScale }, { rotate: spin }] },
            ]}
          >
            <Ionicons name="bag-handle" size={40} color={COLORS.gold} />
          </Animated.View>
        </View>

        <Animated.View
          style={[
            styles.wordmarkWrap,
            { opacity: titleOpacity, transform: [{ translateY: titleY }] },
          ]}
        >
          <View style={styles.wordmarkRow}>
            <Text style={styles.desiText}>DESI</Text>
            <Text style={styles.kartText}>KART</Text>
          </View>
          <Animated.View
            style={[
              styles.goldUnderline,
              { transform: [{ scaleX: underlineScale }] },
            ]}
          />
        </Animated.View>

        <Animated.Text style={[styles.tagline, { opacity: tagOpacity }]}>
          Everyday Deals Across India
        </Animated.Text>
      </View>

      <View style={styles.footer}>
        <View style={styles.progressTrack}>
          <Animated.View
            style={[styles.progressFill, { transform: [{ scaleX: barScale }] }]}
          />
        </View>
      </View>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  overlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: COLORS.white,
    zIndex: 200,
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 48,
  },
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 14,
  },
  emblemWrap: {
    width: 112,
    height: 112,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pulseRing: {
    position: 'absolute',
    width: 96,
    height: 96,
    borderRadius: 48,
    backgroundColor: COLORS.goldSoft,
    borderWidth: 2,
    borderColor: COLORS.gold,
  },
  logoBadge: {
    width: 82,
    height: 82,
    borderRadius: 24,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#111215',
    shadowOffset: { width: 0, height: 10 },
    shadowOpacity: 0.18,
    shadowRadius: 20,
    elevation: 8,
  },
  wordmarkWrap: {
    alignItems: 'center',
    gap: 5,
  },
  wordmarkRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
  },
  desiText: {
    fontSize: 30,
    fontWeight: '900',
    color: COLORS.obsidian,
    letterSpacing: 1,
  },
  kartText: {
    fontSize: 30,
    fontWeight: '900',
    color: COLORS.cobalt,
    letterSpacing: 1,
  },
  goldUnderline: {
    width: 68,
    height: 4,
    borderRadius: 2,
    backgroundColor: COLORS.gold,
  },
  tagline: {
    fontSize: 13,
    fontWeight: '600',
    color: COLORS.inkMuted,
    letterSpacing: 0.3,
  },
  footer: {
    width: '100%',
    alignItems: 'center',
    paddingBottom: 14,
  },
  progressTrack: {
    width: 136,
    height: 4,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.surfaceMuted,
    overflow: 'hidden',
  },
  progressFill: {
    width: '100%',
    height: '100%',
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.gold,
  },
});
