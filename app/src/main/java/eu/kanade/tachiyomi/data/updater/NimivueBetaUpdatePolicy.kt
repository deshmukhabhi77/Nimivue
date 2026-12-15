package eu.kanade.tachiyomi.data.updater

import okhttp3.HttpUrl

internal object NimivueBetaUpdatePolicy {
    const val PACKAGE_NAME = "com.dhiyugata.nimivue.beta"
    const val CERT_SHA256 = "9920ebb17fcad8b086b7f1d482c67d8878de7db69aacc4adfa37f2b76b45b33c"
    const val MAX_APK_BYTES = 300L * 1024L * 1024L
    const val MIN_VERSION = 1022
    const val REPOSITORY = "deshmukhabhi77/Nimivue"
    const val RELEASES_API = "https://api.github.com/repos/$REPOSITORY/releases"

    private val tagPattern = Regex("nimivue-beta-([1-9][0-9]{0,9})")
    private val digestPattern = Regex("sha256:([a-f0-9]{64})")
    private val abis = setOf("arm64-v8a", "armeabi-v7a", "x86_64", "x86")
    private val downloadHosts = setOf(
        "github.com",
        "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    )

    fun versionFromTag(tag: String): Int? {
        val version = tagPattern.matchEntire(tag)?.groupValues?.get(1)?.toIntOrNull() ?: return null
        return version.takeIf { it in MIN_VERSION..2_100_000_000 }
    }

    fun tag(version: Int): String = "nimivue-beta-$version"

    fun assetNames(deviceAbis: List<String>): List<String> {
        return (deviceAbis.filter { it in abis }.distinct() + "universal").map { "nimivue-$it-beta.apk" }
    }

    fun sha256FromDigest(digest: String): String? = digestPattern.matchEntire(digest)?.groupValues?.get(1)

    fun validSize(size: Long): Boolean = size in 1..MAX_APK_BYTES

    fun allowedDownloadHost(url: HttpUrl): Boolean {
        return url.isHttps &&
            url.port == 443 &&
            url.username.isEmpty() &&
            url.password.isEmpty() &&
            url.host in downloadHosts
    }

    fun archiveMatches(
        installedVersion: Long,
        expectedVersion: Int,
        archivePackage: String?,
        archiveVersion: Long,
        signerHashes: List<String>,
        debuggable: Boolean,
    ): Boolean {
        return expectedVersion >= MIN_VERSION &&
            expectedVersion.toLong() > installedVersion &&
            archivePackage == PACKAGE_NAME &&
            archiveVersion == expectedVersion.toLong() &&
            signerHashes == listOf(CERT_SHA256) &&
            !debuggable
    }
}

internal data class NimivueBetaUpdate(
    val versionCode: Int,
    val assetName: String,
    val size: Long,
    val sha256: String,
) {
    val url: String
        get() = "https://github.com/${NimivueBetaUpdatePolicy.REPOSITORY}/releases/download/" +
            "${NimivueBetaUpdatePolicy.tag(versionCode)}/$assetName"
}
