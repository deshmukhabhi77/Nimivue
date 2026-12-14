package eu.kanade.tachiyomi.ui.library.anime

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import tachiyomi.domain.entries.anime.model.Anime

class AnimeDiscoveryLoadOutcomeTest {

    private val titles = listOf(Anime.create().copy(id = 1L, source = 1L, url = "/one", title = "One"))

    @Test
    fun trendingFailureMustNotMarkCatalogueFresh() {
        assertEquals(
            DiscoveryLoadOutcome.PARTIAL_FAILURE,
            classifyDiscoveryLoad(titles, titles, null, supportsLatest = true),
        )
    }

    @Test
    fun emptyTrendingIsSuccessful() {
        assertEquals(
            DiscoveryLoadOutcome.SUCCESS,
            classifyDiscoveryLoad(titles, titles, emptyList(), supportsLatest = true),
        )
    }

    @Test
    fun unsupportedLatestIsNotFailure() {
        assertEquals(
            DiscoveryLoadOutcome.SUCCESS,
            classifyDiscoveryLoad(titles, null, emptyList(), supportsLatest = false),
        )
    }

    @Test
    fun supportedLatestFailureIsPartial() {
        assertEquals(
            DiscoveryLoadOutcome.PARTIAL_FAILURE,
            classifyDiscoveryLoad(titles, null, emptyList(), supportsLatest = true),
        )
    }

    @Test
    fun trendingOnlyIsPartial() {
        assertEquals(
            DiscoveryLoadOutcome.PARTIAL_FAILURE,
            classifyDiscoveryLoad(null, null, titles, supportsLatest = true),
        )
    }

    @Test
    fun noSuccessfulCatalogueIsFailure() {
        assertEquals(
            DiscoveryLoadOutcome.FAILURE,
            classifyDiscoveryLoad(null, null, null, supportsLatest = true),
        )
        assertEquals(
            DiscoveryLoadOutcome.FAILURE,
            classifyDiscoveryLoad(null, null, emptyList(), supportsLatest = false),
        )
    }
}
