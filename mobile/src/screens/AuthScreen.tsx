import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { BrandLogo } from '../components/BrandLogo';
import { useApp } from '../context/AppContext';
import { COLORS, RADIUS } from '../theme/tokens';

interface AuthScreenProps {
  initialMode?: 'login' | 'register';
}

export function AuthScreen({ initialMode = 'login' }: AuthScreenProps) {
  const insets = useSafeAreaInsets();
  const { loginWithCredentials, registerAccount, popScreen, baseUrl, hapticTap } = useApp();

  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [identifier, setIdentifier] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async () => {
    setError('');
    if (mode === 'login') {
      if (!identifier.trim() || !password) {
        setError('Enter your username or email and password.');
        return;
      }
      setLoading(true);
      try {
        await loginWithCredentials(identifier.trim(), password);
        popScreen();
      } catch (err: any) {
        hapticTap('warning');
        setError(err?.message || 'Invalid credentials. Please try again.');
      } finally {
        setLoading(false);
      }
    } else {
      if (!fullName.trim() || !email.trim() || password.length < 6) {
        setError('Enter your full name, valid email, and a password (min 6 characters).');
        return;
      }
      setLoading(true);
      try {
        await registerAccount({
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          username: username.trim() || undefined,
          password,
        });
        popScreen();
      } catch (err: any) {
        hapticTap('warning');
        setError(err?.message || 'Could not create account.');
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <KeyboardAvoidingView
      style={[styles.container, { paddingTop: insets.top }]}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={styles.topRow}>
        <Pressable onPress={popScreen} hitSlop={10} style={styles.closeBtn}>
          <Ionicons name="close" size={22} color={COLORS.obsidian} />
        </Pressable>
        <BrandLogo compact />
        <View style={{ width: 36 }} />
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.heroCard}>
          <View style={styles.goldPill}>
            <Ionicons name="sparkles" size={12} color={COLORS.obsidian} />
            <Text style={styles.goldPillText}>DESIKART SHOPPER ACCESS</Text>
          </View>
          <Text style={styles.heroTitle}>
            {mode === 'login' ? 'Welcome back' : 'Create your account'}
          </Text>
          <Text style={styles.heroSub}>
            {mode === 'login'
              ? 'Sync your bag, wishlist, saved addresses, and live order tracking.'
              : 'Shop curated Indian deals with smart AI budget picks and 1-tap checkout.'}
          </Text>
        </View>

        {/* Segmented Mode Switch */}
        <View style={styles.segment}>
          <Pressable
            onPress={() => {
              setMode('login');
              setError('');
            }}
            style={[styles.segBtn, mode === 'login' && styles.segBtnActive]}
          >
            <Text style={[styles.segText, mode === 'login' && styles.segTextActive]}>Sign In</Text>
          </Pressable>
          <Pressable
            onPress={() => {
              setMode('register');
              setError('');
            }}
            style={[styles.segBtn, mode === 'register' && styles.segBtnActive]}
          >
            <Text style={[styles.segText, mode === 'register' && styles.segTextActive]}>
              Create Account
            </Text>
          </Pressable>
        </View>

        <View style={styles.form}>
          {mode === 'login' ? (
            <View style={styles.field}>
              <Text style={styles.label}>Username or Email</Text>
              <TextInput
                value={identifier}
                onChangeText={setIdentifier}
                placeholder="e.g. ranadhir or email@example.com"
                placeholderTextColor={COLORS.inkMuted}
                autoCapitalize="none"
                autoCorrect={false}
                style={styles.input}
              />
            </View>
          ) : (
            <>
              <View style={styles.field}>
                <Text style={styles.label}>Full Name</Text>
                <TextInput
                  value={fullName}
                  onChangeText={setFullName}
                  placeholder="Your full name"
                  placeholderTextColor={COLORS.inkMuted}
                  style={styles.input}
                />
              </View>
              <View style={styles.field}>
                <Text style={styles.label}>Email Address</Text>
                <TextInput
                  value={email}
                  onChangeText={setEmail}
                  placeholder="you@example.com"
                  placeholderTextColor={COLORS.inkMuted}
                  keyboardType="email-address"
                  autoCapitalize="none"
                  autoCorrect={false}
                  style={styles.input}
                />
              </View>
              <View style={styles.field}>
                <Text style={styles.label}>Username (Optional)</Text>
                <TextInput
                  value={username}
                  onChangeText={setUsername}
                  placeholder="Auto-generated if left blank"
                  placeholderTextColor={COLORS.inkMuted}
                  autoCapitalize="none"
                  autoCorrect={false}
                  style={styles.input}
                />
              </View>
            </>
          )}

          <View style={styles.field}>
            <Text style={styles.label}>Password</Text>
            <View style={styles.pwdWrap}>
              <TextInput
                value={password}
                onChangeText={setPassword}
                placeholder={mode === 'login' ? 'Enter password' : 'Minimum 6 characters'}
                placeholderTextColor={COLORS.inkMuted}
                secureTextEntry={!showPwd}
                autoCapitalize="none"
                style={[styles.input, { flex: 1, borderWidth: 0, backgroundColor: 'transparent' }]}
                onSubmitEditing={handleSubmit}
              />
              <Pressable onPress={() => setShowPwd((v) => !v)} style={styles.eyeBtn}>
                <Ionicons
                  name={showPwd ? 'eye-off-outline' : 'eye-outline'}
                  size={19}
                  color={COLORS.inkMuted}
                />
              </Pressable>
            </View>
          </View>

          {error ? (
            <View style={styles.errorBox}>
              <Ionicons name="alert-circle" size={16} color={COLORS.danger} />
              <Text style={styles.errorText}>{error}</Text>
            </View>
          ) : null}

          <Pressable
            onPress={handleSubmit}
            disabled={loading}
            style={({ pressed }) => [
              styles.submitBtn,
              loading && { opacity: 0.72 },
              pressed && { opacity: 0.88 },
            ]}
          >
            {loading ? (
              <ActivityIndicator size="small" color={COLORS.white} />
            ) : (
              <Text style={styles.submitText}>
                {mode === 'login' ? 'Sign In to DesiKart' : 'Create Account'}
              </Text>
            )}
          </Pressable>
        </View>

        <View style={styles.serverFoot}>
          <Ionicons name="cloud-done-outline" size={14} color={COLORS.inkMuted} />
          <Text style={styles.serverText} numberOfLines={1}>
            Server: {baseUrl.replace(/^https?:\/\//, '')}
          </Text>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: COLORS.white,
  },
  topRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  closeBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: COLORS.surface,
    alignItems: 'center',
    justifyContent: 'center',
  },
  content: {
    padding: 18,
    gap: 16,
  },
  heroCard: {
    backgroundColor: COLORS.obsidian,
    borderRadius: RADIUS.lg,
    padding: 18,
    gap: 8,
  },
  goldPill: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: COLORS.gold,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: RADIUS.pill,
  },
  goldPillText: {
    fontSize: 10,
    fontWeight: '900',
    color: COLORS.obsidian,
    letterSpacing: 0.5,
  },
  heroTitle: {
    fontSize: 22,
    fontWeight: '900',
    color: COLORS.white,
    letterSpacing: -0.3,
  },
  heroSub: {
    fontSize: 13,
    color: '#D1D5DB',
    lineHeight: 19,
  },
  segment: {
    flexDirection: 'row',
    backgroundColor: COLORS.surface,
    borderRadius: RADIUS.md,
    padding: 4,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  segBtn: {
    flex: 1,
    height: 38,
    borderRadius: RADIUS.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  segBtnActive: {
    backgroundColor: COLORS.white,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  segText: {
    fontSize: 13,
    fontWeight: '700',
    color: COLORS.inkMuted,
  },
  segTextActive: {
    color: COLORS.obsidian,
    fontWeight: '800',
  },
  form: {
    gap: 13,
  },
  field: {
    gap: 5,
  },
  label: {
    fontSize: 12.5,
    fontWeight: '700',
    color: COLORS.inkSecondary,
  },
  input: {
    height: 46,
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 13,
    fontSize: 14,
    color: COLORS.obsidian,
  },
  pwdWrap: {
    flexDirection: 'row',
    alignItems: 'center',
    borderRadius: RADIUS.sm,
    borderWidth: 1,
    borderColor: COLORS.borderStrong,
    backgroundColor: COLORS.surface,
  },
  eyeBtn: {
    paddingHorizontal: 12,
    height: 46,
    alignItems: 'center',
    justifyContent: 'center',
  },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: COLORS.dangerSoft,
    borderWidth: 1,
    borderColor: '#FECACA',
    borderRadius: RADIUS.sm,
    padding: 11,
  },
  errorText: {
    flex: 1,
    fontSize: 12.5,
    fontWeight: '600',
    color: COLORS.danger,
  },
  submitBtn: {
    height: 48,
    borderRadius: RADIUS.md,
    backgroundColor: COLORS.obsidian,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  submitText: {
    color: COLORS.white,
    fontSize: 15,
    fontWeight: '800',
  },
  serverFoot: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingTop: 8,
  },
  serverText: {
    fontSize: 11.5,
    color: COLORS.inkMuted,
  },
});
