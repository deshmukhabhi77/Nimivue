package eu.kanade.tachiyomi.data.updater

import eu.kanade.tachiyomi.data.updater.NimivueReleaseChecker.Status
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class NimivueReleasePolicyTest {

    private val version = NimivueVersion(1, 2, 0)

    @Test
    fun newerReleaseUsesOnlyOfficialReleasePage() {
        assertEquals(
            Status.Available("1.2.0", "${NimivueReleaseChecker.RELEASES_URL}/tag/nimivue-v1.2.0"),
            NimivueReleaseChecker.compareReleaseVersion("1.1.0", false, version),
        )
    }

    @Test
    fun sameStableVersionIsCurrent() {
        assertEquals(Status.Current, NimivueReleaseChecker.compareReleaseVersion("1.2.0", false, version))
    }

    @Test
    fun equalBetaVersionOffersStableRelease() {
        assertEquals(
            Status.Available("1.2.0", "${NimivueReleaseChecker.RELEASES_URL}/tag/nimivue-v1.2.0"),
            NimivueReleaseChecker.compareReleaseVersion("1.2.0-beta.19", true, version),
        )
    }

    @Test
    fun olderReleaseIsNotOffered() {
        assertEquals(Status.Current, NimivueReleaseChecker.compareReleaseVersion("1.3.0", true, version))
    }

    @Test
    fun invalidInstalledVersionFailsClosed() {
        assertEquals(Status.Failed, NimivueReleaseChecker.compareReleaseVersion("unknown", false, version))
    }
}
