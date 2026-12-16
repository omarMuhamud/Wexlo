# Wexlo Business on phones and computers

One code base (`business/`) gives four ways in. They all use the same hosted Wexlo, so a
shop sees the same books everywhere.

| Where | What it is | How it's built |
|---|---|---|
| Android | Play Store app (Capacitor) | GitHub Actions "Apps" (test APK); Android Studio for the store file |
| iPhone / iPad | App Store app (Capacitor) | Xcode on the Mac |
| Windows, Mac, Linux | Desktop app (Electron, `desktop/`) | GitHub Actions "Apps" |
| Any browser | The website, installable to the home screen | Render (docs/deploy-render.md) |

Wexlo must be live on Render first (docs/deploy-render.md): the apps talk to it.

## How the phone apps work

- The pages ship inside the app; they call the hosted API at `VITE_API_URL`
  (`business/.env.app`). Change that file if the Render address isn't
  `https://wexlo.onrender.com`.
- Sign-in keeps a token on the phone and sends it as `Authorization: Bearer`. The API
  allows the apps' own origins (`capacitor://localhost` on iPhone, `https://localhost` on
  Android) and nothing else new.
- Sell still queues sales when the network drops and sends them when it's back.
- App id: `app.wexlo.business`. Icons and splash screens come from `business/assets/`
  (`npx @capacitor/assets generate` after changing them).

## Android test app (no Android Studio needed)

1. On GitHub: **Actions > Apps > Run workflow**, paste the Render address, run.
2. When it finishes, open the run and download **wexlo-business-android-test**.
3. Unzip, send `app-debug.apk` to an Android phone, open it and allow "install unknown
   apps" when asked.

## Play Store

1. Google Play Console account (play.google.com/console, $25 once). New personal
   accounts must run a closed test with 12 testers for 14 days before going public.
2. The store needs a signed release bundle (.aab). Install Android Studio, then in
   `business/`: `npm install` and `npm run app:android`. In Android Studio: **Build >
   Generate Signed App Bundle**, create an upload key, and **keep the key file and its
   password safe and out of git**: every future update must be signed with it.
3. Upload the .aab to a Closed testing track, add the testers' emails, and fill in the
   store listing, privacy policy link and the data-safety form.

## iPhone (on the Mac)

1. Install Xcode (Mac App Store) and join the Apple Developer Program ($99/year).
2. In `~/Documents/Wexlo`: `git pull`, then `cd business && npm install && npm run app:ios`.
   Xcode opens.
3. In Xcode: select **App** > **Signing & Capabilities** > pick your team. Plug in an
   iPhone and press Run to try it.
4. For TestFlight / the App Store: **Product > Archive > Distribute App**, then finish the
   listing in App Store Connect (privacy policy link, screenshots, review notes with a demo
   login).

## Desktop app

1. **Actions > Apps > Run workflow** (same run as Android) builds all three.
2. Download **wexlo-business-Windows** (.exe), **-macOS** (.dmg) or **-Linux** (.AppImage).
3. They aren't signed yet, so Windows shows "Windows protected your PC" (More info > Run
   anyway) and Mac needs right-click > Open the first time. Signing certificates remove
   these warnings later.

The desktop app opens the hosted Wexlo in its own window, with an offline screen that
retries when the connection comes back. To try it locally: `cd desktop && npm install &&
WEXLO_URL=http://localhost:5174 npm start`.

To save typing the address each time, set it once: GitHub repo **Settings > Secrets and
variables > Actions > Variables > New variable**, name `WEXLO_URL`.
