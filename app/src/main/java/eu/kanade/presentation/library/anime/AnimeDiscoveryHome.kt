package eu.kanade.presentation.library.anime

import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarScrollBehavior
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ProcessLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import coil3.compose.AsyncImage
import coil3.request.ImageRequest
import eu.kanade.domain.source.anime.interactor.GetEnabledAnimeSources
import eu.kanade.domain.ui.UiPreferences
import eu.kanade.presentation.components.AppBar
import eu.kanade.presentation.components.AppBarActions
import eu.kanade.presentation.entries.components.ItemCover
import eu.kanade.presentation.library.components.NimivueHomeTitle
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.coil.useBackground
import eu.kanade.tachiyomi.ui.library.anime.AnimeDiscoveryScreenModel
import eu.kanade.tachiyomi.ui.library.anime.discoveryGenres
import eu.kanade.tachiyomi.ui.library.anime.recommendAnime
import kotlinx.collections.immutable.persistentListOf
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import tachiyomi.domain.entries.anime.model.Anime
import tachiyomi.domain.library.anime.LibraryAnime
import tachiyomi.domain.source.anime.interactor.GetRemoteAnime
import tachiyomi.i18n.MR
import tachiyomi.presentation.core.components.material.PullRefresh
import tachiyomi.source.local.entries.anime.LocalAnimeSource
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.get
import tachiyomi.presentation.core.i18n.stringResource as mokoStringResource
import tachiyomi.presentation.core.util.collectAsState as collectPreferenceAsState

@Composable
internal fun DefaultAnimeSourceDialog(
    selectedSourceId: Long,
    preferredSourceIds: Set<String>,
    onTogglePreferred: (Long) -> Unit,
    onSelect: (Long) -> Unit,
    onDismiss: () -> Unit,
) {
    val sourcesFlow = remember { Injekt.get<GetEnabledAnimeSources>().subscribe() }
    val allSources by sourcesFlow.collectAsState(initial = emptyList())
    val sources = remember(allSources) {
        allSources.filter { !it.isStub && it.id != LocalAnimeSource.ID }
            .distinctBy { it.id }
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.lab_default_anime_source)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    text = stringResource(R.string.lab_default_anime_source_summary),
                    style = MaterialTheme.typography.bodyMedium,
                )
                Text(
                    text = stringResource(R.string.lab_preferred_sources_hint),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                LazyColumn(modifier = Modifier.heightIn(max = 360.dp)) {
                    item(key = -1L) {
                        SourceChoice(
                            title = stringResource(R.string.lab_no_default_source),
                            selected = selectedSourceId == -1L,
                            onClick = { onSelect(-1L) },
                        )
                    }
                    items(sources, key = { it.id }) { source ->
                        SourceChoice(
                            title = source.visualName,
                            selected = selectedSourceId == source.id,
                            preferred = source.id.toString() in preferredSourceIds,
                            onTogglePreferred = { onTogglePreferred(source.id) },
                            onClick = { onSelect(source.id) },
                        )
                    }
                    if (sources.isEmpty()) {
                        item {
                            Text(
                                text = stringResource(R.string.lab_no_enabled_sources),
                                style = MaterialTheme.typography.bodySmall,
                                modifier = Modifier.padding(8.dp),
                            )
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text(stringResource(R.string.lab_close)) }
        },
    )
}

@Composable
private fun SourceChoice(
    title: String,
    selected: Boolean,
    onClick: () -> Unit,
    preferred: Boolean = false,
    onTogglePreferred: (() -> Unit)? = null,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(MaterialTheme.shapes.medium)
            .clickable(onClick = onClick)
            .padding(vertical = 12.dp, horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        RadioButton(selected = selected, onClick = null)
        Text(title, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
        if (onTogglePreferred != null) {
            val description = stringResource(R.string.lab_preferred_source, title)
            Checkbox(
                checked = preferred || selected,
                onCheckedChange = { onTogglePreferred() },
                enabled = !selected,
                modifier = Modifier.semantics { contentDescription = description },
            )
        }
    }
}

@Composable
internal fun AnimeHomeModeBar(
    showingDiscovery: Boolean,
    onDiscover: () -> Unit,
    onLibrary: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        FilterChip(
            selected = showingDiscovery,
            onClick = onDiscover,
            label = { Text(stringResource(R.string.lab_discover)) },
        )
        FilterChip(
            selected = !showingDiscovery,
            onClick = onLibrary,
            label = { Text(stringResource(R.string.lab_library)) },
        )
    }
}

@Composable
internal fun AnimeDiscoveryToolbar(
    title: String,
    sourceName: String?,
    onSearch: () -> Unit,
    onChooseSource: () -> Unit,
    onRefresh: () -> Unit,
    scrollBehavior: TopAppBarScrollBehavior?,
) {
    AppBar(
        titleContent = {
            NimivueHomeTitle(subtitle = sourceName?.takeIf { it.isNotBlank() } ?: title)
        },
        actions = {
            AppBarActions(
                persistentListOf(
                    AppBar.Action(
                        title = mokoStringResource(MR.strings.action_search),
                        icon = Icons.Outlined.Search,
                        onClick = onSearch,
                    ),
                    AppBar.OverflowAction(
                        title = stringResource(R.string.lab_default_anime_source),
                        onClick = onChooseSource,
                    ),
                    AppBar.OverflowAction(
                        title = stringResource(R.string.lab_refresh_discovery),
                        onClick = onRefresh,
                    ),
                ),
            )
        },
        scrollBehavior = scrollBehavior,
    )
}

@Composable
internal fun AnimeDiscoveryHome(
    model: AnimeDiscoveryScreenModel,
    sourceId: Long,
    contentPadding: PaddingValues,
    watching: List<LibraryAnime>,
    library: List<LibraryAnime>,
    preferredSourceIds: Set<String>,
    onSwitchSource: (Long) -> Unit,
    onOpenGenre: (String) -> Unit,
    onResume: (LibraryAnime) -> Unit,
    onOpenAnime: (Anime) -> Unit,
    onOpenSource: (String) -> Unit,
    onChooseSource: () -> Unit,
) {
    val modelState by model.state.collectAsState()
    val refreshVersion by model.refreshRequests.collectAsState()
    val state = modelState.takeIf { it.sourceId == sourceId }
        ?: AnimeDiscoveryScreenModel.State(sourceId = sourceId)

    LaunchedEffect(sourceId, refreshVersion) {
        model.load(sourceId)
    }

    val uiPreferences = remember { Injekt.get<UiPreferences>() }
    val autoSlide by uiPreferences.discoveryAutoSlide().collectPreferenceAsState()
    val personalized by uiPreferences.discoveryPersonalized().collectPreferenceAsState()
    val catalogue = remember(state.popular, state.latest, state.trending) {
        (state.trending + state.popular + state.latest).distinctBy { it.source to it.url }
    }
    val featured = remember(catalogue) { catalogue.take(5) }
    val genres = remember(catalogue) { discoveryGenres(catalogue) }
    val recommended by produceState(emptyList<Anime>(), catalogue, library, personalized) {
        value = emptyList()
        if (personalized && catalogue.isNotEmpty()) {
            value = withContext(Dispatchers.Default) { recommendAnime(catalogue, library) }
        }
    }
    val sourceName = state.sourceName.orEmpty()
    val sourcesFlow = remember { Injekt.get<GetEnabledAnimeSources>().subscribe() }
    val allSources by sourcesFlow.collectAsState(initial = emptyList())
    val preferredSources = remember(allSources, preferredSourceIds, sourceId) {
        allSources.filter {
            !it.isStub &&
                it.id != LocalAnimeSource.ID &&
                (it.id == sourceId || it.id.toString() in preferredSourceIds)
        }.distinctBy { it.id }
    }
    val listState = rememberLazyListState()
    val heroVisible by remember(listState) {
        derivedStateOf { listState.layoutInfo.visibleItemsInfo.any { it.key == "discovery-hero" } }
    }

    PullRefresh(
        refreshing = state.loading,
        enabled = !state.loading,
        onRefresh = model::requestRefresh,
        indicatorPadding = PaddingValues(top = contentPadding.calculateTopPadding()),
    ) {
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            state = listState,
            contentPadding = contentPadding,
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (preferredSources.size > 1) {
                item(key = "discovery-preferred-sources", contentType = "source_switcher") {
                    LazyRow(
                        contentPadding = PaddingValues(horizontal = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        items(preferredSources, key = { it.id }) { source ->
                            FilterChip(
                                selected = source.id == sourceId,
                                onClick = { onSwitchSource(source.id) },
                                label = { Text(source.visualName) },
                            )
                        }
                    }
                }
            }
            if (state.fromCache) {
                item(key = "discovery-cache", contentType = "status") {
                    Text(
                        text = stringResource(R.string.lab_cached_catalogue),
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 16.dp),
                    )
                }
            }
            if (featured.isNotEmpty()) {
                item(key = "discovery-hero", contentType = "hero") {
                    DiscoveryHeroCarousel(
                        entries = featured,
                        sourceName = sourceName,
                        autoAdvance = autoSlide && heroVisible,
                        onOpenAnime = onOpenAnime,
                    )
                }
            }
            if (watching.isNotEmpty()) {
                item(key = "discovery-watching", contentType = "watching") {
                    AnimeShelf(
                        title = stringResource(R.string.lab_continue_watching),
                        entries = watching,
                        showProgress = true,
                        onClick = onResume,
                    )
                }
            }
            if (recommended.isNotEmpty()) {
                item(key = "discovery-recommended", contentType = "shelf") {
                    DiscoveryShelf(
                        title = stringResource(R.string.lab_for_you),
                        entries = recommended,
                        onOpenAnime = onOpenAnime,
                    )
                }
            }
            if (state.trending.isNotEmpty()) {
                item(key = "discovery-trending", contentType = "shelf") {
                    DiscoveryShelf(
                        title = stringResource(R.string.lab_trending_source, sourceName),
                        entries = state.trending,
                        onOpenAnime = onOpenAnime,
                    )
                }
            }
            if (state.popular.isNotEmpty()) {
                item(key = "discovery-popular", contentType = "shelf") {
                    DiscoveryShelf(
                        title = stringResource(R.string.lab_popular_source, sourceName),
                        entries = state.popular,
                        onOpenAnime = onOpenAnime,
                        onSeeAll = { onOpenSource(GetRemoteAnime.QUERY_POPULAR) },
                    )
                }
            }
            if (state.latest.isNotEmpty()) {
                item(key = "discovery-latest", contentType = "shelf") {
                    DiscoveryShelf(
                        title = stringResource(R.string.lab_latest_source, sourceName),
                        entries = state.latest,
                        onOpenAnime = onOpenAnime,
                        onSeeAll = { onOpenSource(GetRemoteAnime.QUERY_LATEST) },
                    )
                }
            }
            if (state.availableGenres.isNotEmpty()) {
                item(key = "discovery-genre-filters", contentType = "genre_filters") {
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(
                            text = stringResource(R.string.lab_browse_genres),
                            style = MaterialTheme.typography.titleLarge,
                            fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.padding(horizontal = 12.dp),
                        )
                        LazyRow(
                            contentPadding = PaddingValues(horizontal = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(state.availableGenres, key = { it }) { genre ->
                                FilterChip(
                                    selected = false,
                                    onClick = { onOpenGenre(genre) },
                                    label = { Text(genre) },
                                )
                            }
                        }
                    }
                }
            }
            items(genres, key = { "discovery-genre-${it.name}" }, contentType = { "genre_shelf" }) { genre ->
                val sourceGenre = state.availableGenres.firstOrNull { it.equals(genre.name, ignoreCase = true) }
                DiscoveryShelf(
                    title = genre.name,
                    entries = genre.entries,
                    onOpenAnime = onOpenAnime,
                    onSeeAll = sourceGenre?.let { { onOpenGenre(it) } },
                )
            }
            if (state.loading && featured.isEmpty()) {
                item(key = "discovery-loading") {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(160.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        CircularProgressIndicator()
                    }
                }
            } else if (state.failed || state.partialFailure || featured.isEmpty()) {
                item(key = "discovery-message") {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Text(
                            text = stringResource(
                                when {
                                    state.failed -> R.string.lab_discovery_failed
                                    state.partialFailure -> R.string.lab_discovery_partial
                                    else -> R.string.lab_discovery_empty
                                },
                            ),
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Row {
                            TextButton(onClick = model::requestRefresh) {
                                Text(stringResource(R.string.lab_retry))
                            }
                            TextButton(onClick = onChooseSource) {
                                Text(stringResource(R.string.lab_default_anime_source))
                            }
                        }
                    }
                }
            }
            if (state.sourceName != null) {
                item(key = "discovery-browse") {
                    TextButton(
                        onClick = { onOpenSource(GetRemoteAnime.QUERY_POPULAR) },
                        modifier = Modifier.padding(horizontal = 8.dp),
                    ) {
                        Text(stringResource(R.string.lab_browse_source))
                    }
                }
            }
        }
    }
}

private val DiscoveryGradient = Brush.verticalGradient(
    0f to Color(0x22000000),
    0.45f to Color(0x55000000),
    1f to Color(0xFF09090C),
)

@Composable
private fun DiscoveryHeroCarousel(
    entries: List<Anime>,
    sourceName: String,
    autoAdvance: Boolean,
    onOpenAnime: (Anime) -> Unit,
) {
    val pager = rememberPagerState { entries.size }
    LaunchedEffect(pager, entries, autoAdvance) {
        if (!autoAdvance || entries.size < 2) return@LaunchedEffect
        ProcessLifecycleOwner.get().lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                delay(6_000)
                if (!pager.isScrollInProgress) {
                    val next = (pager.currentPage + 1) % entries.size
                    if (next == 0) {
                        pager.scrollToPage(0)
                    } else {
                        pager.animateScrollToPage(next, animationSpec = tween(220))
                    }
                }
            }
        }
    }
    Column {
        HorizontalPager(state = pager, key = { entries[it].url }) { page ->
            entries.getOrNull(page)?.let { anime ->
                DiscoveryHero(anime, sourceName) { onOpenAnime(anime) }
            }
        }
        if (entries.size > 1) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.Center,
            ) {
                entries.forEachIndexed { index, _ ->
                    Box(
                        modifier = Modifier
                            .padding(horizontal = 3.dp)
                            .size(if (pager.currentPage == index) 8.dp else 6.dp)
                            .background(
                                if (pager.currentPage == index) {
                                    MaterialTheme.colorScheme.primary
                                } else {
                                    MaterialTheme.colorScheme.onSurface.copy(alpha = 0.35f)
                                },
                                CircleShape,
                            ),
                    )
                }
            }
        }
    }
}

@Composable
private fun DiscoveryHero(anime: Anime, sourceName: String, onClick: () -> Unit) {
    val context = LocalContext.current
    val image = remember(anime, context) {
        ImageRequest.Builder(context)
            .data(anime)
            .useBackground(!anime.backgroundUrl.isNullOrBlank())
            .build()
    }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp)
            .height(244.dp)
            .clip(MaterialTheme.shapes.extraLarge)
            .background(Color(0xFF17151E)),
    ) {
        AsyncImage(
            model = image,
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = Modifier.matchParentSize(),
        )
        Box(Modifier.matchParentSize().background(DiscoveryGradient))
        Column(
            modifier = Modifier
                .align(Alignment.BottomStart)
                .padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(
                text = stringResource(R.string.lab_featured_source, sourceName),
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
            Button(onClick = onClick) { Text(stringResource(R.string.lab_details)) }
        }
    }
}

@Composable
private fun DiscoveryShelf(
    title: String,
    entries: List<Anime>,
    onOpenAnime: (Anime) -> Unit,
    onSeeAll: (() -> Unit)? = null,
) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.weight(1f),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            if (onSeeAll != null) {
                TextButton(onClick = onSeeAll) { Text(stringResource(R.string.lab_see_all)) }
            }
        }
        LazyRow(
            contentPadding = PaddingValues(horizontal = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            items(entries, key = { it.url }) { anime ->
                Surface(
                    modifier = Modifier
                        .width(112.dp)
                        .clip(MaterialTheme.shapes.medium)
                        .clickable { onOpenAnime(anime) },
                    shape = MaterialTheme.shapes.medium,
                    color = MaterialTheme.colorScheme.surfaceContainerLow,
                ) {
                    Column {
                        ItemCover.Book(data = anime, modifier = Modifier.fillMaxWidth())
                        Text(
                            text = anime.title,
                            style = MaterialTheme.typography.labelLarge,
                            minLines = 2,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(8.dp),
                        )
                    }
                }
            }
        }
    }
}
