import type {
  AppVersionResponse,
  CartPayload,
  HomePayload,
  LocationLookupData,
  OrderData,
  ProductCardItem,
  ProductDetailResponse,
  SavedAddressData,
  UserData,
} from '../types/api';

export const DEFAULT_API_BASE_URL = 'https://desikart2.pythonanywhere.com';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status = 500, code = 'error') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export class DesiKartApiClient {
  private baseUrl: string = DEFAULT_API_BASE_URL;
  private token: string | null = null;

  setBaseUrl(url: string) {
    this.baseUrl = (url || DEFAULT_API_BASE_URL).trim().replace(/\/+$/, '');
  }

  getBaseUrl(): string {
    return this.baseUrl;
  }

  setToken(token: string | null) {
    this.token = token;
  }

  private async request<T>(
    path: string,
    options: { method?: string; body?: Record<string, unknown> } = {}
  ): Promise<T> {
    const method = options.method || 'GET';
    const headers: Record<string, string> = {
      Accept: 'application/json',
    };
    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }
    if (options.body) {
      headers['Content-Type'] = 'application/json';
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 15000);

    try {
      const res = await fetch(`${this.baseUrl}${path}`, {
        method,
        headers,
        body: options.body ? JSON.stringify(options.body) : undefined,
        signal: controller.signal,
      });

      const text = await res.text();
      let data: any = null;
      try {
        data = text ? JSON.parse(text) : {};
      } catch {
        throw new ApiError(
          res.ok
            ? 'Unexpected response from server.'
            : `Server returned HTTP ${res.status}. Pull latest backend changes on PythonAnywhere if /api/v1/ is missing.`,
          res.status,
          'invalid_json'
        );
      }

      if (!res.ok || data?.ok === false) {
        throw new ApiError(
          data?.error || data?.message || `Request failed (${res.status})`,
          res.status,
          data?.code || 'request_failed'
        );
      }
      return data as T;
    } catch (err: any) {
      if (err instanceof ApiError) throw err;
      if (err?.name === 'AbortError') {
        throw new ApiError('Request timed out. Check your internet connection.', 408, 'timeout');
      }
      throw new ApiError(
        'Could not reach DesiKart server. Check your internet connection or API server URL.',
        0,
        'network_error'
      );
    } finally {
      clearTimeout(timeoutId);
    }
  }

  // Auth
  login(username: string, password: string, deviceName = 'DesiKart Mobile') {
    return this.request<{ ok: true; token: string; user: UserData }>('/api/v1/auth/login/', {
      method: 'POST',
      body: { username, password, device_name: deviceName },
    });
  }

  register(payload: {
    full_name: string;
    email: string;
    username?: string;
    password: string;
    device_name?: string;
  }) {
    return this.request<{ ok: true; token: string; user: UserData }>('/api/v1/auth/register/', {
      method: 'POST',
      body: payload,
    });
  }

  logout() {
    return this.request<{ ok: true; message: string }>('/api/v1/auth/logout/', {
      method: 'POST',
    });
  }

  getMe() {
    return this.request<{ ok: true; user: UserData }>('/api/v1/auth/me/');
  }

  updateProfile(payload: { full_name?: string; phone_number?: string }) {
    return this.request<{ ok: true; user: UserData }>('/api/v1/auth/me/', {
      method: 'PATCH',
      body: payload,
    });
  }

  // Storefront & AI
  getHome() {
    return this.request<HomePayload>('/api/v1/home/');
  }

  getProducts(params: {
    q?: string;
    category?: string;
    sort?: string;
    in_stock?: boolean;
    min_price?: string;
    max_price?: string;
    page?: number;
  }) {
    const sp = new URLSearchParams();
    if (params.q) sp.set('q', params.q);
    if (params.category) sp.set('category', params.category);
    if (params.sort) sp.set('sort', params.sort);
    if (params.in_stock) sp.set('in_stock', '1');
    if (params.min_price) sp.set('min_price', params.min_price);
    if (params.max_price) sp.set('max_price', params.max_price);
    if (params.page) sp.set('page', String(params.page));
    const qs = sp.toString();
    return this.request<{
      ok: true;
      total: number;
      page: number;
      num_pages: number;
      has_next: boolean;
      items: ProductCardItem[];
    }>(`/api/v1/products/${qs ? `?${qs}` : ''}`);
  }

  getProductDetail(productId: number) {
    return this.request<ProductDetailResponse>(`/api/v1/products/${productId}/`);
  }

  submitReview(productId: number, stars: number, reviewText: string) {
    return this.request<{ ok: true; message: string }>(`/api/v1/products/${productId}/reviews/`, {
      method: 'POST',
      body: { stars, review_text: reviewText },
    });
  }

  getBudgetRecommendations(params: {
    max_budget?: string;
    min_budget?: string;
    category?: string;
    limit?: number;
  }) {
    const sp = new URLSearchParams();
    if (params.max_budget) sp.set('max_budget', params.max_budget);
    if (params.min_budget) sp.set('min_budget', params.min_budget);
    if (params.category) sp.set('category', params.category);
    sp.set('limit', String(params.limit || 6));
    return this.request<{
      ok: true;
      summary_label: string;
      has_personal_budget: boolean;
      detected_budget: number | null;
      items: ProductCardItem[];
    }>(`/api/v1/recommendations/budget/?${sp.toString()}`);
  }

  // Cart, Coupons & Checkout
  getCart() {
    return this.request<{ ok: true; cart: CartPayload }>('/api/v1/cart/');
  }

  addToCart(productId: number, quantity = 1, variantId?: number | null) {
    return this.request<{ ok: true; message: string; cart: CartPayload }>('/api/v1/cart/items/', {
      method: 'POST',
      body: { product_id: productId, quantity, variant_id: variantId ?? null },
    });
  }

  updateCartItem(itemId: number, action: 'increment' | 'decrement' | 'remove') {
    return this.request<{ ok: true; message: string; cart: CartPayload }>(
      `/api/v1/cart/items/${itemId}/`,
      { method: 'PATCH', body: { action } }
    );
  }

  validateCoupon(code: string, subtotal?: number) {
    return this.request<{
      ok: true;
      message: string;
      coupon: { code: string; description: string; discount_amount: number; final_total: number };
    }>('/api/v1/coupons/validate/', {
      method: 'POST',
      body: { code, subtotal },
    });
  }

  checkout(payload: {
    full_name: string;
    phone_number: string;
    shipping_address: string;
    city: string;
    pincode: string;
    coupon_code?: string;
    buy_now_product_id?: number;
    quantity?: number;
    variant_id?: number | null;
  }) {
    return this.request<{ ok: true; message: string; order: OrderData }>('/api/v1/checkout/', {
      method: 'POST',
      body: payload,
    });
  }

  // Wishlist
  getWishlist() {
    return this.request<{ ok: true; count: number; items: ProductCardItem[] }>('/api/v1/wishlist/');
  }

  toggleWishlist(productId: number) {
    return this.request<{
      ok: true;
      wishlisted: boolean;
      wishlist_count: number;
      message: string;
    }>(`/api/v1/wishlist/toggle/${productId}/`, { method: 'POST' });
  }

  moveWishlistToCart(productId: number) {
    return this.request<{ ok: true; message: string; cart: CartPayload }>(
      `/api/v1/wishlist/move-to-cart/${productId}/`,
      { method: 'POST' }
    );
  }

  // Orders
  getOrders() {
    return this.request<{ ok: true; count: number; orders: OrderData[] }>('/api/v1/orders/');
  }

  cancelOrder(orderId: number) {
    return this.request<{ ok: true; message: string; order: OrderData }>(
      `/api/v1/orders/${orderId}/cancel/`,
      { method: 'POST' }
    );
  }

  // Addresses & Location
  getAddresses() {
    return this.request<{ ok: true; addresses: SavedAddressData[] }>('/api/v1/addresses/');
  }

  addAddress(payload: {
    label: 'Home' | 'Work' | 'Other';
    full_name: string;
    phone_number: string;
    shipping_address: string;
    city: string;
    state?: string;
    zip_code: string;
    latitude?: number | null;
    longitude?: number | null;
    is_default?: boolean;
  }) {
    return this.request<{
      ok: true;
      message: string;
      address: SavedAddressData;
      addresses: SavedAddressData[];
    }>('/api/v1/addresses/', { method: 'POST', body: payload });
  }

  setDefaultAddress(addressId: number) {
    return this.request<{ ok: true; message: string; addresses: SavedAddressData[] }>(
      `/api/v1/addresses/${addressId}/`,
      { method: 'PATCH' }
    );
  }

  deleteAddress(addressId: number) {
    return this.request<{ ok: true; message: string; addresses: SavedAddressData[] }>(
      `/api/v1/addresses/${addressId}/`,
      { method: 'DELETE' }
    );
  }

  lookupPincode(pincode: string) {
    return this.request<{ ok: true; location: LocationLookupData }>(
      `/api/v1/location/pincode/${encodeURIComponent(pincode)}/`
    );
  }

  reverseGeocode(lat: number, lon: number) {
    return this.request<{ ok: true; location: LocationLookupData }>(
      `/api/v1/location/reverse-geocode/?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`
    );
  }

  saveLocation(payload: {
    city?: string;
    state?: string;
    zip_code?: string;
    location_label?: string;
    latitude?: number | null;
    longitude?: number | null;
  }) {
    return this.request<{ ok: true; message: string; user: UserData }>('/api/v1/location/save/', {
      method: 'POST',
      body: payload,
    });
  }

  checkAppVersion(currentVersion: string, buildNumber: number, platform: string) {
    const sp = new URLSearchParams({
      current_version: currentVersion,
      build_number: String(buildNumber),
      platform,
    });
    return this.request<AppVersionResponse>(`/api/v1/app/version/?${sp.toString()}`);
  }
}

export const api = new DesiKartApiClient();
