import type { CapacitorConfig } from "@capacitor/cli";

// Wexlo Business on Android and iPhone: the built pages (dist/) ship inside the app and
// talk to the hosted API (VITE_API_URL at build time). See docs/apps.md.
const config: CapacitorConfig = {
  appId: "app.wexlo.business",
  appName: "Wexlo Business",
  webDir: "dist",
  backgroundColor: "#07090f",
  android: { allowMixedContent: false },
  ios: { contentInset: "automatic" },
};

export default config;
