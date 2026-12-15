package eu.kanade.tachiyomi.extension

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class IndependentExtensionChecksTest {

    @Test
    fun bothChecksRunNormally() = runTest {
        val calls = mutableListOf<String>()
        runIndependentExtensionChecks(
            checkAnime = { calls += "anime" },
            checkManga = { calls += "manga" },
            reportFailure = { error("Unexpected error") },
        )
        assertEquals(listOf("anime", "manga"), calls)
    }

    @Test
    fun animeFailureDoesNotSkipManga() = runTest {
        val calls = mutableListOf<String>()
        val failure = IllegalStateException("anime failed")
        runIndependentExtensionChecks(
            checkAnime = { throw failure },
            checkManga = { calls += "manga" },
            reportFailure = { calls += it.message.orEmpty() },
        )
        assertEquals(listOf("anime failed", "manga"), calls)
    }

    @Test
    fun cancellationStopsBothChecks() = runTest {
        var mangaCalled = false
        var cancelled = false
        try {
            runIndependentExtensionChecks(
                checkAnime = { throw CancellationException("cancelled") },
                checkManga = { mangaCalled = true },
                reportFailure = { error("Cancellation must not be swallowed") },
            )
        } catch (_: CancellationException) {
            cancelled = true
        }
        assertTrue(cancelled)
        assertFalse(mangaCalled)
    }
}
