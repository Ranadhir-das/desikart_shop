import AsyncStorage from '@react-native-async-storage/async-storage';
import * as Haptics from 'expo-haptics';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { Platform } from 'react-native';

import { api, ApiError, DEFAULT_API_BASE_URL } from '../api/client';
import { APP_BUILD_NUMBER, APP_VERSION } from '../config/appInfo';
import type { AppVersionResponse, CartPayload, ProductCardItem, UserData } from '../types/api';

const TOKEN_STORAGE_KEY = 'desikart:auth_token';
const BASE_URL_STORAGE_KEY = 'desikart:api_base_url';
const AUTO_UPDATE_STORAGE_KEY = 'desikart:auto_check_updates';
const HAPTICS_STORAGE_KEY = 'desikart:haptics_enabled';

export interface ToastMessage {
  id: number;
  text: string;
  tone: 'default' | 'success' | 'danger';
}

export interface BuyNowDraft {
  productId: number;
  productName: string;
  imageUrl: string;
  unitPrice: number;
  quantity: number;
  variantId?: number | null;
  variantLabel?: string;
}

export type RootTab = 'home' | 'explore' | 'wishlist' | 'cart' | 'account';

export type StackScreen =
  | { name: 'product'; productId: number }
  | { name: 'checkout'; buyNow?: BuyNowDraft; initialCoupon?: string }
  | { name: 'auth'; mode?: 'login' | 'register' }
  | { name: 'orders' }
  | { name: 'addresses' }
  | { name: 'settings' };

interface AppContextValue {
  ready: boolean;
  baseUrl: string;
  setServerBaseUrl: (url: string) => Promise<void>;
  token: string | null;
  user: UserData | null;
  cart: CartPayload | null;
  cartCount: number;
  wishlistIds: Set<number>;
  wishlistItems: ProductCardItem[];
  toast: ToastMessage | null;
  showToast: (text: string, tone?: 'default' | 'success' | 'danger') => void;
  hapticTap: (kind?: 'light' | 'success' | 'warning') => void;

  // Settings & In-App Updates
  hapticsEnabled: boolean;
  setHapticsEnabled: (enabled: boolean) => Promise<void>;
  autoCheckUpdates: boolean;
  setAutoCheckUpdates: (enabled: boolean) => Promise<void>;
  updateInfo: AppVersionResponse | null;
  checkingUpdate: boolean;
  lastUpdateCheckedAt: string | null;
  checkForUpdates: (silent?: boolean) => Promise<AppVersionResponse | null>;

  // Navigation
  activeTab: RootTab;
  setActiveTab: (tab: RootTab) => void;
  exploreParams: { category?: string; query?: string; sort?: string };
  openExplore: (params?: { category?: string; query?: string; sort?: string }) => void;
  stack: StackScreen[];
  pushScreen: (screen: StackScreen) => void;
  popScreen: () => void;
  resetToTab: (tab: RootTab) => void;

  // Auth & Data Mutations
  loginWithCredentials: (identifier: string, password: string) => Promise<void>;
  registerAccount: (payload: {
    full_name: string;
    email: string;
    username?: string;
    password: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  refreshUserAndBag: () => Promise<void>;
  addToCart: (productId: number, quantity?: number, variantId?: number | null) => Promise<boolean>;
  updateCartQty: (itemId: number, action: 'increment' | 'decrement' | 'remove') => Promise<void>;
  toggleWishlist: (productId: number) => Promise<boolean>;
  moveWishlistItemToCart: (productId: number) => Promise<void>;
  setCartState: (cart: CartPayload | null) => void;
  setUserState: (user: UserData | null) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [baseUrl, setBaseUrl] = useState(DEFAULT_API_BASE_URL);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserData | null>(null);
  const [cart, setCart] = useState<CartPayload | null>(null);
  const [wishlistItems, setWishlistItems] = useState<ProductCardItem[]>([]);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const [hapticsEnabled, setHapticsEnabledState] = useState(true);
  const [autoCheckUpdates, setAutoCheckUpdatesState] = useState(true);
  const [updateInfo, setUpdateInfo] = useState<AppVersionResponse | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [lastUpdateCheckedAt, setLastUpdateCheckedAt] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<RootTab>('home');
  const [exploreParams, setExploreParams] = useState<{
    category?: string;
    query?: string;
    sort?: string;
  }>({});
  const [stack, setStack] = useState<StackScreen[]>([]);

  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const toastSeqRef = useRef(1);

  const hapticTap = useCallback(
    (kind: 'light' | 'success' | 'warning' = 'light') => {
      if (Platform.OS === 'web' || !hapticsEnabled) return;
      try {
        if (kind === 'success') {
          Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
        } else if (kind === 'warning') {
          Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
        } else {
          Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
        }
      } catch {
        // Haptics unavailable on simulator
      }
    },
    [hapticsEnabled]
  );

  const showToast = useCallback(
    (text: string, tone: 'default' | 'success' | 'danger' = 'default') => {
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
      const id = ++toastSeqRef.current;
      setToast({ id, text, tone });
      toastTimerRef.current = setTimeout(() => {
        setToast((cur) => (cur?.id === id ? null : cur));
      }, 2800);
    },
    []
  );

  const refreshUserAndBag = useCallback(async () => {
    if (!token) {
      setUser(null);
      setCart(null);
      setWishlistItems([]);
      return;
    }
    try {
      const [meRes, cartRes, wishRes] = await Promise.all([
        api.getMe(),
        api.getCart(),
        api.getWishlist(),
      ]);
      setUser(meRes.user);
      setCart(cartRes.cart);
      setWishlistItems(wishRes.items);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        api.setToken(null);
        setToken(null);
        setUser(null);
        setCart(null);
        setWishlistItems([]);
        await AsyncStorage.removeItem(TOKEN_STORAGE_KEY);
      }
    }
  }, [token]);

  const checkForUpdates = useCallback(
    async (silent = false): Promise<AppVersionResponse | null> => {
      setCheckingUpdate(true);
      try {
        const platform =
          Platform.OS === 'android' || Platform.OS === 'ios' ? Platform.OS : 'all';
        const res = await api.checkAppVersion(APP_VERSION, APP_BUILD_NUMBER, platform);
        setUpdateInfo(res);
        setLastUpdateCheckedAt(
          new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        );
        if (!silent) {
          if (res.update_available) {
            hapticTap('success');
            showToast(`DesiKart v${res.latest_version} is available!`, 'success');
          } else {
            showToast(`You're up to date (v${APP_VERSION})`, 'success');
          }
        }
        return res;
      } catch (err: any) {
        if (!silent) {
          showToast(err?.message || 'Could not check for updates right now', 'danger');
        }
        return null;
      } finally {
        setCheckingUpdate(false);
      }
    },
    [hapticTap, showToast]
  );

  const setHapticsEnabled = useCallback(async (enabled: boolean) => {
    setHapticsEnabledState(enabled);
    await AsyncStorage.setItem(HAPTICS_STORAGE_KEY, enabled ? '1' : '0');
  }, []);

  const setAutoCheckUpdates = useCallback(async (enabled: boolean) => {
    setAutoCheckUpdatesState(enabled);
    await AsyncStorage.setItem(AUTO_UPDATE_STORAGE_KEY, enabled ? '1' : '0');
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [storedUrl, storedToken, storedAutoUpdate, storedHaptics] = await Promise.all([
          AsyncStorage.getItem(BASE_URL_STORAGE_KEY),
          AsyncStorage.getItem(TOKEN_STORAGE_KEY),
          AsyncStorage.getItem(AUTO_UPDATE_STORAGE_KEY),
          AsyncStorage.getItem(HAPTICS_STORAGE_KEY),
        ]);
        const isLocalWeb =
          Platform.OS === 'web' &&
          typeof window !== 'undefined' &&
          (window.location?.hostname === '127.0.0.1' || window.location?.hostname === 'localhost');
        const resolvedUrl = (isLocalWeb && storedUrl) ? storedUrl : DEFAULT_API_BASE_URL;
        api.setBaseUrl(resolvedUrl);
        setBaseUrl(resolvedUrl);
        if (storedToken) {
          api.setToken(storedToken);
          setToken(storedToken);
        }
        if (storedAutoUpdate !== null) {
          setAutoCheckUpdatesState(storedAutoUpdate !== '0');
        }
        if (storedHaptics !== null) {
          setHapticsEnabledState(storedHaptics !== '0');
        }
      } finally {
        setReady(true);
      }
    })();
  }, []);

  useEffect(() => {
    if (ready && autoCheckUpdates) {
      checkForUpdates(true);
    }
  }, [ready, baseUrl, autoCheckUpdates, checkForUpdates]);

  useEffect(() => {
    if (ready && token) {
      refreshUserAndBag();
    }
  }, [ready, token, baseUrl, refreshUserAndBag]);

  const setServerBaseUrl = useCallback(
    async (url: string) => {
      const clean = (url || DEFAULT_API_BASE_URL).trim().replace(/\/+$/, '');
      api.setBaseUrl(clean);
      setBaseUrl(clean);
      await AsyncStorage.setItem(BASE_URL_STORAGE_KEY, clean);
      showToast(`Connected to ${clean}`, 'success');
    },
    [showToast]
  );

  const pushScreen = useCallback((screen: StackScreen) => {
    setStack((prev) => [...prev, screen]);
  }, []);

  const popScreen = useCallback(() => {
    setStack((prev) => prev.slice(0, -1));
  }, []);

  const resetToTab = useCallback((tab: RootTab) => {
    setStack([]);
    setActiveTab(tab);
  }, []);

  const openExplore = useCallback((params?: { category?: string; query?: string; sort?: string }) => {
    setExploreParams(params || {});
    setStack([]);
    setActiveTab('explore');
  }, []);

  const loginWithCredentials = useCallback(
    async (identifier: string, password: string) => {
      const res = await api.login(identifier, password, `DesiKart ${Platform.OS}`);
      api.setToken(res.token);
      setToken(res.token);
      setUser(res.user);
      await AsyncStorage.setItem(TOKEN_STORAGE_KEY, res.token);
      hapticTap('success');
      showToast(`Welcome back, ${res.user.full_name}!`, 'success');
    },
    [hapticTap, showToast]
  );

  const registerAccount = useCallback(
    async (payload: {
      full_name: string;
      email: string;
      username?: string;
      password: string;
    }) => {
      const res = await api.register({ ...payload, device_name: `DesiKart ${Platform.OS}` });
      api.setToken(res.token);
      setToken(res.token);
      setUser(res.user);
      await AsyncStorage.setItem(TOKEN_STORAGE_KEY, res.token);
      hapticTap('success');
      showToast(`Welcome to DesiKart, ${res.user.full_name}!`, 'success');
    },
    [hapticTap, showToast]
  );

  const logout = useCallback(async () => {
    try {
      if (token) await api.logout();
    } catch {
      // Clear local session even if server unreachable
    }
    api.setToken(null);
    setToken(null);
    setUser(null);
    setCart(null);
    setWishlistItems([]);
    await AsyncStorage.removeItem(TOKEN_STORAGE_KEY);
    showToast('Signed out of DesiKart');
  }, [token, showToast]);

  const addToCart = useCallback(
    async (productId: number, quantity = 1, variantId?: number | null) => {
      if (!token) {
        hapticTap('warning');
        showToast('Sign in to add items to your cart');
        pushScreen({ name: 'auth', mode: 'login' });
        return false;
      }
      try {
        const res = await api.addToCart(productId, quantity, variantId);
        setCart(res.cart);
        hapticTap('success');
        showToast(res.message || 'Added to cart', 'success');
        return true;
      } catch (err: any) {
        hapticTap('warning');
        showToast(err?.message || 'Could not add item to cart', 'danger');
        return false;
      }
    },
    [token, hapticTap, showToast, pushScreen]
  );

  const updateCartQty = useCallback(
    async (itemId: number, action: 'increment' | 'decrement' | 'remove') => {
      try {
        const res = await api.updateCartItem(itemId, action);
        setCart(res.cart);
        hapticTap('light');
        if (action === 'remove') showToast(res.message || 'Item removed');
      } catch (err: any) {
        showToast(err?.message || 'Could not update quantity', 'danger');
      }
    },
    [hapticTap, showToast]
  );

  const toggleWishlist = useCallback(
    async (productId: number) => {
      if (!token) {
        hapticTap('warning');
        showToast('Sign in to save items to your wishlist');
        pushScreen({ name: 'auth', mode: 'login' });
        return false;
      }
      try {
        const res = await api.toggleWishlist(productId);
        hapticTap('light');
        showToast(res.message, res.wishlisted ? 'success' : 'default');
        const wishRes = await api.getWishlist();
        setWishlistItems(wishRes.items);
        return res.wishlisted;
      } catch (err: any) {
        showToast(err?.message || 'Could not update wishlist', 'danger');
        return false;
      }
    },
    [token, hapticTap, showToast, pushScreen]
  );

  const moveWishlistItemToCart = useCallback(
    async (productId: number) => {
      try {
        const res = await api.moveWishlistToCart(productId);
        setCart(res.cart);
        setWishlistItems((prev) => prev.filter((item) => item.id !== productId));
        hapticTap('success');
        showToast(res.message || 'Moved to cart', 'success');
      } catch (err: any) {
        showToast(err?.message || 'Could not move item to cart', 'danger');
      }
    },
    [hapticTap, showToast]
  );

  const wishlistIds = useMemo(() => new Set(wishlistItems.map((i) => i.id)), [wishlistItems]);
  const cartCount = cart?.total_items ?? user?.counts.cart ?? 0;

  const value = useMemo<AppContextValue>(
    () => ({
      ready,
      baseUrl,
      setServerBaseUrl,
      token,
      user,
      cart,
      cartCount,
      wishlistIds,
      wishlistItems,
      toast,
      showToast,
      hapticTap,
      hapticsEnabled,
      setHapticsEnabled,
      autoCheckUpdates,
      setAutoCheckUpdates,
      updateInfo,
      checkingUpdate,
      lastUpdateCheckedAt,
      checkForUpdates,
      activeTab,
      setActiveTab,
      exploreParams,
      openExplore,
      stack,
      pushScreen,
      popScreen,
      resetToTab,
      loginWithCredentials,
      registerAccount,
      logout,
      refreshUserAndBag,
      addToCart,
      updateCartQty,
      toggleWishlist,
      moveWishlistItemToCart,
      setCartState: setCart,
      setUserState: setUser,
    }),
    [
      ready,
      baseUrl,
      setServerBaseUrl,
      token,
      user,
      cart,
      cartCount,
      wishlistIds,
      wishlistItems,
      toast,
      showToast,
      hapticTap,
      hapticsEnabled,
      setHapticsEnabled,
      autoCheckUpdates,
      setAutoCheckUpdates,
      updateInfo,
      checkingUpdate,
      lastUpdateCheckedAt,
      checkForUpdates,
      activeTab,
      exploreParams,
      openExplore,
      stack,
      pushScreen,
      popScreen,
      resetToTab,
      loginWithCredentials,
      registerAccount,
      logout,
      refreshUserAndBag,
      addToCart,
      updateCartQty,
      toggleWishlist,
      moveWishlistItemToCart,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
