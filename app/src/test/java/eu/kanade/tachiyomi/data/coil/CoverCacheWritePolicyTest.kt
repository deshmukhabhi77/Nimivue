package eu.kanade.tachiyomi.data.coil

import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class CoverCacheWritePolicyTest {

    @Test
    fun enabledPolicyWithTargetPermitsWrites() {
        assertTrue(canWriteCoverCache(writeEnabled = true, hasTarget = true))
    }

    @Test
    fun disabledPolicyNeverPromotesOrWrites() {
        assertFalse(canWriteCoverCache(writeEnabled = false, hasTarget = true))
        assertFalse(canWriteCoverCache(writeEnabled = false, hasTarget = false))
    }

    @Test
    fun missingTargetDoesNotPermitWrites() {
        assertFalse(canWriteCoverCache(writeEnabled = true, hasTarget = false))
    }
}
