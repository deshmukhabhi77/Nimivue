package eu.kanade.tachiyomi.ui.library.anime

import android.content.Context
import cafe.adriel.voyager.core.model.StateScreenModel
import eu.kanade.domain.base.BasePreferences
import eu.kanade.domain.entries.anime.model.toDomainAnime
import eu.kanade.domain.source.anime.interactor.GetAnimeIncognitoState
import eu.kanade.domain.source.service.SourcePreferences
import eu.kanade.tachiyomi.animesource.AnimeSource
import eu.kanade.tachiyomi.animesource.model.AnimeFilter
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
 * Only load the active source, even when several sources are preferred.
 * Cache a bounded catalogue, never episode streams or a viewer profile.
 */
internal class AnimeDiscoveryScreenModel(
    context: Context,
    private val sourceManager: AnimeSourceManager = Injekt.get(),
    private val sourcePreferences: SourcePreferences = Injekt.get(),
    private val basePreferences: BasePreferences = Injekt.get(),
    private val getIncognitoState: GetAnimeIncognitoState = Injekt.get(),
    private val networkToLocalAnime: NetworkToLocalAnime = Injekt.get(),
) : StateScreenModel<AnimeDiscoveryScreenModel.State>(State()) {

    private val cache = AnimeDiscoveryCache(context.applicationContext)
    private val mutableRefreshRequests = MutableStateFlow(0)
    val refreshRequests = mutableRefreshRequests.asStateFlow()

    private var forceRefresh = false

    fun requestRefresh() {
        forceRefresh = true
        mutableRefreshRequests.update { it + 1 }
    }

    private fun canUseSource(source: AnimeSource): Boolean {
        return source !is StubAnimeSource &&
            sourceManager.get(source.id) != null &&
            source.id != LocalAnimeSource.ID &&
            source.id.toString() !in sourcePreferences.disabledAnimeSources().get() &&
            source.lang in sourcePreferences.enabledLanguages().get() &&
            !basePreferences.downloadedOnly().get() &&
            !getIncognitoState.await(source.id)
    }

    suspend fun load(sourceId: Long) {
        val refresh = forceRefresh
        forceRefresh = false
        val now = System.currentTimeMillis()
        val previous = state.value.takeIf {
            it.sourceId == sourceId && now - it.loadedAt in 0L..MAX_CACHE_AGE_MS
        } ?: State(sourceId = sourceId)
        mutableState.value = previous.copy(loading = true)
        var fallback = previous

        try {
            val initialized = withTimeoutOrNull(15_000) { sourceManager.isInitialized.first { it } }
            val source = sourceManager.get(sourceId)
            if (initialized != true || source == null || !canUseSource(source)) {
                mutableState.value = State(sourceId = sourceId, loading = false, failed = true)
                return
            }

            val previousAge = System.currentTimeMillis() - previous.loadedAt
            if (!refresh && !previous.failed && !previous.partialFailure && previousAge in 0L..FRESH_MS) {
                mutableState.value = previous.copy(loading = false, sourceName = source.name)
                return
            }

            val cached = withContext(Dispatchers.IO) { cache.read(sourceId) }
            fallback = if (cached != null && cached.loadedAt > previous.loadedAt) {
                cached
            } else {
                previous
            }
            fallback = fallback.copy(sourceName = source.name)
            val age = System.currentTimeMillis() - fallback.loadedAt
            if (!refresh && !fallback.failed && !fallback.partialFailure && age in 0L..FRESH_MS) {
                mutableState.value = fallback.copy(loading = false)
                return
            }

            mutableState.value = fallback.copy(loading = true, failed = false)
            val popular = fetchPage(sourceId) { source.getPopularAnime(1) }
            if (!canUseSource(source)) {
                mutableState.value = State(sourceId = sourceId, loading = false, failed = true)
                return
            }
            if (popular != null) {
                mutableState.value = mutableState.value.copy(popular = popular)
            }
            val latest = if (source.supportsLatest) {
                fetchPage(sourceId) { source.getLatestUpdates(1) }
            } else {
                emptyList()
            }

            if (!canUseSource(source)) {
                mutableState.value = State(sourceId = sourceId, loading = false, failed = true)
                return
            }
            if (latest != null) {
                mutableState.value = mutableState.value.copy(latest = latest)
            }

            val availableGenres = withContext(Dispatchers.IO) {
                try {
                    source.getFilterList().flatMap { filter ->
                        if (!filter.name.contains("genre", ignoreCase = true)) {
                            emptyList()
                        } else {
                            when (filter) {
                                is AnimeFilter.Group<*> -> filter.state.filterIsInstance<AnimeFilter<*>>()
                                    .filter { it is AnimeFilter.CheckBox || it is AnimeFilter.TriState }
                                    .map { it.name }
                                is AnimeFilter.Select<*> -> filter.values.filterIsInstance<String>()
                                else -> emptyList()
                            }
                        }
                    }.map { it.trim() }
                        .filter { it.isNotBlank() && it.lowercase() !in setOf("all", "any", "none", "-") }
                        .distinctBy { it.lowercase() }
                        .take(32)
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    fallback.availableGenres
                }
            }

            // The source API has no universal Trending endpoint. Only use an explicit
            // trending option exposed by a source's sort selector.
            val trending = fetchPage(sourceId) {
                val filters = source.getFilterList()
                val sort = filters.filterIsInstance<AnimeFilter.Select<*>>().firstOrNull { filter ->
                    val name = filter.name.lowercase()
                    ("sort" in name || "order" in name) &&
                        filter.values.any { isTrendingOption(it.toString()) }
                } ?: return@fetchPage AnimesPage(emptyList(), false)
                sort.state = sort.values.indexOfFirst { isTrendingOption(it.toString()) }
                source.getSearchAnime(1, "", filters)
            }

            if (!canUseSource(source)) {
                mutableState.value = State(sourceId = sourceId, loading = false, failed = true)
                return
            }

            val outcome = classifyDiscoveryLoad(
                popular = popular,
                latest = latest,
                trending = trending,
                supportsLatest = source.supportsLatest,
            )
            val failed = outcome == DiscoveryLoadOutcome.FAILURE
            val partialFailure = outcome == DiscoveryLoadOutcome.PARTIAL_FAILURE
            val updated = State(
                sourceId = sourceId,
                sourceName = source.name,
                popular = popular ?: fallback.popular,
                latest = if (source.supportsLatest) latest ?: fallback.latest else emptyList(),
                trending = trending ?: fallback.trending,
                availableGenres = availableGenres,
                loadedAt = if (!failed && !partialFailure) System.currentTimeMillis() else fallback.loadedAt,
                loading = false,
                failed = failed,
                partialFailure = partialFailure,
                fromCache = (failed || partialFailure || trending == null) && fallback.hasTitles,
            )
            mutableState.value = updated
            if (!failed && !partialFailure && updated.hasTitles) {
                withContext(Dispatchers.IO) {
                    if (canUseSource(source)) cache.write(updated)
                }
            }
        } catch (e: CancellationException) {
            mutableState.update {
                if (it.sourceId == sourceId) it.copy(loading = false) else it
            }
            throw e
        } catch (_: Exception) {
            mutableState.value = fallback.copy(
                loading = false,
                failed = true,
                fromCache = fallback.hasTitles,
            )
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
        } catch (_: Exception) {
            null
        }
    }

    suspend fun openAnime(anime: Anime): Anime {
        return withContext(Dispatchers.IO) {
            val source = sourceManager.get(anime.source)
            check(source != null && canUseSource(source)) { "Discovery source unavailable" }
            networkToLocalAnime.await(anime)
        }
    }

    data class State(
        val sourceId: Long = -1L,
        val sourceName: String? = null,
        val popular: List<Anime> = emptyList(),
        val latest: List<Anime> = emptyList(),
        val trending: List<Anime> = emptyList(),
        val availableGenres: List<String> = emptyList(),
        val loadedAt: Long = 0L,
        val loading: Boolean = true,
        val failed: Boolean = false,
        val partialFailure: Boolean = false,
        val fromCache: Boolean = false,
    ) {
        val hasTitles = popular.isNotEmpty() || latest.isNotEmpty() || trending.isNotEmpty()
    }

    companion object {
        private const val SHELF_LIMIT = 12
        private const val FRESH_MS = 5 * 60 * 1_000L
        private const val MAX_CACHE_AGE_MS = 7 * 24 * 60 * 60 * 1_000L
    }
}

internal fun isTrendingOption(value: String): Boolean {
    return value.trim().lowercase() in setOf("trending", "trending now", "most trending", "trending this week")
}

internal enum class DiscoveryLoadOutcome {
    SUCCESS,
    PARTIAL_FAILURE,
    FAILURE,
}

/**
 * A null page is a failed request; a successful empty page is not a failure.
 * Keep the previous freshness timestamp and avoid writing a partial snapshot.
 */
internal fun classifyDiscoveryLoad(
    popular: List<Anime>?,
    latest: List<Anime>?,
    trending: List<Anime>?,
    supportsLatest: Boolean,
): DiscoveryLoadOutcome {
    val noMainCatalogue = popular == null && (!supportsLatest || latest == null)
    val anyShelfFailed = popular == null || (supportsLatest && latest == null) || trending == null
    return when {
        noMainCatalogue && trending.isNullOrEmpty() -> DiscoveryLoadOutcome.FAILURE
        anyShelfFailed -> DiscoveryLoadOutcome.PARTIAL_FAILURE
        else -> DiscoveryLoadOutcome.SUCCESS
    }
}
