import { Ionicons } from '@expo/vector-icons';
import * as Location from 'expo-location';
import React, { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { api } from '../api/client';
import { useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';
import type { SavedAddressData } from '../types/api';

const LABELS: ('Home' | 'Work' | 'Other')[] = ['Home', 'Work', 'Other'];

export function AddressesScreen() {
  const insets = useSafeAreaInsets();
  const { user, setUserState, popScreen, showToast, hapticTap, refreshUserAndBag } = useApp();

  const [addresses, setAddresses] = useState<SavedAddressData[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Current Location controls
  const [detectingGps, setDetectingGps] = useState(false);
  const [gpsNotice, setGpsNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [quickPin, setQuickPin] = useState(user?.profile.zip_code || '');
  const [savingPin, setSavingPin] = useState(false);

  // Add Address Form
  const [showForm, setShowForm] = useState(false);
  const [label, setLabel] = useState<'Home' | 'Work' | 'Other'>('Home');
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [phone, setPhone] = useState(user?.profile.phone_number || '');
  const [zipCode, setZipCode] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('');
  const [street, setStreet] = useState('');
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [isDefault, setIsDefault] = useState(true);
  const [savingForm, setSavingForm] = useState(false);
  const [busyAddrId, setBusyAddrId] = useState<number | null>(null);

  const loadAddresses = useCallback(async () => {
    try {
      const res = await api.getAddresses();
      setAddresses(res.addresses);
      if (res.addresses.length === 0) {
        setShowForm(true);
      }
    } catch (err: any) {
      showToast(err?.message || 'Could not load addresses', 'danger');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadAddresses();
  }, [loadAddresses]);

  const onRefresh = async () => {
    setRefreshing(true);
    await Promise.all([loadAddresses(), refreshUserAndBag()]);
    setRefreshing(false);
  };

  const getReliableCoordinates = async (): Promise<{ latitude: number; longitude: number }> => {
    if (Platform.OS === 'web') {
      if (typeof navigator === 'undefined' || !navigator.geolocation) {
        throw new Error('Browser geolocation is unavailable. Enter your 6-digit pincode instead.');
      }
      return new Promise((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(
          (pos) =>
            resolve({
              latitude: pos.coords.latitude,
              longitude: pos.coords.longitude,
            }),
          (err) =>
            reject(
              new Error(
                err.code === 1
                  ? 'Location permission was blocked in browser settings.'
                  : 'Could not get browser GPS fix. Try entering your 6-digit pincode.'
              )
            ),
          { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
        );
      });
    }

    const servicesEnabled = await Location.hasServicesEnabledAsync();
    if (!servicesEnabled) {
      throw new Error(
        'Device GPS / Location Services is turned OFF. Turn on Location in Quick Settings and tap again.'
      );
    }

    const { status } = await Location.requestForegroundPermissionsAsync();
    if (status !== 'granted') {
      throw new Error('Location permission denied. Enable Location access or enter your 6-digit pincode.');
    }

    const withTimeout = <T,>(promise: Promise<T>, ms: number): Promise<T> =>
      new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('GPS_TIMEOUT')), ms);
        promise
          .then((val) => {
            clearTimeout(timer);
            resolve(val);
          })
          .catch((err) => {
            clearTimeout(timer);
            reject(err);
          });
      });

    // Grab cached last-known position right away as a fast safety net
    let fallbackPos: Location.LocationObject | null = null;
    try {
      fallbackPos = await Location.getLastKnownPositionAsync({ maxAge: 300000 });
    } catch {
      fallbackPos = null;
    }

    // 1. Try Balanced accuracy with 8s timeout
    try {
      const live = await withTimeout(
        Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }),
        8000
      );
      return { latitude: live.coords.latitude, longitude: live.coords.longitude };
    } catch {
      // 2. Indoors GPS fallback: Lowest (fast Wi-Fi / cell triangulation) with 5s timeout
      try {
        const coarse = await withTimeout(
          Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Lowest }),
          5000
        );
        return { latitude: coarse.coords.latitude, longitude: coarse.coords.longitude };
      } catch {
        if (fallbackPos?.coords) {
          return {
            latitude: fallbackPos.coords.latitude,
            longitude: fallbackPos.coords.longitude,
          };
        }
        throw new Error(
          'Unable to lock GPS indoors right now. Step near a window or enter your 6-digit pincode.'
        );
      }
    }
  };

  const handleDetectGps = async () => {
    setDetectingGps(true);
    setGpsNotice(null);
    try {
      const { latitude, longitude } = await getReliableCoordinates();

      let detectedPin = '';
      let detectedCity = '';
      let detectedState = '';
      let detectedStreet = '';
      let detectedLabel = '';

      // 1. Primary: Backend Nominatim + BigDataCloud geocoder
      try {
        const geo = await api.reverseGeocode(latitude, longitude);
        const loc = geo.location;
        detectedPin = (loc.pincode || '').replace(/\D/g, '').slice(0, 6);
        detectedCity = (loc.city || '').trim();
        detectedState = (loc.state || '').trim();
        detectedStreet = (loc.street_address || loc.area || loc.locality || '').trim();
        detectedLabel = (loc.location_label || loc.area || loc.locality || detectedCity).trim();
      } catch {
        // Fall through to native on-device geocoder below
      }

      // 2. Fallback / Enrichment: Native Android / iOS on-device Geocoder
      if (Platform.OS !== 'web' && (!detectedCity || !detectedPin)) {
        try {
          const nativePlaces = await Location.reverseGeocodeAsync({ latitude, longitude });
          const place = nativePlaces?.[0];
          if (place) {
            if (!detectedPin && place.postalCode) {
              detectedPin = place.postalCode.replace(/\D/g, '').slice(0, 6);
            }
            if (!detectedCity) {
              detectedCity = (place.city || place.subregion || place.district || '').trim();
            }
            if (!detectedState) {
              detectedState = (place.region || '').trim();
            }
            if (!detectedStreet) {
              const parts = [place.name, place.street, place.district, place.subregion].filter(
                (p): p is string => Boolean(p && p.trim())
              );
              detectedStreet = Array.from(new Set(parts)).join(', ');
            }
            if (!detectedLabel) {
              detectedLabel = [place.district || place.city, place.region]
                .filter(Boolean)
                .join(', ');
            }
          }
        } catch {
          // Ignore native geocoder errors if backend already gave partial data
        }
      }

      // 3. If we got a 6-digit pincode but still lack official City/State, enrich via India Post API
      if (detectedPin.length === 6 && (!detectedCity || !detectedState)) {
        try {
          const pinRes = await api.lookupPincode(detectedPin);
          if (!detectedCity && pinRes.location.city) detectedCity = pinRes.location.city;
          if (!detectedState && pinRes.location.state) detectedState = pinRes.location.state;
          if (!detectedLabel && pinRes.location.location_label) {
            detectedLabel = pinRes.location.location_label;
          }
        } catch {
          // Best-effort enrichment
        }
      }

      if (!detectedCity && !detectedPin && !detectedStreet) {
        throw new Error(
          'GPS coordinates found, but street lookup returned no city. Please enter your 6-digit pincode.'
        );
      }

      const saved = await api.saveLocation({
        city: detectedCity,
        state: detectedState,
        zip_code: detectedPin,
        location_label: detectedLabel || detectedCity || detectedPin,
        latitude,
        longitude,
      });
      setUserState(saved.user);

      // Populate form fields cleanly and open the form so user can save with 1 tap
      if (detectedPin) {
        setQuickPin(detectedPin);
        setZipCode(detectedPin);
      }
      if (detectedCity) setCity(detectedCity);
      if (detectedState) setStateName(detectedState);
      if (detectedStreet) setStreet(detectedStreet);
      setCoords({ lat: latitude, lon: longitude });
      setShowForm(true);

      const summary = [detectedCity, detectedState, detectedPin].filter(Boolean).join(', ');
      setGpsNotice({
        tone: 'success',
        text: `Detected: ${summary}. Review your street details below and tap Save Address.`,
      });
      hapticTap('success');
      showToast(`Location updated: ${detectedCity || detectedPin}`, 'success');
    } catch (err: any) {
      hapticTap('warning');
      const msg = err?.message || 'Could not detect GPS location. Enter your 6-digit pincode instead.';
      setGpsNotice({ tone: 'error', text: msg });
      showToast(msg, 'danger');
    } finally {
      setDetectingGps(false);
    }
  };

  const handleQuickPincode = async () => {
    const clean = quickPin.replace(/\D/g, '');
    if (clean.length !== 6) {
      showToast('Enter a valid 6-digit pincode', 'danger');
      return;
    }
    setSavingPin(true);
    try {
      const lookup = await api.lookupPincode(clean);
      const loc = lookup.location;
      const saved = await api.saveLocation({
        city: loc.city,
        state: loc.state,
        zip_code: clean,
        location_label: loc.locality || loc.city || clean,
      });
      setUserState(saved.user);
      hapticTap('success');
      showToast(`Delivery set to ${loc.city || clean}`, 'success');
    } catch (err: any) {
      showToast(err?.message || 'Pincode not found', 'danger');
    } finally {
      setSavingPin(false);
    }
  };

  const handleFormPinChange = (val: string) => {
    const clean = val.replace(/\D/g, '').slice(0, 6);
    setZipCode(clean);
    if (clean.length === 6) {
      api
        .lookupPincode(clean)
        .then((res) => {
          if (res.location.city) setCity(res.location.city);
          if (res.location.state) setStateName(res.location.state);
        })
        .catch(() => {});
    }
  };

  const handleSaveAddress = async () => {
    const cleanPhone = phone.replace(/\D/g, '');
    if (!fullName.trim() || cleanPhone.length < 10 || zipCode.length !== 6 || !city.trim() || !street.trim()) {
      showToast('Fill name, 10-digit phone, 6-digit pincode, city, and address', 'danger');
      return;
    }
    setSavingForm(true);
    try {
      const res = await api.addAddress({
        label,
        full_name: fullName.trim(),
        phone_number: cleanPhone.slice(-10),
        shipping_address: street.trim(),
        city: city.trim(),
        state: stateName.trim(),
        zip_code: zipCode,
        latitude: coords?.lat ?? null,
        longitude: coords?.lon ?? null,
        is_default: isDefault,
      });
      setAddresses(res.addresses);
      setShowForm(false);
      setStreet('');
      hapticTap('success');
      showToast(res.message || 'Address saved', 'success');
      refreshUserAndBag();
    } catch (err: any) {
      showToast(err?.message || 'Could not save address', 'danger');
    } finally {
      setSavingForm(false);
    }
  };

  const handleSetDefault = async (id: number) => {
    setBusyAddrId(id);
    try {
      const res = await api.setDefaultAddress(id);
      setAddresses(res.addresses);
      hapticTap('success');
      showToast('Default delivery address updated', 'success');
      refreshUserAndBag();
    } catch (err: any) {
      showToast(err?.message || 'Could not set default address', 'danger');
    } finally {
      setBusyAddrId(null);
    }
  };

  const handleDelete = async (id: number) => {
    setBusyAddrId(id);
    try {
      const res = await api.deleteAddress(id);
      setAddresses(res.addresses);
      hapticTap('light');
      showToast('Address removed');
      refreshUserAndBag();
    } catch (err: any) {
      showToast(err?.message || 'Could not remove address', 'danger');
    } finally {
      setBusyAddrId(null);
    }
  };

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
          <Text style={styles.headerTitle}>Delivery Addresses</Text>
          <Text style={styles.headerSub}>GPS detection & saved address book</Text>
        </View>
        <Pressable
          onPress={() => {
            hapticTap('light');
            setShowForm((v) => !v);
          }}
          style={styles.addToggleBtn}
        >
          <Ionicons name={showForm ? 'close' : 'add'} size={17} color={COLORS.white} />
          <Text style={styles.addToggleText}>{showForm ? 'Close' : 'Add'}</Text>
        </Pressable>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} />}
      >
        {/* Integrated Current Location Card */}
        <View style={styles.locationCard}>
          <View style={styles.locTop}>
            <View style={styles.locIcon}>
              <Ionicons name="navigate" size={18} color={COLORS.cobalt} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.locKicker}>CURRENT DELIVERY ZONE</Text>
              <Text style={styles.locSummary}>
                {user?.profile.location_summary || 'Pan-India Delivery — Set your pincode'}
              </Text>
              {user?.profile.delivery_estimate ? (
                <Text style={styles.locEta}>{user.profile.delivery_estimate}</Text>
              ) : null}
            </View>
          </View>

          <Pressable
            onPress={handleDetectGps}
            disabled={detectingGps}
            style={({ pressed }) => [styles.gpsBtn, pressed && { opacity: 0.86 }]}
          >
            {detectingGps ? (
              <ActivityIndicator size="small" color={COLORS.cobalt} />
            ) : (
              <Ionicons name="locate" size={17} color={COLORS.cobalt} />
            )}
            <Text style={styles.gpsBtnText}>
              {detectingGps ? 'Detecting Current Location...' : 'Use Current GPS Location'}
            </Text>
          </Pressable>

          {gpsNotice ? (
            <View
              style={[
                styles.gpsNoticeBox,
                gpsNotice.tone === 'error' ? styles.gpsNoticeErr : styles.gpsNoticeOk,
              ]}
            >
              <Ionicons
                name={gpsNotice.tone === 'error' ? 'alert-circle' : 'checkmark-circle'}
                size={15}
                color={gpsNotice.tone === 'error' ? COLORS.danger : COLORS.emerald}
              />
              <Text
                style={[
                  styles.gpsNoticeText,
                  { color: gpsNotice.tone === 'error' ? COLORS.danger : COLORS.emerald },
                ]}
              >
                {gpsNotice.text}
              </Text>
            </View>
          ) : null}

          <View style={styles.pinBar}>
            <TextInput
              value={quickPin}
              onChangeText={(t) => setQuickPin(t.replace(/\D/g, '').slice(0, 6))}
              placeholder="Or enter 6-digit pincode"
              placeholderTextColor={COLORS.inkMuted}
              keyboardType="number-pad"
              style={styles.pinInput}
            />
            <Pressable
              onPress={handleQuickPincode}
              disabled={savingPin}
              style={styles.pinApplyBtn}
            >
              {savingPin ? (
                <ActivityIndicator size="small" color={COLORS.white} />
              ) : (
                <Text style={styles.pinApplyText}>Update</Text>
              )}
            </Pressable>
          </View>
        </View>

        {/* Add Address Collapsible Form */}
        {showForm ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>New Delivery Address</Text>

            <View style={styles.labelChips}>
              {LABELS.map((item) => {
                const active = label === item;
                return (
                  <Pressable
                    key={item}
                    onPress={() => setLabel(item)}
                    style={[styles.labelChip, active && styles.labelChipActive]}
                  >
                    <Ionicons
                      name={
                        item === 'Home'
                          ? 'home-outline'
                          : item === 'Work'
                            ? 'briefcase-outline'
                            : 'location-outline'
                      }
                      size={14}
                      color={active ? COLORS.white : COLORS.inkSecondary}
                    />
                    <Text style={[styles.labelChipText, active && styles.labelChipTextActive]}>
                      {item}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <TextInput
              value={fullName}
              onChangeText={setFullName}
              placeholder="Recipient Full Name"
              placeholderTextColor={COLORS.inkMuted}
              style={styles.input}
            />
            <View style={styles.twoCol}>
              <TextInput
                value={phone}
                onChangeText={(t) => setPhone(t.replace(/\D/g, '').slice(0, 10))}
                placeholder="10-digit Mobile"
                placeholderTextColor={COLORS.inkMuted}
                keyboardType="phone-pad"
                style={[styles.input, styles.flexInput]}
              />
              <TextInput
                value={zipCode}
                onChangeText={handleFormPinChange}
                placeholder="Pincode"
                placeholderTextColor={COLORS.inkMuted}
                keyboardType="number-pad"
                style={[styles.input, { width: 108 }]}
              />
            </View>
            <View style={styles.twoCol}>
              <TextInput
                value={city}
                onChangeText={setCity}
                placeholder="City / District"
                placeholderTextColor={COLORS.inkMuted}
                style={[styles.input, styles.flexInput]}
              />
              <TextInput
                value={stateName}
                onChangeText={setStateName}
                placeholder="State"
                placeholderTextColor={COLORS.inkMuted}
                style={[styles.input, styles.flexInput]}
              />
            </View>
            <TextInput
              value={street}
              onChangeText={setStreet}
              placeholder="Flat / House No, Street, Area, Landmark"
              placeholderTextColor={COLORS.inkMuted}
              multiline
              numberOfLines={3}
              style={[styles.input, styles.textArea]}
            />

            <Pressable
              onPress={() => setIsDefault((v) => !v)}
              style={styles.checkRow}
            >
              <Ionicons
                name={isDefault ? 'checkbox' : 'square-outline'}
                size={20}
                color={isDefault ? COLORS.obsidian : COLORS.inkMuted}
              />
              <Text style={styles.checkLabel}>Set as my default shipping address</Text>
            </Pressable>

            <Pressable
              onPress={handleSaveAddress}
              disabled={savingForm}
              style={styles.saveBtn}
            >
              {savingForm ? (
                <ActivityIndicator size="small" color={COLORS.white} />
              ) : (
                <Text style={styles.saveBtnText}>Save Address</Text>
              )}
            </Pressable>
          </View>
        ) : null}

        {/* Saved Addresses List */}
        <Text style={styles.listHeading}>Saved Addresses ({addresses.length})</Text>

        {loading ? (
          <ActivityIndicator size="large" color={COLORS.obsidian} style={{ marginTop: 20 }} />
        ) : addresses.length === 0 ? (
          <View style={styles.emptyCard}>
            <Ionicons name="map-outline" size={28} color={COLORS.inkMuted} />
            <Text style={styles.emptyText}>No saved addresses yet. Add one above for 1-tap checkout.</Text>
          </View>
        ) : (
          addresses.map((addr) => {
            const isBusy = busyAddrId === addr.id;
            return (
              <View
                key={addr.id}
                style={[styles.addrCard, addr.is_default && styles.addrCardDefault]}
              >
                <View style={styles.addrTop}>
                  <View style={styles.addrBadges}>
                    <View style={styles.typePill}>
                      <Text style={styles.typePillText}>{addr.label}</Text>
                    </View>
                    {addr.is_default ? (
                      <View style={styles.defaultPill}>
                        <Ionicons name="checkmark-circle" size={12} color={COLORS.emerald} />
                        <Text style={styles.defaultPillText}>Default</Text>
                      </View>
                    ) : null}
                  </View>
                  <Text style={styles.addrPhone}>{addr.phone_number}</Text>
                </View>

                <Text style={styles.addrName}>{addr.full_name}</Text>
                <Text style={styles.addrBody}>
                  {addr.shipping_address}
                  {'\n'}
                  {addr.city}
                  {addr.state ? `, ${addr.state}` : ''} — {addr.zip_code}
                </Text>

                <View style={styles.addrActions}>
                  {!addr.is_default ? (
                    <Pressable
                      onPress={() => handleSetDefault(addr.id)}
                      disabled={isBusy}
                      style={styles.actionPill}
                    >
                      <Text style={styles.actionPillText}>Set as Default</Text>
                    </Pressable>
                  ) : (
                    <View />
                  )}
                  <Pressable
                    onPress={() => handleDelete(addr.id)}
                    disabled={isBusy}
                    style={styles.deleteBtn}
                  >
                    {isBusy ? (
                      <ActivityIndicator size="small" color={COLORS.danger} />
                    ) : (
                      <>
                        <Ionicons name="trash-outline" size={14} color={COLORS.danger} />
                        <Text style={styles.deleteText}>Delete</Text>
                      </>
                    )}
                  </Pressable>
                </View>
              </View>
            );
          })
        )}

        <View style={{ height: 24 }} />
      </ScrollView>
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
    fontSize: 17.5,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  headerSub: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
  },
  addToggleBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: COLORS.obsidian,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: RADIUS.pill,
  },
  addToggleText: {
    color: COLORS.white,
    fontSize: 12.5,
    fontWeight: '800',
  },
  scroll: {
    flex: 1,
  },
  scrollContent: {
    padding: 14,
    gap: 12,
  },
  locationCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 11,
  },
  locTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
  },
  locIcon: {
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: COLORS.cobaltSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  locKicker: {
    fontSize: 10,
    fontWeight: '800',
    color: COLORS.cobalt,
    letterSpacing: 0.6,
  },
  locSummary: {
    fontSize: 14,
    fontWeight: '800',
    color: COLORS.obsidian,
    marginTop: 2,
  },
  locEta: {
    fontSize: 11.5,
    fontWeight: '600',
    color: COLORS.emerald,
    marginTop: 2,
  },
  gpsBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    height: 42,
    borderRadius: RADIUS.sm,
    borderWidth: 1.5,
    borderColor: COLORS.cobalt,
    backgroundColor: COLORS.cobaltSoft,
  },
  gpsBtnText: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.cobalt,
  },
  gpsNoticeBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 7,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
  },
  gpsNoticeOk: {
    backgroundColor: COLORS.emeraldSoft,
    borderColor: '#BBF7D0',
  },
  gpsNoticeErr: {
    backgroundColor: COLORS.dangerSoft,
    borderColor: '#FECACA',
  },
  gpsNoticeText: {
    flex: 1,
    fontSize: 12,
    fontWeight: '600',
    lineHeight: 17,
  },
  pinBar: {
    flexDirection: 'row',
    gap: 8,
  },
  pinInput: {
    flex: 1,
    minWidth: 0,
    height: 40,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 12,
    fontSize: 13,
    color: COLORS.obsidian,
  },
  pinApplyBtn: {
    height: 40,
    paddingHorizontal: 16,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pinApplyText: {
    color: COLORS.white,
    fontSize: 12.5,
    fontWeight: '800',
  },
  card: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 10,
  },
  cardTitle: {
    fontSize: 15,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  labelChips: {
    flexDirection: 'row',
    gap: 8,
  },
  labelChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: RADIUS.pill,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
  },
  labelChipActive: {
    backgroundColor: COLORS.obsidian,
    borderColor: COLORS.obsidian,
  },
  labelChipText: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  labelChipTextActive: {
    color: COLORS.white,
  },
  twoCol: {
    flexDirection: 'row',
    gap: 10,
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
  flexInput: {
    flex: 1,
    minWidth: 0,
  },
  textArea: {
    height: 76,
    paddingTop: 10,
    textAlignVertical: 'top',
  },
  checkRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingVertical: 2,
  },
  checkLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: COLORS.inkSecondary,
  },
  saveBtn: {
    height: 45,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
  },
  saveBtnText: {
    color: COLORS.white,
    fontSize: 14,
    fontWeight: '800',
  },
  listHeading: {
    fontSize: 13,
    fontWeight: '800',
    color: COLORS.inkSecondary,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    marginTop: 4,
  },
  emptyCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 22,
    alignItems: 'center',
    gap: 8,
  },
  emptyText: {
    fontSize: 13,
    color: COLORS.inkMuted,
    textAlign: 'center',
  },
  addrCard: {
    backgroundColor: COLORS.white,
    borderRadius: RADIUS.md,
    borderWidth: 1,
    borderColor: COLORS.border,
    padding: 14,
    gap: 6,
  },
  addrCardDefault: {
    borderColor: COLORS.cobalt,
  },
  addrTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  addrBadges: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  typePill: {
    backgroundColor: COLORS.surfaceMuted,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  typePillText: {
    fontSize: 11,
    fontWeight: '800',
    color: COLORS.obsidian,
  },
  defaultPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 3,
    backgroundColor: COLORS.emeraldSoft,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: RADIUS.pill,
  },
  defaultPillText: {
    fontSize: 10.5,
    fontWeight: '800',
    color: COLORS.emerald,
  },
  addrPhone: {
    fontSize: 12,
    fontWeight: '600',
    color: COLORS.inkMuted,
  },
  addrName: {
    fontSize: 14.5,
    fontWeight: '800',
    color: COLORS.obsidian,
    marginTop: 2,
  },
  addrBody: {
    fontSize: 13,
    color: COLORS.inkSecondary,
    lineHeight: 19,
  },
  addrActions: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderTopWidth: 1,
    borderTopColor: COLORS.surfaceMuted,
    paddingTop: 10,
    marginTop: 6,
  },
  actionPill: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: RADIUS.sm,
    backgroundColor: COLORS.cobaltSoft,
  },
  actionPillText: {
    fontSize: 12,
    fontWeight: '800',
    color: COLORS.cobalt,
  },
  deleteBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingVertical: 4,
    paddingHorizontal: 6,
  },
  deleteText: {
    fontSize: 12,
    fontWeight: '700',
    color: COLORS.danger,
  },
});
