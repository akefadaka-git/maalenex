# MaaleNex Android application

## Application contract

- Application ID / namespace: `com.maalenex.moto` (legacy package identifier retained pending a separately reviewed migration)
- Display name: MaaleNex
- Minimum SDK: API 23; compile/target SDK: API 35
- JDK: 17

The native Kotlin activity hosts the Amharic-first React/Vite application through AndroidX WebKit's `WebViewAssetLoader`. The web bundle is packaged as local assets. The activity exposes no JavaScript bridge, disables file/content access, blocks top-level navigation outside the packaged asset origin, and allows HTTPS API requests only through the build-configured origin and CSP. Session storage is enabled only for the non-secret active-booking reference; authentication remains in secure API cookies.

## Branded startup

The Android 12+ system splash resources use the MaaleNex emblem. A native, locally rendered splash overlay then remains visible until the packaged web application renders meaningful root content, with a bounded timeout and error fallback. This avoids removing the brand screen while the WebView is still blank or loading. Launcher adaptive foreground, monochrome icon, and background use the same MaaleNex identity.

Physical-device splash and launcher appearance, real API connectivity, cookie persistence across app restarts, and device-specific geolocation still require separate acceptance on supported Android versions and OEM launcher behavior. CI uses `https://api.example.invalid` only as a non-routable configuration fixture; it does not prove a live API connection.

## Build

Packaged Android builds must provide `VITE_API_BASE_URL` as the public HTTPS origin of the MaaleNex API. Do not use an API path, credentials, query string, or HTTP remote origin. The app fails closed when the variable is absent. The backend CORS allowlist must include `https://appassets.androidplatform.net` and the actual deployed web-app origin; credentialed PATCH requests are required for profile and notification preferences. Cross-site session cookies must be Secure and SameSite=None (set `SECURE_COOKIES=true` when TLS terminates before the ASGI server).

Build the frontend before packaging:
```sh
cd frontend
npm install --no-package-lock --no-audit --no-fund
npm test
npm run typecheck
VITE_API_BASE_URL=https://api.example.et npm run build
cd ../android
gradle --no-daemon :app:testDebugUnitTest :app:assembleDebug :app:lintDebug
```

## Current product boundary

The packaged UI includes passenger journey search and booking holds, booking access verification, booking details and support cases, passenger login/registration/profile, notification inbox/preferences, and public/internal map routes. Passenger authentication is connected through the configurable API client, but a real API origin and production CORS/cookie settings remain deployment inputs. Public map tiles require the separate Martin endpoint and remain in the later GIS integration work package. Payment, ticketing, and real-money movement remain disabled.

No privileged JavaScript bridge, production API connectivity, or live financial operation is included. Android build/emulator success does not establish physical-device, accessibility, independent security-review, or production readiness.
