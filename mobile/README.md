# DesiKart Mobile App (Expo / React Native)

Cross-platform **Android**, **iOS**, and **Web** shopper app for DesiKart powered by the Django `/api/v1/` REST API (`https://desikart2.pythonanywhere.com`).

## Features
- **Interactive Storefront**: Swipeable hero promo banners, circular category strip, Today's Deals, AI Smart Budget Finder (preset caps + custom `₹` input), Personalized Recommendations, and Recently Viewed.
- **Explore & Live Search**: Debounced catalog search, department chips, In-Stock filter, sort bar, and infinite Load More pagination.
- **Product Detail**: Multi-image swipe gallery with counter, Size/Color variant chips, quantity stepper, live India Post pincode delivery check, ratings breakdown + Write Review modal, Pair-With & Similar carousels, and sticky **Add to Cart / Buy Now** actions.
- **Cart & Atomic Checkout**: Live quantity steppers, coupon unlock progress nudge, tappable promo codes, saved-address 1-tap fill, pincode auto-fill, Cash/UPI on Delivery, and Order Confirmation screen.
- **Account Hub**: Order history with 4-step live delivery progress & 1-tap cancellation, Saved Addresses with native **GPS location detection** (`expo-location`), Wishlist with 1-tap Move to Cart, and **Settings & App Updates** for direct APK releases.

## Quick Start

```bash
cd mobile
npm install
npx expo start
```

- **Phone (Android & iOS)**: Install **Expo Go** from Google Play / App Store and scan the QR code printed in your terminal.
- **Browser Preview**: Press `w` in the Expo CLI (or run `npx expo start --web`).
- **Build Signed Android APK**: Run `./scripts/build-release-apk.sh` (outputs to `mobile/releases/Desikart-v<version>.apk`).
