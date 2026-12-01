package eu.kanade.presentation.library.anime

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import eu.kanade.presentation.entries.components.ItemCover
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.coil.useBackground
import eu.kanade.tachiyomi.ui.library.anime.AnimeLibraryItem
import tachiyomi.domain.entries.anime.model.AnimeCover
import tachiyomi.domain.library.anime.LibraryAnime

/**
 * Compute the shelves once per library change, then compose each section as a separate
 * lazy item. Offscreen shelves no longer start loading covers with the hero.
 */
internal data class CinematicLibraryData(
    val featured: LibraryAnime,
    val watching: List<LibraryAnime>,
    val recent: List<LibraryAnime>,
)

@Composable
internal fun rememberCinematicLibraryData(
    items: List<AnimeLibraryItem>,
    enabled: Boolean,
): CinematicLibraryData? = remember(items, enabled) {
    if (!enabled || items.isEmpty()) {
        return@remember null
    }
    val entries = items.map { it.libraryAnime }.distinctBy { it.id }
    val watching = entries.filter { (it.hasStarted || it.lastSeen > 0L) && it.unseenCount > 0L }
        .sortedByDescending { it.lastSeen }
        .take(12)
    val recent = entries.sortedByDescending { it.anime.dateAdded }.take(12)
    val featured = watching.firstOrNull() ?: recent.firstOrNull() ?: return@remember null
    CinematicLibraryData(featured, watching, recent)
}

internal fun LazyGridScope.cinematicLibraryItems(
    data: CinematicLibraryData,
    onOpen: (LibraryAnime) -> Unit,
    onResume: ((LibraryAnime) -> Unit)?,
) {
    item(key = "lab-featured", span = { GridItemSpan(maxLineSpan) }, contentType = "lab_featured") {
        FeaturedAnime(data.featured, onOpen, onResume)
    }
    if (data.watching.isNotEmpty()) {
        item(key = "lab-watching", span = { GridItemSpan(maxLineSpan) }, contentType = "lab_shelf") {
            AnimeShelf(stringResource(R.string.lab_continue_watching), data.watching, true, onResume ?: onOpen)
        }
    }
    item(key = "lab-recent", span = { GridItemSpan(maxLineSpan) }, contentType = "lab_shelf") {
        AnimeShelf(stringResource(R.string.lab_recently_added), data.recent, false, onOpen)
    }
    item(key = "lab-library-title", span = { GridItemSpan(maxLineSpan) }, contentType = "lab_section_title") {
        LibrarySectionTitle()
    }
}

internal fun LazyListScope.cinematicLibraryItems(
    data: CinematicLibraryData,
    onOpen: (LibraryAnime) -> Unit,
    onResume: ((LibraryAnime) -> Unit)?,
) {
    item(key = "lab-featured", contentType = "lab_featured") {
        FeaturedAnime(data.featured, onOpen, onResume)
    }
    if (data.watching.isNotEmpty()) {
        item(key = "lab-watching", contentType = "lab_shelf") {
            AnimeShelf(stringResource(R.string.lab_continue_watching), data.watching, true, onResume ?: onOpen)
        }
    }
    item(key = "lab-recent", contentType = "lab_shelf") {
        AnimeShelf(stringResource(R.string.lab_recently_added), data.recent, false, onOpen)
    }
    item(key = "lab-library-title", contentType = "lab_section_title") {
        LibrarySectionTitle()
    }
}

@Composable
private fun LibrarySectionTitle() {
    Text(
        text = stringResource(R.string.lab_your_library),
        style = MaterialTheme.typography.titleLarge,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(horizontal = 6.dp, vertical = 8.dp),
    )
}

private val FeaturedBackdropGradient = Brush.verticalGradient(
    0f to Color(0x33000000),
    0.4f to Color(0x66000000),
    1f to Color(0xFF09090C),
)

@Composable
private fun FeaturedAnime(
    item: LibraryAnime,
    onOpen: (LibraryAnime) -> Unit,
    onResume: ((LibraryAnime) -> Unit)?,
) {
    val anime = item.anime
    val context = LocalContext.current
    val model = remember(anime, context) {
        if (anime.backgroundUrl.isNullOrBlank()) {
            ImageRequest.Builder(context).data(item.cover()).build()
        } else {
            ImageRequest.Builder(context).data(anime).useBackground(true).build()
        }
    }
    val canPlay = onResume != null && item.unseenCount > 0L

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 4.dp, vertical = 8.dp)
            .height(244.dp)
            .clip(MaterialTheme.shapes.extraLarge)
            .background(Color(0xFF17151E)),
    ) {
        AsyncImage(
            model = model,
            contentDescription = null,
            modifier = Modifier.matchParentSize(),
            contentScale = ContentScale.Crop,
        )
        Box(
            modifier = Modifier
                .matchParentSize()
                .background(FeaturedBackdropGradient),
        )
        Column(
            modifier = Modifier
                .align(Alignment.BottomStart)
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(R.string.lab_featured),
                color = Color(0xFFFFBB85),
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold,
            )
            Text(
                text = anime.title,
                color = Color.White,
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            val genres = anime.genre.orEmpty().take(3).joinToString("  ·  ")
            if (genres.isNotBlank()) {
                Text(
                    text = genres,
                    color = Color(0xFFE0DCE6),
                    style = MaterialTheme.typography.bodySmall,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Row(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Button(onClick = { if (canPlay) onResume?.invoke(item) else onOpen(item) }) {
                    if (canPlay) {
                        Icon(Icons.Filled.PlayArrow, contentDescription = null, modifier = Modifier.size(20.dp))
                    }
                    Text(
                        text = stringResource(
                            when {
                                !canPlay -> R.string.lab_details
                                item.hasStarted || item.lastSeen > 0L -> R.string.lab_resume
                                else -> R.string.lab_watch
                            },
                        ),
                    )
                }
                if (canPlay) {
                    TextButton(onClick = { onOpen(item) }) {
                        Text(stringResource(R.string.lab_details), color = Color.White)
                    }
                }
            }
        }
    }
}

@Composable
internal fun AnimeShelf(
    title: String,
    entries: List<LibraryAnime>,
    showProgress: Boolean,
    onClick: (LibraryAnime) -> Unit,
) {
    if (entries.isEmpty()) return
    Column(
        modifier = Modifier.padding(vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(
            text = title,
            style = MaterialTheme.typography.titleLarge,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 6.dp),
        )
        LazyRow(
            contentPadding = PaddingValues(horizontal = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(entries, key = { it.id }) { item ->
                Surface(
                    modifier = Modifier
                        .width(if (showProgress) 160.dp else 112.dp)
                        .clip(MaterialTheme.shapes.medium)
                        .clickable { onClick(item) },
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                    shape = MaterialTheme.shapes.medium,
                ) {
                    Column {
                        Box {
                            if (showProgress) {
                                ItemCover.Thumb(
                                    data = item.cover(),
                                    modifier = Modifier.fillMaxWidth(),
                                )
                                Box(
                                    modifier = Modifier
                                        .align(Alignment.Center)
                                        .size(36.dp)
                                        .background(Color.Black.copy(alpha = 0.60f), CircleShape),
                                    contentAlignment = Alignment.Center,
                                ) {
                                    Icon(
                                        Icons.Filled.PlayArrow,
                                        contentDescription = null,
                                        tint = Color.White,
                                    )
                                }
                            } else {
                                ItemCover.Book(data = item.cover(), modifier = Modifier.fillMaxWidth())
                            }
                        }
                        if (showProgress) {
                            val progress = if (item.totalCount > 0L) {
                                (item.seenCount.toFloat() / item.totalCount.toFloat()).coerceIn(0f, 1f)
                            } else {
                                0f
                            }
                            LinearProgressIndicator(
                                progress = { progress },
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                        Column(
                            modifier = Modifier.padding(8.dp),
                            verticalArrangement = Arrangement.spacedBy(3.dp),
                        ) {
                            Text(
                                text = item.anime.title,
                                style = MaterialTheme.typography.labelLarge,
                                maxLines = 2,
                                minLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                            if (showProgress) {
                                Text(
                                    text = stringResource(
                                        R.string.lab_episode_progress,
                                        item.seenCount,
                                        item.totalCount,
                                    ),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun LibraryAnime.cover() = AnimeCover(
    animeId = anime.id,
    sourceId = anime.source,
    isAnimeFavorite = anime.favorite,
    url = anime.thumbnailUrl,
    lastModified = anime.coverLastModified,
)
