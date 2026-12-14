package eu.kanade.tachiyomi.ui.main

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class LaunchSplashPolicyTest {

    @Test
    fun ordinaryLauncherIntentCompletesStartup() {
        val ready = completeInitialLaunch(handleIntent = { false }, resetIncognito = {})
        assertTrue(ready)
        assertFalse(shouldKeepLaunchSplash(ready, 501L))
    }

    @Test
    fun handledShortcutStillCompletesStartup() {
        val ready = completeInitialLaunch(handleIntent = { true }, resetIncognito = {})
        assertTrue(ready)
        assertFalse(shouldKeepLaunchSplash(ready, 501L))
    }

    @Test
    fun startupActionsKeepTheirOrder() {
        val events = mutableListOf<String>()
        val ready = completeInitialLaunch(
            handleIntent = {
                events += "intent"
                false
            },
            resetIncognito = { events += "reset" },
        )
        assertTrue(ready)
        assertEquals(listOf("intent", "reset"), events)
    }

    @Test
    fun initializationErrorsAreNotSilentlySwallowed() {
        assertThrows(IllegalStateException::class.java) {
            completeInitialLaunch(handleIntent = { error("intent failed") }, resetIncognito = {})
        }
        assertThrows(IllegalStateException::class.java) {
            completeInitialLaunch(handleIntent = { true }, resetIncognito = { error("reset failed") })
        }
    }

    @Test
    fun retainsMinimumSplashDuration() {
        assertTrue(shouldKeepLaunchSplash(ready = true, elapsedMillis = 0L))
        assertTrue(shouldKeepLaunchSplash(ready = true, elapsedMillis = 500L))
        assertFalse(shouldKeepLaunchSplash(ready = true, elapsedMillis = 501L))
    }

    @Test
    fun retainsMaximumWaitIfStartupIsNotReady() {
        assertTrue(shouldKeepLaunchSplash(ready = false, elapsedMillis = 501L))
        assertTrue(shouldKeepLaunchSplash(ready = false, elapsedMillis = 5_000L))
        assertFalse(shouldKeepLaunchSplash(ready = false, elapsedMillis = 5_001L))
    }
}
