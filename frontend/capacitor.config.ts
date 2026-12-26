import type { CapacitorConfig } from '@capacitor/cli'

/**
 * iOS app: a native shell that opens the hosted DevPulse (same account, same data as the web).
 * Set DEVPULSE_APP_URL to point it at another server, then run `npx cap sync ios`.
 */
const config: CapacitorConfig = {
  appId: 'com.fidigitalco.devpulse',
  appName: 'DevPulse',
  webDir: 'dist',
  backgroundColor: '#0b0c0e',
  server: {
    url: process.env.DEVPULSE_APP_URL ?? 'https://devpulse.164.68.119.214.sslip.io',
    cleartext: false,
  },
  ios: {
    // The page pads itself for the notch and home bar (env(safe-area-inset-*)).
    contentInset: 'never',
    backgroundColor: '#0b0c0e',
  },
}

export default config
