package eu.kanade.tachiyomi.ui.library.anime

import tachiyomi.domain.entries.anime.model.Anime
import tachiyomi.domain.library.anime.LibraryAnime

internal data class DiscoveryGenre(val name: String, val entries: List<Anime>)

internal fun discoveryGenres(catalogue: List<Anime>): List<DiscoveryGenre> {
    val groups = linkedMapOf<String, MutableList<Anime>>()
    catalogue.asSequence().distinctBy { it.source to it.url }.forEach { anime ->
        anime.genre.orEmpty().asSequence().map { it.trim() }.filter { it.isNotEmpty() }
            .distinctBy { it.lowercase() }
            .forEach { genre ->
                val key = groups.keys.firstOrNull { it.equals(genre, ignoreCase = true) } ?: genre
                groups.getOrPut(key) { mutableListOf() }.add(anime)
            }
    }
    return groups.entries
        .filter { it.value.size >= 2 }
        .sortedByDescending { it.value.size }
        .take(3)
        .map { DiscoveryGenre(it.key, it.value.take(12)) }
}

/** Local genre matching, with watched titles weighted more than unwatched favorites. */
internal fun recommendAnime(catalogue: List<Anime>, library: List<LibraryAnime>): List<Anime> {
    val favorites = library.distinctBy { it.anime.source to it.anime.url }
    val excluded = favorites.mapTo(mutableSetOf()) { it.anime.source to it.anime.url }
    val weights = mutableMapOf<String, Int>()
    favorites.forEach { item ->
        val weight = if (item.hasStarted || item.lastSeen > 0L) 3 else 1
        item.anime.genre.orEmpty().asSequence().map { it.trim().lowercase() }.filter { it.isNotEmpty() }.distinct()
            .forEach { genre -> weights[genre] = (weights[genre] ?: 0) + weight }
    }
    if (weights.isEmpty()) return emptyList()
    return catalogue.asSequence()
        .distinctBy { it.source to it.url }
        .filterNot { (it.source to it.url) in excluded }
        .map { anime ->
            val score = anime.genre.orEmpty().asSequence().map { it.trim().lowercase() }
                .distinct().sumOf { weights[it] ?: 0 }
            anime to score
        }
        .filter { it.second > 0 }
        .sortedByDescending { it.second }
        .take(12)
        .map { it.first }
        .toList()
}
