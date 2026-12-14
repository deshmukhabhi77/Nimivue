package eu.kanade.tachiyomi.ui.main

private const val SPLASH_MIN_DURATION = 500L
private const val SPLASH_MAX_DURATION = 5_000L

/**
 * Handling a special intent is optional. A normal launcher intent returning false
 * still completes startup once the initial preference reset has finished.
 */
internal inline fun completeInitialLaunch(
    handleIntent: () -> Boolean,
    resetIncognito: () -> Unit,
): Boolean {
    handleIntent()
    resetIncognito()
    return true
}

internal fun shouldKeepLaunchSplash(ready: Boolean, elapsedMillis: Long): Boolean {
    return elapsedMillis <= SPLASH_MIN_DURATION || (!ready && elapsedMillis <= SPLASH_MAX_DURATION)
}
