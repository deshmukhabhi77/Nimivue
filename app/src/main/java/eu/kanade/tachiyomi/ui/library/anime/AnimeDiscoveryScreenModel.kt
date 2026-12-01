package eu.kanade.tachiyomi.ui.library.anime

import android.os.SystemClock
import cafe.adriel.voyager.core.model.StateScreenModel
import eu.kanade.domain.base.BasePreferences
import eu.kanade.domain.entries.anime.model.toDomainAnime
import eu.kanade.domain.source.anime.interactor.GetAnimeIncognitoState
import eu.kanade.domain.source.service.SourcePreferences
import eu.kanade.tachiyomi.animesource.model.AnimesPage
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import tachiyomi.domain.entries.anime.interactor.NetworkToLocalAnime
import tachiyomi.domain.entries.anime.model.Anime
import tachiyomi.domain.source.anime.model.StubAnimeSource
import tachiyomi.domain.source.anime.service.AnimeSourceManager
import tachiyomi.source.local.entries.anime.LocalAnimeSource
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.get

/**
 * Fetch only the selected source's first catalogue pages while Discover is visible.
 * Entries remain in memory until tapped; opening a title uses the normal app detail flow.
 */
internal class AnimeDiscoveryScreenModel(
    private val sourceManager: AnimeSourceManager = Injekt.get(),
    private val sourcePreferences: SourcePreferences = Injekt.get(),
    private val basePreferences: BasePreferences = Injekt.get(),
    private val getIncognitoState: GetAnimeIncognitoState = Injekt.get(),
    private val networkToLocalAnime: NetworkToLocalAnime = Injekt.get(),
) : StateScreenModel<AnimeDiscoveryScreenModel.State>(State()) {

    private val mutableRefreshRequests = MutableStateFlow(0)
    val refreshRequests = mutableRefreshRequests.asStateFlow()

    private var lastLoadedAt = 0L

    fun requestRefresh() {
        lastLoadedAt = 0L
        mutableRefreshRequests.update { it + 1 }
    }

    suspend fun load(sourceId: Long) {
        val previous = state.value.takeIf { it.sourceId == sourceId } ?: State(sourceId = sourceId)
        mutableState.value = previous.copy(loading = true)

        try {
            val initialized = withTimeoutOrNull(15_000) { sourceManager.isInitialized.first { it } }
            val source = sourceManager.get(sourceId)
            if (
                initialized != true ||
                source == null ||
                source is StubAnimeSource ||
                source.id == LocalAnimeSource.ID ||
                source.id.toString() in sourcePreferences.disabledAnimeSources().get() ||
                source.lang !in sourcePreferences.enabledLanguages().get() ||
                basePreferences.downloadedOnly().get() ||
                getIncognitoState.await(sourceId)
            ) {
                mutableState.value = State(sourceId = sourceId, loading = false, failed = true)
                lastLoadedAt = 0L
                return
            }

            if (
                previous.sourceName != null &&
                !previous.failed &&
                !previous.partialFailure &&
                lastLoadedAt > 0L &&
                SystemClock.elapsedRealtime() - lastLoadedAt < CACHE_DURATION_MS
            ) {
                mutableState.value = previous.copy(loading = false)
                return
            }

            mutableState.value = previous.copy(sourceName = source.name, loading = true, failed = false)

            val popular = fetchPage(sourceId) { source.getPopularAnime(1) }
            val latest = if (source.supportsLatest) {
                fetchPage(sourceId) { source.getLatestUpdates(1) }
            } else {
                emptyList()
            }

            val failed = popular == null && latest == null ||
                popular == null && !source.supportsLatest
            val partialFailure = !failed && (popular == null || latest == null)
            mutableState.value = State(
                sourceId = sourceId,
                sourceName = source.name,
                popular = popular ?: previous.popular,
                latest = if (source.supportsLatest) latest ?: previous.latest else emptyList(),
                loading = false,
                failed = failed,
                partialFailure = partialFailure,
            )
            lastLoadedAt = if (!failed && !partialFailure) SystemClock.elapsedRealtime() else 0L
        } catch (e: CancellationException) {
            mutableState.update {
                if (it.sourceId == sourceId) it.copy(loading = false) else it
            }
            throw e
        } catch (e: Exception) {
            mutableState.value = previous.copy(loading = false, failed = true)
            lastLoadedAt = 0L
        }
    }

    private suspend fun fetchPage(sourceId: Long, request: suspend () -> AnimesPage): List<Anime>? {
        return try {
            withTimeoutOrNull(20_000) {
                withContext(Dispatchers.IO) {
                    request().animes.asSequence()
                        .filter { it.url.isNotBlank() && it.title.isNotBlank() }
                        .distinctBy { it.url }
                        .take(SHELF_LIMIT)
                        .map { it.toDomainAnime(sourceId) }
                        .toList()
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }
    }

    suspend fun openAnime(anime: Anime): Anime {
        return withContext(Dispatchers.IO) { networkToLocalAnime.await(anime) }
    }

    data class State(
        val sourceId: Long = -1L,
        val sourceName: String? = null,
        val popular: List<Anime> = emptyList(),
        val latest: List<Anime> = emptyList(),
        val loading: Boolean = true,
        val failed: Boolean = false,
        val partialFailure: Boolean = false,
    )

    companion object {
        private const val SHELF_LIMIT = 12
        private const val CACHE_DURATION_MS = 5 * 60 * 1_000L
    }
}
