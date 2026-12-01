package eu.kanade.tachiyomi.ui.library.anime

import android.content.Context
import android.util.AtomicFile
import eu.kanade.tachiyomi.animesource.model.AnimeUpdateStrategy
import eu.kanade.tachiyomi.animesource.model.FetchType
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import tachiyomi.domain.entries.anime.model.Anime
import java.io.File

/**
 * Small, private, evictable catalogue snapshots. No favorites, viewing history, stream
 * URLs, or extension-specific memo data are stored here. Normal image caching is reused.
 * All reads and writes must run on the IO dispatcher.
 */
internal class AnimeDiscoveryCache(context: Context) {
    private val directory = File(context.cacheDir, "lab-discovery-v1")
    private val json = Json { ignoreUnknownKeys = true }

    fun read(sourceId: Long): AnimeDiscoveryScreenModel.State? {
        val file = File(directory, "$sourceId.json")
        if (!file.exists() || file.length() > MAX_FILE_BYTES) return null
        return runCatching {
            val snapshot = json.decodeFromString(Snapshot.serializer(), AtomicFile(file).readFully().decodeToString())
            val age = System.currentTimeMillis() - snapshot.loadedAt
            if (snapshot.sourceId != sourceId || age !in 0L..MAX_AGE_MS) {
                AtomicFile(file).delete()
                return null
            }
            AnimeDiscoveryScreenModel.State(
                sourceId = sourceId,
                sourceName = snapshot.sourceName,
                popular = snapshot.popular.take(MAX_ENTRIES).map { it.toAnime(sourceId) },
                latest = snapshot.latest.take(MAX_ENTRIES).map { it.toAnime(sourceId) },
                trending = snapshot.trending.take(MAX_ENTRIES).map { it.toAnime(sourceId) },
                availableGenres = snapshot.availableGenres.take(32),
                loadedAt = snapshot.loadedAt,
                loading = false,
                fromCache = true,
            )
        }.getOrNull()
    }

    fun write(state: AnimeDiscoveryScreenModel.State) {
        val sourceName = state.sourceName ?: return
        runCatching {
            directory.mkdirs()
            val snapshot = Snapshot(
                sourceId = state.sourceId,
                sourceName = sourceName,
                loadedAt = state.loadedAt,
                popular = state.popular.take(MAX_ENTRIES).map { CachedAnime.from(it) },
                latest = state.latest.take(MAX_ENTRIES).map { CachedAnime.from(it) },
                trending = state.trending.take(MAX_ENTRIES).map { CachedAnime.from(it) },
                availableGenres = state.availableGenres.take(32),
            )
            val bytes = json.encodeToString(Snapshot.serializer(), snapshot).encodeToByteArray()
            if (bytes.size > MAX_FILE_BYTES) return
            val file = AtomicFile(File(directory, "${state.sourceId}.json"))
            val stream = file.startWrite()
            try {
                stream.write(bytes)
                file.finishWrite(stream)
            } catch (e: Exception) {
                file.failWrite(stream)
                throw e
            }
            directory.listFiles()
                .orEmpty()
                .filter { it.extension == "json" }
                .sortedByDescending { it.lastModified() }
                .drop(MAX_SOURCES)
                .forEach { AtomicFile(it).delete() }
        }
    }

    @Serializable
    private data class Snapshot(
        val sourceId: Long,
        val sourceName: String,
        val loadedAt: Long,
        val popular: List<CachedAnime>,
        val latest: List<CachedAnime>,
        val trending: List<CachedAnime>,
        val availableGenres: List<String> = emptyList(),
    )

    @Serializable
    private data class CachedAnime(
        val url: String,
        val title: String,
        val genre: List<String>?,
        val thumbnailUrl: String?,
        val backgroundUrl: String?,
        val status: Long,
        val fetchType: String,
        val updateStrategy: String,
        val seasonNumber: Double,
    ) {
        fun toAnime(sourceId: Long): Anime = Anime.create().copy(
            source = sourceId,
            url = url,
            title = title,
            genre = genre,
            thumbnailUrl = thumbnailUrl,
            backgroundUrl = backgroundUrl,
            status = status,
            fetchType = FetchType.valueOf(fetchType),
            updateStrategy = AnimeUpdateStrategy.valueOf(updateStrategy),
            seasonNumber = seasonNumber,
            // Cached catalogue metadata is not a fully initialized entry.
            initialized = false,
        )

        companion object {
            fun from(anime: Anime): CachedAnime = CachedAnime(
                url = anime.url,
                title = anime.title,
                genre = anime.genre,
                thumbnailUrl = anime.thumbnailUrl,
                backgroundUrl = anime.backgroundUrl,
                status = anime.status,
                fetchType = anime.fetchType.name,
                updateStrategy = anime.updateStrategy.name,
                seasonNumber = anime.seasonNumber,
            )
        }
    }

    companion object {
        private const val MAX_ENTRIES = 12
        private const val MAX_SOURCES = 8
        private const val MAX_FILE_BYTES = 1024 * 1024
        private const val MAX_AGE_MS = 7 * 24 * 60 * 60 * 1_000L
    }
}
