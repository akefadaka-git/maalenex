package com.maalenex.moto

import android.Manifest
import android.app.Activity
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Bundle
import android.os.SystemClock
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.Gravity
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.graphics.Typeface
import android.webkit.ConsoleMessage
import android.webkit.GeolocationPermissions
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.core.content.edit
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader
import org.json.JSONObject
import org.json.JSONTokener
import kotlin.math.abs

class MainActivity : Activity() {
    private lateinit var webView: WebView
    private lateinit var rootContainer: FrameLayout
    private var splashOverlay: View? = null
    private var splashCheckAttempts = 0
    private var splashShownAtMs = 0L
    private var splashContentReady = false
    private var touchStartScale = Float.NaN
    private var savedZoomRestoreAttempted = false
    private var pendingGeolocationOrigin: String? = null
    private var pendingGeolocationCallback: GeolocationPermissions.Callback? = null
    private var rendererRecoveryAttempts = 0

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        rendererRecoveryAttempts = savedInstanceState?.getInt(KEY_RENDERER_RECOVERY_ATTEMPTS, 0) ?: 0
        rootContainer = FrameLayout(this).apply { setBackgroundColor(Color.rgb(7, 26, 28)) }
        window.statusBarColor = Color.TRANSPARENT
        window.navigationBarColor = Color.TRANSPARENT
        WindowCompat.setDecorFitsSystemWindows(window, false)

        val assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        webView = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
            setBackgroundColor(Color.rgb(7, 26, 28))
            settings.javaScriptEnabled = true
            settings.setGeolocationEnabled(true)
            // The passenger UI uses sessionStorage only for a non-secret active-booking reference.
            // Authentication credentials remain in HttpOnly API cookies, not WebView storage.
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            settings.setSupportZoom(true)
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            webChromeClient = object : WebChromeClient() {
                override fun onGeolocationPermissionsShowPrompt(
                    origin: String?,
                    callback: GeolocationPermissions.Callback?
                ) {
                    if (callback == null || !WebViewGeolocationPolicy.isTrustedOrigin(origin)) {
                        callback?.invoke(origin, false, false)
                        return
                    }
                    if (hasLocationPermission()) {
                        callback.invoke(origin, true, false)
                        return
                    }
                    pendingGeolocationOrigin = origin
                    pendingGeolocationCallback = callback
                    requestPermissions(
                        arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION),
                        LOCATION_PERMISSION_REQUEST
                    )
                }

                override fun onConsoleMessage(consoleMessage: ConsoleMessage): Boolean {
                    val message = consoleMessage.message()
                    if (consoleMessage.messageLevel() == ConsoleMessage.MessageLevel.ERROR) {
                        android.util.Log.e(
                            TAG,
                            "WEBVIEW_JS_CONSOLE_ERROR source=${consoleMessage.sourceId()} line=${consoleMessage.lineNumber()} message=${message.take(600)}"
                        )
                    }
                    if (message.contains("Content Security Policy", ignoreCase = true) ||
                        message.contains("Refused to", ignoreCase = true)
                    ) {
                        android.util.Log.e(TAG, "WEBVIEW_CSP_VIOLATION $message")
                    }
                    if (message.startsWith("WEBVIEW_MAP_RUNTIME_JSON ")) {
                        android.util.Log.i(TAG, message)
                    }
                    if (consoleMessage.messageLevel() == ConsoleMessage.MessageLevel.ERROR &&
                        (message.contains("MapLibre", ignoreCase = true) ||
                         message.contains("WebGL", ignoreCase = true) ||
                         message.contains("tiles.openfreemap.org", ignoreCase = true))
                    ) {
                        android.util.Log.e(TAG, "WEBVIEW_MAPLIBRE_CONSOLE_ERROR ${message.take(400)}")
                    }
                    return true
                }
            }
            webViewClient = object : WebViewClient() {
                override fun onPageStarted(view: WebView, url: String, favicon: android.graphics.Bitmap?) {
                    super.onPageStarted(view, url, favicon)
                    if (!TrustedNavigationPolicy.isTrustedDocumentUrl(url)) {
                        android.util.Log.e(TAG, "WEBVIEW_NAVIGATION_BLOCKED stage=page_started")
                        view.stopLoading()
                        return
                    }
                    android.util.Log.i(TAG, "WEBVIEW_PAGE_STARTED url=$url")
                }

                override fun onPageFinished(view: WebView, url: String) {
                    super.onPageFinished(view, url)
                    if (!TrustedNavigationPolicy.isTrustedDocumentUrl(url)) {
                        android.util.Log.e(TAG, "WEBVIEW_NAVIGATION_BLOCKED stage=page_finished")
                        view.stopLoading()
                        return
                    }
                    android.util.Log.i(TAG, "WEBVIEW_PAGE_FINISHED url=$url")
                    if (url.substringBefore("#") != APP_ENTRY_URL) {
                        android.util.Log.w(TAG, "WEBVIEW_JS_PROBE_SKIPPED unexpected_document")
                        return
                    }
                    restoreSavedZoom(view)
                    view.evaluateJavascript(
                        "JSON.stringify({schemaVersion:1,readyState:document.readyState,title:document.title,rootPresent:!!document.getElementById('root'),rootTextLength:(document.getElementById('root')?.innerText||'').trim().length})"
                    ) { result ->
                        logDecodedProbe(result)
                    }
                    probeMapRuntime(view)
                    checkWebContentReady()
                }

                override fun onReceivedError(
                    view: WebView,
                    request: WebResourceRequest,
                    error: android.webkit.WebResourceError
                ) {
                    super.onReceivedError(view, request, error)
                    if (request.isForMainFrame) {
                        android.util.Log.e(TAG, "WEBVIEW_MAIN_FRAME_ERROR code=${error.errorCode} description=${error.description}")
                        hideSplashOverlay()
                    }
                }

                @android.annotation.TargetApi(26)
                override fun onRenderProcessGone(
                    view: WebView,
                    detail: RenderProcessGoneDetail
                ): Boolean {
                    android.util.Log.e(
                        TAG,
                        "WEBVIEW_RENDERER_GONE didCrash=${detail.didCrash()} priorityAtExit=${detail.rendererPriorityAtExit()}"
                    )
                    if (rendererRecoveryAttempts < MAX_RENDERER_RECOVERY_ATTEMPTS) {
                        rendererRecoveryAttempts += 1
                        android.util.Log.w(TAG, "WEBVIEW_RENDERER_RECOVERY attempt=$rendererRecoveryAttempts")
                        // A renderer process is no longer usable after this callback.
                        // Recreate the Activity once so a fresh WebView process reloads
                        // the packaged app instead of leaving the user on a dead surface.
                        view.post {
                            if (!isFinishing && !isDestroyed) recreate()
                        }
                    } else {
                        android.util.Log.e(TAG, "WEBVIEW_RENDERER_RECOVERY_EXHAUSTED")
                        hideSplashOverlay()
                    }
                    return true
                }

                override fun shouldInterceptRequest(
                    view: WebView,
                    request: WebResourceRequest
                ) = assetLoader.shouldInterceptRequest(request.url)

                @Suppress("DEPRECATION")
                override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean {
                    // API 23 cannot identify the requesting frame. Fail closed for all
                    // user/script navigation; the packaged SPA is loaded programmatically.
                    android.util.Log.w(TAG, "WEBVIEW_NAVIGATION_BLOCKED stage=legacy_api23")
                    return true
                }

                override fun shouldOverrideUrlLoading(
                    view: WebView,
                    request: WebResourceRequest
                ): Boolean {
                    // No frame, external URL, redirect target, or non-packaged path
                    // may become a top-level document in the app WebView.
                    if (!request.isForMainFrame) {
                        android.util.Log.w(TAG, "WEBVIEW_NAVIGATION_BLOCKED stage=subframe")
                        return true
                    }
                    val trusted = TrustedNavigationPolicy.isTrustedDocumentUrl(request.url.toString())
                    if (!trusted) {
                        android.util.Log.w(TAG, "WEBVIEW_NAVIGATION_BLOCKED stage=should_override")
                    }
                    return !trusted
                }
            }
        }
        // Passenger authentication uses secure, cross-origin API cookies when the
        // API is hosted separately from the packaged WebView origin.
        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(webView, true)
        }
        ViewCompat.setOnApplyWindowInsetsListener(webView) { view, windowInsets ->
            val safeInsets = windowInsets.getInsets(
                WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()
            )
            view.setPadding(safeInsets.left, safeInsets.top, safeInsets.right, safeInsets.bottom)
            windowInsets
        }
        rootContainer.addView(
            webView,
            FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        )
        showSplashOverlay()
        setContentView(rootContainer)
        rootContainer.postDelayed({
            splashContentReady = true
            dismissSplashAfterMinimumDuration()
        }, SPLASH_MAX_WAIT_MS)
        ViewCompat.requestApplyInsets(webView)
        webView.loadUrl(APP_ENTRY_URL)
    }


    private fun showSplashOverlay() {
        splashShownAtMs = SystemClock.elapsedRealtime()
        splashContentReady = false
        val overlay = FrameLayout(this).apply {
            setBackgroundColor(Color.rgb(7, 26, 28))
            isClickable = true
            isFocusable = true
        }
        val content = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        val icon = ImageView(this).apply {
            setImageResource(R.drawable.maalenex_splash_icon)
            contentDescription = "MaaleNex"
            scaleType = ImageView.ScaleType.FIT_CENTER
        }
        content.addView(icon, LinearLayout.LayoutParams(dp(132), dp(132)))
        val brand = TextView(this).apply {
            text = "MaaleNex"
            setTextColor(Color.rgb(237, 248, 241))
            textSize = 21f
            letterSpacing = 0.12f
            typeface = Typeface.create("sans-serif", Typeface.BOLD)
            gravity = Gravity.CENTER
            setPadding(0, dp(20), 0, 0)
        }
        content.addView(brand, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val motto = TextView(this).apply {
            text = "EVERY JOURNEY, CONNECTED."
            setTextColor(Color.rgb(151, 207, 174))
            textSize = 10f
            letterSpacing = 0.16f
            gravity = Gravity.CENTER
            setPadding(dp(18), dp(12), dp(18), dp(18))
            typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)
        }
        content.addView(motto, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val amharicWelcome = TextView(this).apply {
            text = "እንኳን ወደ MaaleNex በደህና መጡ"
            setTextColor(Color.rgb(237, 248, 241))
            textSize = 15f
            gravity = Gravity.CENTER
            typeface = Typeface.create("sans-serif", Typeface.NORMAL)
            setPadding(dp(12), dp(5), dp(12), dp(5))
        }
        content.addView(amharicWelcome, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val englishWelcome = TextView(this).apply {
            text = "Welcome to MaaleNex"
            setTextColor(Color.rgb(164, 190, 176))
            textSize = 12f
            gravity = Gravity.CENTER
            setPadding(dp(12), dp(2), dp(12), 0)
        }
        content.addView(englishWelcome, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        overlay.addView(
            content,
            FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER)
        )
        rootContainer.addView(
            overlay,
            FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        )
        splashOverlay = overlay
    }

    private fun checkWebContentReady() {
        if (splashOverlay == null || !::webView.isInitialized) return
        splashCheckAttempts += 1
        webView.evaluateJavascript(
            "Boolean(document.getElementById('root') && document.getElementById('root').innerText.trim().length > 0)"
        ) { result ->
            if (result == "true" || splashCheckAttempts >= SPLASH_MAX_CHECKS) {
                splashContentReady = true
                dismissSplashAfterMinimumDuration()
            } else {
                webView.postDelayed({ checkWebContentReady() }, SPLASH_CHECK_INTERVAL_MS)
            }
        }
    }

    private fun dismissSplashAfterMinimumDuration() {
        if (!splashContentReady || splashOverlay == null) return
        val elapsed = SystemClock.elapsedRealtime() - splashShownAtMs
        val remaining = (SPLASH_MIN_DURATION_MS - elapsed).coerceAtLeast(0L)
        if (remaining == 0L) {
            hideSplashOverlay()
        } else {
            rootContainer.postDelayed({ dismissSplashAfterMinimumDuration() }, remaining)
        }
    }

    private fun hideSplashOverlay() {
        val overlay = splashOverlay ?: return
        val elapsed = SystemClock.elapsedRealtime() - splashShownAtMs
        if (elapsed < SPLASH_MIN_DURATION_MS) {
            splashContentReady = true
            rootContainer.postDelayed({ dismissSplashAfterMinimumDuration() }, SPLASH_MIN_DURATION_MS - elapsed)
            return
        }
        rootContainer.removeView(overlay)
        splashOverlay = null
    }

    private fun dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

    private fun restoreSavedZoom(view: WebView) {
        if (savedZoomRestoreAttempted) return
        savedZoomRestoreAttempted = true
        val savedScale = getSharedPreferences(ZOOM_PREFERENCES, MODE_PRIVATE)
            .getFloat(KEY_SAVED_WEBVIEW_SCALE, Float.NaN)
        val factor = WebViewZoomScalePolicy.zoomFactor(view.scale, savedScale) ?: return
        if (abs(factor - 1.0f) < 0.01f) return
        // Apply only after the packaged document has loaded. The page uses a
        // viewport meta tag, so zoomBy preserves the user scale where setInitialScale would not.
        view.post {
            if (!isFinishing && !isDestroyed) view.zoomBy(factor)
        }
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                if (::webView.isInitialized) touchStartScale = webView.scale
            }
            MotionEvent.ACTION_UP -> {
                if (::webView.isInitialized && touchStartScale.isFinite()) {
                    val startingScale = touchStartScale
                    webView.post {
                        val currentScale = webView.scale
                        if (WebViewZoomScalePolicy.isValidScale(currentScale) &&
                            abs(currentScale - startingScale) > 0.01f
                        ) {
                            getSharedPreferences(ZOOM_PREFERENCES, MODE_PRIVATE).edit {
                                putFloat(KEY_SAVED_WEBVIEW_SCALE, currentScale)
                            }
                        }
                    }
                }
                touchStartScale = Float.NaN
            }
            MotionEvent.ACTION_CANCEL -> touchStartScale = Float.NaN
        }
        return super.dispatchTouchEvent(event)
    }

    private fun probeMapRuntime(view: WebView) {
        // CI builds mount a clearly labelled Ethiopian test fixture. Probe the
        // real MapLibre renderer, OpenFreeMap vector sources/tiles, markers and
        // a real map zoom interaction without recording user or service data.
        val script = """
            (function poll(attempt) {
              const section = document.querySelector(".passenger-map");
              const status = section?.getAttribute("data-map-status") || "not-mounted";
              const styleLoaded = section?.getAttribute("data-map-style-loaded") === "true";
              const tilesLoaded = section?.getAttribute("data-map-vector-tiles-loaded") === "true";
              if ((section && status !== "loading" && styleLoaded && tilesLoaded) || attempt >= 100) {
                const markers = Array.from(section?.querySelectorAll(".maalenex-map-marker") || []);
                const before = Number(section?.getAttribute("data-map-interaction-count") || 0);
                if (status === "ready" && markers.length > 0) {
                  markers[0].click();
                  window.__maalenexMapSmoke?.zoomIn();
                  return waitForInteraction(before, 0);
                }
                return emit();
              }
              setTimeout(() => poll(attempt + 1), 500);
              function waitForInteraction(previous, interactionAttempt) {
                const current = Number(section?.getAttribute("data-map-interaction-count") || 0);
                const selected = section?.getAttribute("data-selected-location") || "";
                if ((current > previous && selected) || interactionAttempt >= 40) return emit();
                setTimeout(() => waitForInteraction(previous, interactionAttempt + 1), 250);
              }
              function emit() {
                const payload = {
                  schemaVersion: 3,
                  status,
                  mapLibreLoaded: Boolean(window.__maalenexMapSmoke),
                  mapCanvasPresent: Boolean(section?.querySelector(".maplibregl-canvas")),
                  styleLoaded: section?.getAttribute("data-map-style-loaded") === "true",
                  vectorSourceCount: Number(section?.getAttribute("data-map-vector-source-count") || 0),
                  vectorTilesLoaded: section?.getAttribute("data-map-vector-tiles-loaded") === "true",
                  markerCount: section?.querySelectorAll(".maalenex-map-marker").length || 0,
                  interactionCount: Number(section?.getAttribute("data-map-interaction-count") || 0),
                  selectedLocation: section?.getAttribute("data-selected-location") || "",
                  errorMessage: section?.getAttribute("data-map-error") || ""
                };
                console.log("WEBVIEW_MAP_RUNTIME_JSON " + JSON.stringify(payload));
              }
            })(0);
        """.trimIndent()
        view.evaluateJavascript(script, null)
    }

    private fun logDecodedProbe(callbackValue: String?) {
        try {
            require(!callbackValue.isNullOrBlank() && callbackValue != "null") {
                "empty evaluateJavascript callback"
            }

            // evaluateJavascript returns a JSON-encoded string. Decode that outer
            // JSON value first; the resulting string is the actual page JSON.
            val outer = JSONTokener(callbackValue)
            val decoded = outer.nextValue() as? String
                ?: error("evaluateJavascript result was not a JSON string")
            require(outer.nextClean() == '\u0000') { "trailing data in callback result" }

            // Parse and validate the decoded page JSON without coercing types.
            val inner = JSONTokener(decoded)
            val probe = inner.nextValue() as? JSONObject
                ?: error("probe payload was not a JSON object")
            require(inner.nextClean() == '\u0000') { "trailing data in probe payload" }

            val expectedKeys = setOf(
                "schemaVersion", "readyState", "title", "rootPresent", "rootTextLength"
            )
            val actualKeys = mutableSetOf<String>()
            val keys = probe.keys()
            while (keys.hasNext()) actualKeys.add(keys.next())
            require(actualKeys == expectedKeys) { "probe schema keys did not match" }

            val schemaVersion = probe.opt("schemaVersion")
            require(schemaVersion is Number && schemaVersion.toDouble() == 1.0) {
                "unsupported probe schema"
            }
            require(probe.opt("readyState") is String) { "readyState was not a string" }
            require(probe.opt("title") is String) { "title was not a string" }
            require(probe.opt("rootPresent") is Boolean) { "rootPresent was not a boolean" }
            val rootTextLength = probe.opt("rootTextLength")
            require(
                rootTextLength is Number &&
                    rootTextLength.toDouble().isFinite() &&
                    rootTextLength.toDouble() >= 0.0 &&
                    rootTextLength.toDouble() % 1.0 == 0.0
            ) { "rootTextLength was not a non-negative integer" }

            // Log the decoded JSON string unchanged; CI parses this exact record.
            android.util.Log.i(TAG, "WEBVIEW_JS_PROBE_JSON $decoded")
        } catch (error: Exception) {
            android.util.Log.e(
                TAG,
                "WEBVIEW_JS_PROBE_DECODE_FAILED ${error.javaClass.simpleName}"
            )
        }
    }

    private fun hasLocationPermission(): Boolean =
        WebViewGeolocationPolicy.hasLocationPermission(
            checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED,
            checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        )

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != LOCATION_PERMISSION_REQUEST) return
        val origin = pendingGeolocationOrigin
        val callback = pendingGeolocationCallback
        pendingGeolocationOrigin = null
        pendingGeolocationCallback = null
        if (origin != null && callback != null) {
            callback.invoke(origin, grantResults.any { it == PackageManager.PERMISSION_GRANTED }, false)
        }
    }

    @Deprecated("Use system back navigation on newer Android versions")
    override fun onBackPressed() {
        if (webView.canGoBack()) webView.goBack() else super.onBackPressed()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putInt(KEY_RENDERER_RECOVERY_ATTEMPTS, rendererRecoveryAttempts)
        super.onSaveInstanceState(outState)
    }

    override fun onDestroy() {
        pendingGeolocationCallback?.invoke(pendingGeolocationOrigin, false, false)
        pendingGeolocationCallback = null
        pendingGeolocationOrigin = null
        if (::webView.isInitialized) {
            (webView.parent as? ViewGroup)?.removeView(webView)
            webView.destroy()
        }
        super.onDestroy()
    }

    private companion object {
        const val TAG = "MaaleNexWebView"
        const val LOCATION_PERMISSION_REQUEST = 6402
        const val SPLASH_MIN_DURATION_MS = 5000L
        const val SPLASH_MAX_WAIT_MS = 12000L
        const val SPLASH_CHECK_INTERVAL_MS = 100L
        const val SPLASH_MAX_CHECKS = 40
        const val MAX_RENDERER_RECOVERY_ATTEMPTS = 1
        const val KEY_RENDERER_RECOVERY_ATTEMPTS = "webview_renderer_recovery_attempts"
        const val APP_ENTRY_URL = "https://appassets.androidplatform.net/assets/www/index.html"
        const val ZOOM_PREFERENCES = "webview_preferences"
        const val KEY_SAVED_WEBVIEW_SCALE = "saved_scale"
    }
}
