package eu.kanade.tachiyomi.data.updater

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import androidx.core.net.toUri
import eu.kanade.tachiyomi.BuildConfig
import eu.kanade.tachiyomi.network.await
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

internal object NimivueBetaUpdateClient {
    private const val MAX_METADATA_BYTES = 2L * 1024L * 1024L
    private const val APK_MIME = "application/vnd.android.package-archive"

    val enabled: Boolean
        get() = BuildConfig.APPLICATION_ID == NimivueBetaUpdatePolicy.PACKAGE_NAME && !BuildConfig.DEBUG

    private val metadataClient by lazy {
        OkHttpClient.Builder()
            .callTimeout(20, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .build()
    }

    private val downloadClient by lazy {
        metadataClient.newBuilder()
            .callTimeout(8, TimeUnit.MINUTES)
            .readTimeout(45, TimeUnit.SECONDS)
            .build()
    }

    suspend fun findLatest(context: Context): NimivueBetaUpdate? = withContext(Dispatchers.IO) {
        val installedVersion = verifyInstalled(context)
        val json = checkNotNull(readMetadata("${NimivueBetaUpdatePolicy.RELEASES_API}?per_page=30"))
        val releases = JSONArray(json)
        (0 until releases.length()).mapNotNull { index ->
            releases.optJSONObject(index)?.let { parseRelease(it, installedVersion) }
        }.maxByOrNull { it.versionCode }
    }

    suspend fun findVersion(context: Context, versionCode: Int): NimivueBetaUpdate? = withContext(Dispatchers.IO) {
        val installedVersion = verifyInstalled(context)
        if (versionCode < NimivueBetaUpdatePolicy.MIN_VERSION || versionCode <= installedVersion) {
            return@withContext null
        }
        val tag = NimivueBetaUpdatePolicy.tag(versionCode)
        val json = readMetadata("${NimivueBetaUpdatePolicy.RELEASES_API}/tags/$tag") ?: return@withContext null
        parseRelease(JSONObject(json), installedVersion)?.takeIf { it.versionCode == versionCode }
    }

    private suspend fun readMetadata(url: String): String? {
        val request = Request.Builder()
            .url(url)
            .header("Accept", "application/vnd.github+json")
            .header("User-Agent", "Nimivue-beta-update")
            .build()
        return metadataClient.newCall(request).await().use { response ->
            if (response.code == 404) return@use null
            check(response.isSuccessful)
            val source = response.body.source()
            check(!source.request(MAX_METADATA_BYTES + 1))
            source.readUtf8()
        }
    }

    private fun parseRelease(release: JSONObject, installedVersion: Long): NimivueBetaUpdate? {
        if (release.optBoolean("draft", true) || !release.optBoolean("prerelease", false)) return null
        val version = NimivueBetaUpdatePolicy.versionFromTag(release.optString("tag_name")) ?: return null
        if (version <= installedVersion) return null
        val assets = release.optJSONArray("assets") ?: return null
        val names = NimivueBetaUpdatePolicy.assetNames(Build.SUPPORTED_ABIS.toList())
        for (name in names) {
            val matching = (0 until assets.length()).mapNotNull { assets.optJSONObject(it) }
                .filter { it.optString("name") == name }
            val asset = matching.singleOrNull() ?: continue
            if (asset.optString("state") != "uploaded") continue
            val size = asset.optLong("size", -1L)
            if (!NimivueBetaUpdatePolicy.validSize(size)) continue
            val digest = NimivueBetaUpdatePolicy.sha256FromDigest(asset.optString("digest")) ?: continue
            return NimivueBetaUpdate(version, name, size, digest)
        }
        return null
    }

    private fun updateFile(context: Context, update: NimivueBetaUpdate): File {
        val directory = File(context.cacheDir, "nimivue-beta-updates")
        return File(directory, "beta-${update.versionCode}-${update.sha256}.apk")
    }

    fun hasDownloaded(context: Context, update: NimivueBetaUpdate): Boolean {
        val file = updateFile(context, update)
        return file.isFile && file.length() == update.size
    }

    suspend fun download(
        context: Context,
        update: NimivueBetaUpdate,
        progress: suspend (Int) -> Unit,
    ): File = withContext(Dispatchers.IO) {
        verifyInstalled(context)
        val destination = updateFile(context, update)
        val directory = checkNotNull(destination.parentFile)
        check(directory.isDirectory || directory.mkdirs())
        if (hasDownloaded(context, update)) {
            if (verified(context, update, destination)) return@withContext destination
            check(destination.delete())
        }
        val partial = File.createTempFile("beta-part-", ".apk", directory)
        try {
            val digest = MessageDigest.getInstance("SHA-256")
            var total = 0L
            var lastProgress = -5
            openDownload(update.url).use { response ->
                check(response.isSuccessful)
                response.body.byteStream().use { input ->
                    partial.outputStream().buffered().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            currentCoroutineContext().ensureActive()
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            check(total <= update.size)
                            output.write(buffer, 0, count)
                            digest.update(buffer, 0, count)
                            val percent = (total * 100 / update.size).toInt()
                            if (percent >= lastProgress + 5) {
                                lastProgress = percent
                                progress(percent.coerceAtMost(99))
                            }
                        }
                    }
                }
            }
            check(total == update.size)
            check(digest.digest().toHex() == update.sha256)
            check(archiveMatches(context, update, partial))
            check(partial.renameTo(destination))
            progress(100)
            destination
        } finally {
            partial.delete()
        }
    }

    private suspend fun openDownload(initialUrl: String): Response {
        var url = initialUrl.toHttpUrl()
        repeat(5) {
            check(NimivueBetaUpdatePolicy.allowedDownloadHost(url))
            val request = Request.Builder()
                .url(url)
                .header("User-Agent", "Nimivue-beta-update")
                .build()
            val response = downloadClient.newCall(request).await()
            if (response.code !in listOf(301, 302, 303, 307, 308)) return response
            response.use {
                val location = checkNotNull(it.header("Location"))
                url = checkNotNull(url.resolve(location))
            }
        }
        error("Too many APK download redirects")
    }

    suspend fun install(context: Context, update: NimivueBetaUpdate) {
        val file = withContext(Dispatchers.IO) {
            updateFile(context, update).also { check(verified(context, update, it)) }
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !context.packageManager.canRequestPackageInstalls()) {
            context.startActivity(
                Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, "package:${context.packageName}".toUri())
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
            return
        }
        context.startActivity(installIntent(context, file))
    }

    fun installIntent(context: Context, file: File): Intent {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.provider", file)
        return Intent(Intent.ACTION_VIEW)
            .setDataAndType(uri, APK_MIME)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }

    private suspend fun verified(context: Context, update: NimivueBetaUpdate, file: File): Boolean {
        if (!file.isFile || file.length() != update.size) return false
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().buffered().use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                currentCoroutineContext().ensureActive()
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return digest.digest().toHex() == update.sha256 && archiveMatches(context, update, file)
    }

    @Suppress("DEPRECATION")
    private fun signingFlags(): Int {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            PackageManager.GET_SIGNING_CERTIFICATES
        } else {
            PackageManager.GET_SIGNATURES
        }
    }

    @Suppress("DEPRECATION")
    private fun signerHashes(info: PackageInfo): List<String> {
        val signatures = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            info.signingInfo?.apkContentsSigners
        } else {
            info.signatures
        }
        return signatures.orEmpty().map { MessageDigest.getInstance("SHA-256").digest(it.toByteArray()).toHex() }
    }

    @SuppressLint("PackageManagerGetSignatures")
    @Suppress("DEPRECATION")
    private fun verifyInstalled(context: Context): Long {
        check(enabled && context.packageName == NimivueBetaUpdatePolicy.PACKAGE_NAME)
        val info = context.packageManager.getPackageInfo(context.packageName, signingFlags())
        check(signerHashes(info) == listOf(NimivueBetaUpdatePolicy.CERT_SHA256))
        return PackageInfoCompat.getLongVersionCode(info)
    }

    @SuppressLint("PackageManagerGetSignatures")
    @Suppress("DEPRECATION")
    private fun archiveMatches(context: Context, update: NimivueBetaUpdate, file: File): Boolean {
        val info = context.packageManager.getPackageArchiveInfo(file.absolutePath, signingFlags()) ?: return false
        val application = info.applicationInfo ?: return false
        return NimivueBetaUpdatePolicy.archiveMatches(
            installedVersion = verifyInstalled(context),
            expectedVersion = update.versionCode,
            archivePackage = info.packageName,
            archiveVersion = PackageInfoCompat.getLongVersionCode(info),
            signerHashes = signerHashes(info),
            debuggable = application.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0,
        )
    }

    private fun ByteArray.toHex(): String = joinToString("") { "%02x".format(it.toInt() and 0xff) }
}
