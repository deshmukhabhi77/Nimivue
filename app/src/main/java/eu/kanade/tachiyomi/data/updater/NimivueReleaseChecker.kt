package eu.kanade.tachiyomi.data.updater

import eu.kanade.tachiyomi.network.await
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Checks the independent release listing on demand only.
 * Does not download, execute, or install APKs. Never follows API-provided URLs.
 */
internal object NimivueReleaseChecker {
    const val RELEASES_URL = "https://github.com/deshmukhabhi77/Nimivue/releases"
    private const val API_URL = "https://api.github.com/repos/deshmukhabhi77/Nimivue/releases/latest"
    private const val MAX_RESPONSE_BYTES = 512L * 1024L

    private val client by lazy {
        OkHttpClient.Builder()
            .callTimeout(15, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .build()
    }

    suspend fun check(installedVersion: String, beta: Boolean): Status = withContext(Dispatchers.IO) {
        try {
            val request = Request.Builder()
                .url(API_URL)
                .header("Accept", "application/vnd.github+json")
                .header("User-Agent", "Nimivue-release-check")
                .build()
            client.newCall(request).await().use { response ->
                if (response.code == 404) return@withContext Status.NoRelease
                check(response.isSuccessful)
                val source = response.body.source()
                check(!source.request(MAX_RESPONSE_BYTES + 1L))
                val release = JSONObject(source.readUtf8())
                if (release.optBoolean("draft", true) || release.optBoolean("prerelease", true)) {
                    return@withContext Status.NoRelease
                }
                val tag = release.optString("tag_name")
                val version = NimivueVersion.fromTag(tag) ?: return@withContext Status.NoRelease
                val assets = release.optJSONArray("assets") ?: return@withContext Status.NoRelease
                val names = (0 until assets.length()).mapNotNull {
                    assets.optJSONObject(it)?.optString("name")
                }.toSet()
                val hasApk = listOf("arm64-v8a", "universal").any { "nimivue-$version-$it.apk" in names }
                if (!hasApk || "SIGNING.txt" !in names || "SHA256SUMS.txt" !in names) {
                    return@withContext Status.NoRelease
                }
                compareReleaseVersion(installedVersion, beta, version)
            }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            Status.Failed
        }
    }

    internal fun compareReleaseVersion(installedVersion: String, beta: Boolean, version: NimivueVersion): Status {
        val current = NimivueVersion.parse(installedVersion.substringBefore('-')) ?: return Status.Failed
        return if (version > current || (beta && version == current)) {
            Status.Available(version.toString(), "$RELEASES_URL/tag/nimivue-v$version")
        } else {
            Status.Current
        }
    }

    sealed interface Status {
        data object Checking : Status
        data object NoRelease : Status
        data object Current : Status
        data object Failed : Status
        data class Available(val version: String, val releaseUrl: String) : Status
    }
}

internal data class NimivueVersion(
    val major: Int,
    val minor: Int,
    val patch: Int,
) : Comparable<NimivueVersion> {
    override fun compareTo(other: NimivueVersion): Int =
        compareValuesBy(this, other, NimivueVersion::major, NimivueVersion::minor, NimivueVersion::patch)

    override fun toString() = "$major.$minor.$patch"

    companion object {
        private val pattern = Regex("""(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})""")

        fun parse(value: String): NimivueVersion? {
            val match = pattern.matchEntire(value) ?: return null
            val (major, minor, patch) = match.destructured
            return NimivueVersion(major.toInt(), minor.toInt(), patch.toInt())
        }

        fun fromTag(tag: String): NimivueVersion? {
            if (!tag.startsWith("nimivue-v")) return null
            return parse(tag.removePrefix("nimivue-v"))
        }
    }
}
