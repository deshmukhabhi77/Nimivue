package eu.kanade.tachiyomi.data.updater

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class NimivueVersionTest {
    @Test
    fun comparesNumericVersions() {
        assertTrue(NimivueVersion(1, 10, 0) > NimivueVersion(1, 9, 9))
        assertTrue(NimivueVersion(2, 0, 0) > NimivueVersion(1, 99, 99))
        assertEquals(NimivueVersion(1, 0, 0), NimivueVersion.fromTag("nimivue-v1.0.0"))
    }

    @Test
    fun rejectsOtherChannelsAndMalformedTags() {
        listOf(
            "lab-optimized-10-1",
            "v1.0.0",
            "nimivue-v1.0.0-beta",
            "nimivue-v1.0.0/../../",
            "nimivue-v01.0.0",
            "nimivue-v99999999999.0.0",
            "nimivue-v1.0",
        ).forEach { assertNull(NimivueVersion.fromTag(it)) }
    }
}
