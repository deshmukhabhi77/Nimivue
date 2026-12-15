package eu.kanade.tachiyomi.data.updater

import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertNull
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class NimivueBetaUpdatePolicyTest {

    @Test
    fun betaTagsUseStrictIncreasingVersionCodes() {
        assertEquals(1023, NimivueBetaUpdatePolicy.versionFromTag("nimivue-beta-1023"))
        assertNull(NimivueBetaUpdatePolicy.versionFromTag("nimivue-beta-1021"))
        assertNull(NimivueBetaUpdatePolicy.versionFromTag("nimivue-v1.0.0"))
        assertNull(NimivueBetaUpdatePolicy.versionFromTag("nimivue-beta-01023"))
        assertNull(NimivueBetaUpdatePolicy.versionFromTag("nimivue-beta-9999999999"))
        assertNull(NimivueBetaUpdatePolicy.versionFromTag("nimivue-beta-1023/other"))
    }

    @Test
    fun selectsCompatibleAbiBeforeUniversal() {
        assertEquals(
            listOf("nimivue-arm64-v8a-beta.apk", "nimivue-armeabi-v7a-beta.apk", "nimivue-universal-beta.apk"),
            NimivueBetaUpdatePolicy.assetNames(listOf("arm64-v8a", "armeabi-v7a", "arm64-v8a", "../wrong")),
        )
        assertEquals(listOf("nimivue-universal-beta.apk"), NimivueBetaUpdatePolicy.assetNames(emptyList()))
    }

    @Test
    fun acceptsOnlyExactSha256AndBoundedAssetSize() {
        val digest = "ab".repeat(32)
        assertEquals(digest, NimivueBetaUpdatePolicy.sha256FromDigest("sha256:$digest"))
        assertNull(NimivueBetaUpdatePolicy.sha256FromDigest("md5:$digest"))
        assertNull(NimivueBetaUpdatePolicy.sha256FromDigest("sha256:123"))
        assertFalse(NimivueBetaUpdatePolicy.validSize(0))
        assertTrue(NimivueBetaUpdatePolicy.validSize(NimivueBetaUpdatePolicy.MAX_APK_BYTES))
        assertFalse(NimivueBetaUpdatePolicy.validSize(NimivueBetaUpdatePolicy.MAX_APK_BYTES + 1))
    }

    @Test
    fun downloadRedirectsAreRestrictedToHttpsAndKnownGithubHosts() {
        val allowed = listOf(
            "https://github.com/deshmukhabhi77/Nimivue/releases/download/beta.apk",
            "https://release-assets.githubusercontent.com/file?token=example",
            "https://objects.githubusercontent.com/file",
        )
        val blocked = listOf(
            "http://github.com/file",
            "https://github.com.evil.example/file",
            "https://github.com@evil.example/file",
            "https://user@github.com/file",
            "https://github.com:444/file",
        )
        assertTrue(allowed.all { NimivueBetaUpdatePolicy.allowedDownloadHost(it.toHttpUrl()) })
        assertTrue(blocked.none { NimivueBetaUpdatePolicy.allowedDownloadHost(it.toHttpUrl()) })
    }

    @Test
    fun onlyExpectedBetaPackageVersionAndSignerPassArchivePolicy() {
        val policy = NimivueBetaUpdatePolicy
        val cert = listOf(policy.CERT_SHA256)
        assertTrue(policy.archiveMatches(1022, 1023, policy.PACKAGE_NAME, 1023, cert, false))
        assertFalse(policy.archiveMatches(1023, 1023, policy.PACKAGE_NAME, 1023, cert, false))
        assertFalse(policy.archiveMatches(1024, 1023, policy.PACKAGE_NAME, 1023, cert, false))
        assertFalse(policy.archiveMatches(1022, 1023, "com.dhiyugata.nimivue", 1023, cert, false))
        assertFalse(policy.archiveMatches(1022, 1023, policy.PACKAGE_NAME, 1024, cert, false))
        assertFalse(policy.archiveMatches(1022, 1023, policy.PACKAGE_NAME, 1023, listOf("other"), false))
        assertFalse(policy.archiveMatches(1022, 1023, policy.PACKAGE_NAME, 1023, cert + "other", false))
        assertFalse(policy.archiveMatches(1022, 1023, policy.PACKAGE_NAME, 1023, cert, true))
    }

    @Test
    fun downloadUrlIsDerivedFromFixedRepositoryAndTag() {
        val update = NimivueBetaUpdate(1023, "nimivue-arm64-v8a-beta.apk", 1, "ab".repeat(32))
        val path = "https://github.com/deshmukhabhi77/Nimivue/releases/download/nimivue-beta-1023/"
        assertEquals(path + "nimivue-arm64-v8a-beta.apk", update.url)
    }
}
