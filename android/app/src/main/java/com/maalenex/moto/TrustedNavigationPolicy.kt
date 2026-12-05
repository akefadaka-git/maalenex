package com.maalenex.moto

import java.net.URI

/**
 * Exact top-level document boundary for the packaged WebView application.
 *
 * This accepts only the packaged document and a small, explicit set of SPA route
 * fragments. Query strings, external hosts, alternate paths and encoded paths fail closed.
 */
internal object TrustedNavigationPolicy {
    private const val TRUSTED_HOST = "appassets.androidplatform.net"
    private const val TRUSTED_DOCUMENT_PATH = "/assets/www/index.html"
    private val TRUSTED_ROUTE_FRAGMENTS = setOf("/", "/map", "/map/internal", "/account", "/notifications", "main-content")

    fun isTrustedDocumentUrl(rawUrl: String): Boolean {
        val uri = try {
            URI(rawUrl)
        } catch (_: Exception) {
            return false
        }

        if (!uri.isAbsolute || uri.isOpaque) return false
        if (!uri.scheme.equals("https", ignoreCase = true)) return false
        if (!TRUSTED_HOST.equals(uri.host, ignoreCase = true)) return false
        if (uri.rawUserInfo != null) return false
        if (uri.port != -1 && uri.port != 443) return false

        val authority = uri.rawAuthority ?: return false
        if (!authority.equals(TRUSTED_HOST, ignoreCase = true) &&
            !authority.equals("$TRUSTED_HOST:443", ignoreCase = true)
        ) return false

        // The packaged SPA routes within the same trusted document using only
        // these fixed fragments; no query parameters or arbitrary fragments pass.
        if (uri.rawQuery != null) return false
        val routeFragment = uri.rawFragment
        if (routeFragment != null && routeFragment !in TRUSTED_ROUTE_FRAGMENTS) return false

        val path = uri.rawPath ?: return false
        if (path != TRUSTED_DOCUMENT_PATH) return false
        if ('%' in path || '\\' in path || "//" in path) return false
        if (path.split('/').any { it == "." || it == ".." }) return false

        return true
    }
}
