import { StatusBar } from 'expo-status-bar';
import React, { useEffect, useRef, useState } from 'react';
import {
  Animated,
  BackHandler,
  Easing,
  Platform,
  StyleSheet,
  useWindowDimensions,
  View,
} from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { AnimatedSplash } from './src/components/AnimatedSplash';
import { BottomTabBar } from './src/components/BottomTabBar';
import { ToastHost } from './src/components/ToastHost';
import { AppProvider, RootTab, StackScreen, useApp } from './src/context/AppContext';
import { AccountScreen } from './src/screens/AccountScreen';
import { AddressesScreen } from './src/screens/AddressesScreen';
import { AuthScreen } from './src/screens/AuthScreen';
import { CartScreen } from './src/screens/CartScreen';
import { CheckoutScreen } from './src/screens/CheckoutScreen';
import { ExploreScreen } from './src/screens/ExploreScreen';
import { HomeScreen } from './src/screens/HomeScreen';
import { OrdersScreen } from './src/screens/OrdersScreen';
import { ProductDetailScreen } from './src/screens/ProductDetailScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { WishlistScreen } from './src/screens/WishlistScreen';
import { COLORS } from './src/theme/tokens';

function renderStackScreen(screen: StackScreen) {
  switch (screen.name) {
    case 'product':
      return <ProductDetailScreen productId={screen.productId} />;
    case 'checkout':
      return (
        <CheckoutScreen
          buyNow={screen.buyNow}
          initialCoupon={screen.initialCoupon}
        />
      );
    case 'auth':
      return <AuthScreen initialMode={screen.mode} />;
    case 'orders':
      return <OrdersScreen />;
    case 'addresses':
      return <AddressesScreen />;
    case 'settings':
      return <SettingsScreen />;
  }
}

function stackScreenKey(screen: StackScreen, depth: number): string {
  if (screen.name === 'product') return `product-${screen.productId}-${depth}`;
  if (screen.name === 'auth') return `auth-${screen.mode || 'login'}-${depth}`;
  return `${screen.name}-${depth}`;
}

function AnimatedStackEnter({ children }: { children: React.ReactNode }) {
  const slideX = useRef(new Animated.Value(38)).current;
  const opacity = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    Animated.parallel([
      Animated.timing(slideX, {
        toValue: 0,
        duration: 210,
        easing: Easing.out(Easing.cubic),
        useNativeDriver: true,
      }),
      Animated.timing(opacity, {
        toValue: 1,
        duration: 180,
        easing: Easing.out(Easing.quad),
        useNativeDriver: true,
      }),
    ]).start();
  }, [slideX, opacity]);

  return (
    <Animated.View
      style={[
        styles.stackOverlay,
        { opacity, transform: [{ translateX: slideX }] },
      ]}
    >
      {children}
    </Animated.View>
  );
}

function AnimatedStackExit({
  screen,
  onComplete,
}: {
  screen: StackScreen;
  onComplete: () => void;
}) {
  const slideX = useRef(new Animated.Value(0)).current;
  const opacity = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    Animated.parallel([
      Animated.timing(slideX, {
        toValue: 52,
        duration: 165,
        easing: Easing.in(Easing.cubic),
        useNativeDriver: true,
      }),
      Animated.timing(opacity, {
        toValue: 0,
        duration: 155,
        easing: Easing.in(Easing.quad),
        useNativeDriver: true,
      }),
    ]).start(() => onComplete());
  }, [slideX, opacity, onComplete]);

  return (
    <Animated.View
      pointerEvents="none"
      style={[
        styles.stackOverlay,
        styles.stackExiting,
        { opacity, transform: [{ translateX: slideX }] },
      ]}
    >
      {renderStackScreen(screen)}
    </Animated.View>
  );
}

function AppShell() {
  const { ready, activeTab, setActiveTab, stack, popScreen, updateInfo } = useApp();
  const { width } = useWindowDimensions();

  const [splashDone, setSplashDone] = useState(false);
  const [visitedTabs, setVisitedTabs] = useState<Record<RootTab, boolean>>({
    home: true,
    explore: false,
    wishlist: false,
    cart: false,
    account: false,
  });

  // Track outgoing stack screen so Back navigation slides out smoothly
  const prevStackRef = useRef<StackScreen[]>(stack);
  const [exiting, setExiting] = useState<{ id: number; screen: StackScreen } | null>(null);
  const exitSeqRef = useRef(1);

  useEffect(() => {
    setVisitedTabs((prev) => (prev[activeTab] ? prev : { ...prev, [activeTab]: true }));
  }, [activeTab]);

  useEffect(() => {
    const prev = prevStackRef.current;
    if (stack.length < prev.length && prev.length > 0) {
      const popped = prev[prev.length - 1];
      setExiting({ id: ++exitSeqRef.current, screen: popped });
    }
    prevStackRef.current = stack;
  }, [stack]);

  useEffect(() => {
    if (Platform.OS !== 'android') return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (stack.length > 0) {
        popScreen();
        return true;
      }
      if (activeTab !== 'home') {
        setActiveTab('home');
        return true;
      }
      return false;
    });
    return () => sub.remove();
  }, [stack.length, popScreen, activeTab, setActiveTab]);

  const isWideWeb = Platform.OS === 'web' && width > 520;
  const topStack = stack.length > 0 ? stack[stack.length - 1] : null;

  return (
    <View style={[styles.outerWrap, isWideWeb && styles.webBackdrop]}>
      <View style={[styles.appFrame, isWideWeb && styles.webPhoneFrame]}>
        <StatusBar style="dark" />

        {/* Root Tabs stay mounted after first visit -> 0ms instant switching & preserved scroll */}
        {ready ? (
          <View style={styles.tabHost}>
            <View style={styles.tabBody}>
              {visitedTabs.home ? (
                <View style={[styles.tabPane, activeTab !== 'home' && styles.tabHidden]}>
                  <HomeScreen />
                </View>
              ) : null}
              {visitedTabs.explore ? (
                <View style={[styles.tabPane, activeTab !== 'explore' && styles.tabHidden]}>
                  <ExploreScreen />
                </View>
              ) : null}
              {visitedTabs.wishlist ? (
                <View style={[styles.tabPane, activeTab !== 'wishlist' && styles.tabHidden]}>
                  <WishlistScreen />
                </View>
              ) : null}
              {visitedTabs.cart ? (
                <View style={[styles.tabPane, activeTab !== 'cart' && styles.tabHidden]}>
                  <CartScreen />
                </View>
              ) : null}
              {visitedTabs.account ? (
                <View style={[styles.tabPane, activeTab !== 'account' && styles.tabHidden]}>
                  <AccountScreen />
                </View>
              ) : null}
            </View>
            {!topStack ? (
              <BottomTabBar hasAppUpdate={Boolean(updateInfo?.update_available)} />
            ) : null}
          </View>
        ) : null}

        {/* Active Stack Screen with smooth GPU slide-in */}
        {ready && topStack ? (
          <AnimatedStackEnter key={stackScreenKey(topStack, stack.length)}>
            {renderStackScreen(topStack)}
          </AnimatedStackEnter>
        ) : null}

        {/* Outgoing Stack Screen with smooth GPU Back slide-out */}
        {exiting ? (
          <AnimatedStackExit
            key={exiting.id}
            screen={exiting.screen}
            onComplete={() =>
              setExiting((cur) => (cur?.id === exiting.id ? null : cur))
            }
          />
        ) : null}

        <ToastHost />

        {!splashDone ? (
          <AnimatedSplash ready={ready} onFinish={() => setSplashDone(true)} />
        ) : null}
      </View>
    </View>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AppProvider>
        <AppShell />
      </AppProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  outerWrap: {
    flex: 1,
    backgroundColor: COLORS.white,
  },
  webBackdrop: {
    backgroundColor: '#EEF0F4',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
  },
  appFrame: {
    flex: 1,
    width: '100%',
    backgroundColor: COLORS.white,
    position: 'relative',
    overflow: 'hidden',
  },
  webPhoneFrame: {
    maxWidth: 430,
    maxHeight: 880,
    borderRadius: 28,
    borderWidth: 1,
    borderColor: '#D9DDE5',
    shadowColor: '#111215',
    shadowOffset: { width: 0, height: 14 },
    shadowOpacity: 0.14,
    shadowRadius: 32,
  },
  tabHost: {
    flex: 1,
  },
  tabBody: {
    flex: 1,
    position: 'relative',
  },
  tabPane: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
  },
  tabHidden: {
    display: 'none',
  },
  stackOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: COLORS.white,
    zIndex: 60,
  },
  stackExiting: {
    zIndex: 65,
  },
});
