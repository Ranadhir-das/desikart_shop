import { StatusBar } from 'expo-status-bar';
import React, { useEffect } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  Platform,
  StyleSheet,
  useWindowDimensions,
  View,
} from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { BottomTabBar } from './src/components/BottomTabBar';
import { ToastHost } from './src/components/ToastHost';
import { AppProvider, useApp } from './src/context/AppContext';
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

function AppShell() {
  const { ready, activeTab, setActiveTab, stack, popScreen, updateInfo } = useApp();
  const { width } = useWindowDimensions();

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

  if (!ready) {
    return (
      <View style={styles.boot}>
        <ActivityIndicator size="large" color={COLORS.obsidian} />
      </View>
    );
  }

  const topStack = stack.length > 0 ? stack[stack.length - 1] : null;

  const renderContent = () => {
    if (topStack) {
      switch (topStack.name) {
        case 'product':
          return <ProductDetailScreen productId={topStack.productId} />;
        case 'checkout':
          return (
            <CheckoutScreen
              buyNow={topStack.buyNow}
              initialCoupon={topStack.initialCoupon}
            />
          );
        case 'auth':
          return <AuthScreen initialMode={topStack.mode} />;
        case 'orders':
          return <OrdersScreen />;
        case 'addresses':
          return <AddressesScreen />;
        case 'settings':
          return <SettingsScreen />;
      }
    }

    return (
      <View style={styles.tabHost}>
        <View style={styles.tabBody}>
          {activeTab === 'home' ? <HomeScreen /> : null}
          {activeTab === 'explore' ? <ExploreScreen /> : null}
          {activeTab === 'wishlist' ? <WishlistScreen /> : null}
          {activeTab === 'cart' ? <CartScreen /> : null}
          {activeTab === 'account' ? <AccountScreen /> : null}
        </View>
        <BottomTabBar hasAppUpdate={Boolean(updateInfo?.update_available)} />
      </View>
    );
  };

  return (
    <View style={[styles.outerWrap, isWideWeb && styles.webBackdrop]}>
      <View style={[styles.appFrame, isWideWeb && styles.webPhoneFrame]}>
        <StatusBar style="dark" />
        {renderContent()}
        <ToastHost />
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
  boot: {
    flex: 1,
    backgroundColor: COLORS.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tabHost: {
    flex: 1,
  },
  tabBody: {
    flex: 1,
  },
});
