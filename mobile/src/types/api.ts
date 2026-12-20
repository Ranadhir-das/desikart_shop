export interface CategoryItem {
  id: number;
  name: string;
  slug: string;
  product_count: number;
  image_url: string;
}

export interface ProductCardItem {
  id: number;
  name: string;
  slug: string;
  category: {
    id: number | null;
    name: string;
    slug: string;
  };
  price: number;
  discount_price: number | null;
  effective_price: number;
  discount_percentage: number;
  stock: number;
  is_in_stock: boolean;
  has_variants: boolean;
  rating: number;
  review_count: number;
  image_url: string;
  secondary_image_url: string;
  wishlisted: boolean;
  rec_reason: string;
}

export interface ProductVariantItem {
  id: number;
  size: string;
  color: string;
  label: string;
  sku: string;
  price: number;
  stock: number;
  in_stock: boolean;
}

export interface ProductReviewItem {
  id: number;
  author: string;
  stars: number;
  review_text: string;
  created_at: string;
  image_url: string;
}

export interface ProductDetailData extends ProductCardItem {
  description: string;
  gallery: { url: string; alt: string; is_primary: boolean }[];
  variants: ProductVariantItem[];
  can_review: boolean;
  rating_breakdown: { star: number; count: number; pct: number }[];
  reviews: ProductReviewItem[];
}

export interface ProductDetailResponse {
  ok: true;
  product: ProductDetailData;
  frequently_bought: ProductCardItem[];
  pair_with: ProductCardItem[];
  similar: ProductCardItem[];
  more_products?: ProductCardItem[];
}

export interface HeroBannerItem {
  id: string;
  kicker: string;
  title: string;
  offer: string;
  category_slug: string;
  bg_start: string;
  bg_end: string;
  product_id: number | null;
  product_name: string;
  product_price: number | null;
  product_image_url: string;
}

export interface UserProfileData {
  phone_number: string;
  shipping_address: string;
  city: string;
  state: string;
  zip_code: string;
  location_label: string;
  location_summary: string;
  delivery_estimate: string;
  latitude: number | null;
  longitude: number | null;
}

export interface UserData {
  id: number;
  username: string;
  email: string;
  full_name: string;
  first_name: string;
  last_name: string;
  is_staff: boolean;
  profile: UserProfileData;
  counts: {
    cart: number;
    orders: number;
    addresses: number;
    wishlist: number;
    reviews: number;
  };
}

export interface HomePayload {
  ok: true;
  hero_banners: HeroBannerItem[];
  categories: CategoryItem[];
  deals: ProductCardItem[];
  recommended: ProductCardItem[];
  budget: {
    summary_label: string;
    has_personal_budget: boolean;
    overall_budget: number | null;
    items: ProductCardItem[];
  };
  recently_viewed: ProductCardItem[];
  trending: ProductCardItem[];
  user: UserData | null;
}

export interface CartLineItem {
  id: number;
  product_id: number;
  variant_id: number | null;
  variant_label: string;
  name: string;
  category: string;
  image_url: string;
  unit_price: number;
  mrp: number;
  discount_percentage: number;
  quantity: number;
  available_stock: number;
  subtotal: number;
  stock_issue: boolean;
}

export interface CartPayload {
  total_items: number;
  subtotal: number;
  mrp_total: number;
  product_savings: number;
  has_stock_issues: boolean;
  items: CartLineItem[];
  available_coupons: {
    code: string;
    description: string;
    min_order_amount: number;
    eligible: boolean;
  }[];
  next_coupon: {
    code: string;
    label: string;
    gap: number;
  } | null;
  recommendations: ProductCardItem[];
}

export interface OrderItemSummary {
  id: number;
  product_id: number | null;
  name: string;
  variant_label: string;
  quantity: number;
  price: number;
  subtotal: number;
  image_url: string;
}

export interface OrderData {
  id: number;
  status: 'Pending' | 'Packed' | 'Shipped' | 'Delivered' | 'Cancelled';
  step_index: number;
  can_cancel: boolean;
  can_review: boolean;
  full_name: string;
  phone_number: string;
  shipping_address: string;
  city: string;
  pincode: string;
  coupon_code: string;
  discount_amount: number;
  total_amount: number;
  created_at: string;
  items: OrderItemSummary[];
}

export interface SavedAddressData {
  id: number;
  label: 'Home' | 'Work' | 'Other';
  full_name: string;
  phone_number: string;
  alternate_phone: string;
  shipping_address: string;
  city: string;
  state: string;
  zip_code: string;
  latitude: number | null;
  longitude: number | null;
  is_default: boolean;
}

export interface LocationLookupData {
  pincode?: string;
  city?: string;
  state?: string;
  area?: string;
  locality?: string;
  street_address?: string;
  location_label?: string;
  delivery_estimate?: string;
  latitude?: number | string;
  longitude?: number | string;
}

export interface AppVersionResponse {
  ok: true;
  current_version: string;
  latest_version: string;
  build_number: number;
  update_available: boolean;
  is_mandatory: boolean;
  release_notes: string;
  download_url: string;
  apk_download_url: string;
  ios_install_url: string;
  ota_channel: string;
  released_at: string;
}
