package eu.kanade.tachiyomi.ui.library.anime

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test
import tachiyomi.domain.entries.anime.model.Anime
import tachiyomi.domain.library.anime.LibraryAnime

class AnimeDiscoveryRecommendationsTest {

    private fun anime(id: Long, url: String, genres: List<String>, source: Long = 1L): Anime =
        Anime.create().copy(id = id, source = source, url = url, title = url, genre = genres)

    private fun library(anime: Anime, seenCount: Long): LibraryAnime = LibraryAnime(
        anime = anime,
        category = 0L,
        totalCount = 12L,
        seenCount = seenCount,
        bookmarkCount = 0L,
        fillermarkCount = 0L,
        latestUpload = 0L,
        episodeFetchedAt = 0L,
        lastSeen = 0L,
    )

    @Test
    fun recommendationsPreferWatchedGenresAndExcludeSavedTitles() {
        val watched = anime(1, "/watched", listOf("Action"))
        val saved = anime(2, "/saved", listOf("Comedy"))
        val action = anime(3, "/action", listOf("action", "Action"))
        val comedy = anime(4, "/comedy", listOf("Comedy"))
        val other = anime(5, "/other", listOf("Drama"))
        val catalogue = listOf(comedy, action, saved, watched, other, action)
        val result = recommendAnime(catalogue, listOf(library(watched, 2), library(saved, 0)))
        assertEquals(listOf(action, comedy), result)
    }

    @Test
    fun genresAreCaseInsensitiveAndRequireMultipleDistinctTitles() {
        val first = anime(1, "/first", listOf("Action", "action", "Fantasy"))
        val second = anime(2, "/second", listOf("action"))
        val result = discoveryGenres(listOf(first, first, second))
        assertEquals(listOf(DiscoveryGenre("Action", listOf(first, second))), result)
    }

    @Test
    fun genreShelvesRetainFirstSpellingAndStableOrder() {
        val first = anime(1, "/first", listOf(" Action ", "Fantasy", " ", "ACTION"))
        val second = anime(2, "/second", listOf("action", "fantasy"))
        val third = anime(3, "/third", listOf("Fantasy"))
        assertEquals(
            listOf(
                DiscoveryGenre("Fantasy", listOf(first, second, third)),
                DiscoveryGenre("Action", listOf(first, second)),
            ),
            discoveryGenres(listOf(first, first, second, third)),
        )
    }

    @Test
    fun equalRecommendationScoresRetainCatalogueOrder() {
        val watched = anime(1, "/watched", listOf("Action"))
        val first = anime(2, "/first", listOf(" ACTION ", "action"))
        val second = anime(3, "/second", listOf("action"))
        assertEquals(
            listOf(first, second),
            recommendAnime(listOf(first, second, first), listOf(library(watched, 2))),
        )
    }

    @Test
    fun emptyTasteDoesNotInventRecommendations() {
        assertTrue(recommendAnime(listOf(anime(1, "/a", listOf("Action"))), emptyList()).isEmpty())
    }

    @Test
    fun trendingRequiresAnExplicitSourceOption() {
        assertTrue(isTrendingOption("Trending now"))
        assertTrue(isTrendingOption("Trending this week"))
        assertFalse(isTrendingOption("Popular"))
        assertFalse(isTrendingOption("Latest"))
    }
}
