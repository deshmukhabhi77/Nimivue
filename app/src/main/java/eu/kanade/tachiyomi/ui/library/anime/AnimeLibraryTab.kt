// Modified for Nimivue by Dhiyugata Systems (under Swaraj Enterprises).

package eu.kanade.tachiyomi.ui.library.anime

import androidx.activity.compose.BackHandler
import androidx.compose.animation.graphics.ExperimentalAnimationGraphicsApi
import androidx.compose.animation.graphics.res.animatedVectorResource
import androidx.compose.animation.graphics.res.rememberAnimatedVectorPainter
import androidx.compose.animation.graphics.vector.AnimatedImageVector
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.HelpOutline
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.util.fastAll
import cafe.adriel.voyager.core.model.rememberScreenModel
import cafe.adriel.voyager.navigator.LocalNavigator
import cafe.adriel.voyager.navigator.Navigator
import cafe.adriel.voyager.navigator.currentOrThrow
import cafe.adriel.voyager.navigator.tab.LocalTabNavigator
import cafe.adriel.voyager.navigator.tab.TabOptions
import eu.kanade.domain.base.BasePreferences
import eu.kanade.domain.source.anime.interactor.GetAnimeIncognitoState
import eu.kanade.domain.source.service.SourcePreferences
import eu.kanade.presentation.category.components.ChangeCategoryDialog
import eu.kanade.presentation.components.AppBar
import eu.kanade.presentation.entries.components.LibraryBottomActionMenu
import eu.kanade.presentation.library.DeleteLibraryEntryDialog
import eu.kanade.presentation.library.anime.AnimeDiscoveryHome
import eu.kanade.presentation.library.anime.AnimeDiscoveryToolbar
import eu.kanade.presentation.library.anime.AnimeHomeModeBar
import eu.kanade.presentation.library.anime.AnimeLibraryContent
import eu.kanade.presentation.library.anime.AnimeLibrarySettingsDialog
import eu.kanade.presentation.library.anime.DefaultAnimeSourceDialog
import eu.kanade.presentation.library.components.LibraryToolbar
import eu.kanade.presentation.more.onboarding.GETTING_STARTED_URL
import eu.kanade.presentation.util.Tab
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.library.anime.AnimeLibraryUpdateJob
import eu.kanade.tachiyomi.ui.browse.anime.source.browse.BrowseAnimeSourceScreen
import eu.kanade.tachiyomi.ui.browse.anime.source.globalsearch.GlobalAnimeSearchScreen
import eu.kanade.tachiyomi.ui.category.CategoriesTab
import eu.kanade.tachiyomi.ui.entries.anime.AnimeScreen
import eu.kanade.tachiyomi.ui.home.HomeScreen
import eu.kanade.tachiyomi.ui.main.MainActivity
import eu.kanade.tachiyomi.ui.player.settings.PlayerPreferences
import kotlinx.collections.immutable.persistentListOf
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch
import tachiyomi.core.common.i18n.stringResource
import tachiyomi.core.common.util.lang.launchIO
import tachiyomi.domain.category.model.Category
import tachiyomi.domain.entries.anime.model.Anime
import tachiyomi.domain.items.episode.model.Episode
import tachiyomi.domain.library.anime.LibraryAnime
import tachiyomi.i18n.MR
import tachiyomi.i18n.aniyomi.AYMR
import tachiyomi.presentation.core.components.material.Scaffold
import tachiyomi.presentation.core.i18n.stringResource
import tachiyomi.presentation.core.screens.EmptyScreen
import tachiyomi.presentation.core.screens.EmptyScreenAction
import tachiyomi.presentation.core.screens.LoadingScreen
import tachiyomi.source.local.entries.anime.isLocal
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.get
import uy.kohesive.injekt.injectLazy
import androidx.compose.ui.res.stringResource as androidStringResource
import tachiyomi.presentation.core.util.collectAsState as collectPreferenceAsState

data object AnimeLibraryTab : Tab {

    @OptIn(ExperimentalAnimationGraphicsApi::class)
    override val options: TabOptions
        @Composable
        get() {
            val title = AYMR.strings.label_anime_library
            val isSelected = LocalTabNavigator.current.current.key == key
            val image = AnimatedImageVector.animatedVectorResource(
                R.drawable.anim_animelibrary_leave,
            )
            return TabOptions(
                index = 0u,
                title = stringResource(title),
                icon = rememberAnimatedVectorPainter(image, isSelected),
            )
        }

    override suspend fun onReselect(navigator: Navigator) {
        requestOpenSettingsSheet()
    }

    @OptIn(ExperimentalMaterial3Api::class)
    @Composable
    override fun Content() {
        val navigator = LocalNavigator.currentOrThrow
        val context = LocalContext.current
        val scope = rememberCoroutineScope()
        val haptic = LocalHapticFeedback.current

        val screenModel = rememberScreenModel { AnimeLibraryScreenModel() }
        val settingsScreenModel = rememberScreenModel { AnimeLibrarySettingsScreenModel() }
        val state by screenModel.state.collectAsState()

        val sourcePreferences = remember { Injekt.get<SourcePreferences>() }
        val basePreferences = remember { Injekt.get<BasePreferences>() }
        val getIncognitoState = remember { Injekt.get<GetAnimeIncognitoState>() }
        val defaultSourceId by sourcePreferences.defaultAnimeHomeSource().collectPreferenceAsState()
        val preferredSourceIds by sourcePreferences.preferredAnimeHomeSources().collectPreferenceAsState()
        val downloadedOnly by basePreferences.downloadedOnly().collectPreferenceAsState()
        val incognitoSourceId = defaultSourceId.takeUnless { it == -1L }
        val sourceIncognito by remember(incognitoSourceId) {
            getIncognitoState.subscribe(incognitoSourceId)
        }.collectAsState(initial = getIncognitoState.await(incognitoSourceId))
        var showLibrary by rememberSaveable(defaultSourceId) { mutableStateOf(false) }
        var showSourcePicker by rememberSaveable { mutableStateOf(false) }
        var openingAnime by remember { mutableStateOf(false) }
        val discoveryAllowed = defaultSourceId != -1L && !downloadedOnly && !sourceIncognito
        val showDiscovery =
            discoveryAllowed && !showLibrary && state.searchQuery == null && !state.selectionMode
        val discoveryModel = rememberScreenModel { AnimeDiscoveryScreenModel(context.applicationContext) }
        val discoveryState by discoveryModel.state.collectAsState()
        val discoveryLibrary = remember(state.library, showDiscovery) {
            if (showDiscovery) {
                state.library.values.asSequence()
                    .flatten()
                    .map { it.libraryAnime }
                    .distinctBy { it.id }
                    .toList()
            } else {
                emptyList()
            }
        }
        val watching = remember(discoveryLibrary) {
            discoveryLibrary.filter { (it.hasStarted || it.lastSeen > 0L) && it.unseenCount > 0L }
                .sortedByDescending { it.lastSeen }
                .take(12)
        }
        val selectSource: (Long) -> Unit = { id ->
            if (id != -1L) {
                val preference = sourcePreferences.preferredAnimeHomeSources()
                preference.set(preference.get() + id.toString())
            }
            sourcePreferences.defaultAnimeHomeSource().set(id)
            showLibrary = false
        }

        val snackbarHostState = remember { SnackbarHostState() }

        val onClickRefresh: (Category?) -> Boolean = { category ->
            val started = AnimeLibraryUpdateJob.startNow(context, category)
            scope.launch {
                val msgRes = if (started) MR.strings.updating_category else MR.strings.update_already_running
                snackbarHostState.showSnackbar(context.stringResource(msgRes))
            }
            started
        }

        suspend fun openEpisode(episode: Episode) {
            val playerPreferences: PlayerPreferences by injectLazy()
            val extPlayer = playerPreferences.alwaysUseExternalPlayer().get()
            MainActivity.startPlayerActivity(context, episode.animeId, episode.id, extPlayer)
        }

        val resumeFromLibrary: (LibraryAnime) -> Unit = { item ->
            scope.launchIO {
                val episode = screenModel.getNextUnseenEpisode(item.anime)
                if (episode != null) {
                    openEpisode(episode)
                } else {
                    scope.launch { navigator.push(AnimeScreen(item.anime.id)) }
                }
            }
            Unit
        }

        val defaultTitle = stringResource(AYMR.strings.label_anime_library)
        val defaultSourceTitle = androidStringResource(R.string.lab_default_anime_source)

        Scaffold(
            topBar = { scrollBehavior ->
                Column {
                    if (showDiscovery) {
                        AnimeDiscoveryToolbar(
                            title = defaultTitle,
                            sourceName = discoveryState.sourceName.takeIf {
                                discoveryState.sourceId == defaultSourceId
                            },
                            onSearch = { navigator.push(BrowseAnimeSourceScreen(defaultSourceId, "")) },
                            onChooseSource = { showSourcePicker = true },
                            onRefresh = { discoveryModel.requestRefresh() },
                            scrollBehavior = scrollBehavior,
                        )
                    } else {
                        val title = state.getToolbarTitle(
                            defaultTitle = defaultTitle,
                            defaultCategoryTitle = stringResource(MR.strings.label_default),
                            page = screenModel.activeCategoryIndex,
                        )
                        val tabVisible = state.showCategoryTabs && state.categories.size > 1
                        LibraryToolbar(
                            hasActiveFilters = state.hasActiveFilters,
                            selectedCount = state.selection.size,
                            title = title,
                            onClickUnselectAll = screenModel::clearSelection,
                            onClickSelectAll = { screenModel.selectAll(screenModel.activeCategoryIndex) },
                            onClickInvertSelection = {
                                screenModel.invertSelection(
                                    screenModel.activeCategoryIndex,
                                )
                            },
                            onClickFilter = screenModel::showSettingsDialog,
                            onClickRefresh = {
                                onClickRefresh(
                                    state.categories.getOrNull(screenModel.activeCategoryIndex),
                                )
                            },
                            onClickGlobalUpdate = { onClickRefresh(null) },
                            onClickOpenRandomEntry = {
                                scope.launch {
                                    val randomItem = screenModel.getRandomAnimelibItemForCurrentCategory()
                                    if (randomItem != null) {
                                        navigator.push(AnimeScreen(randomItem.libraryAnime.anime.id))
                                    } else {
                                        snackbarHostState.showSnackbar(
                                            context.stringResource(MR.strings.information_no_entries_found),
                                        )
                                    }
                                }
                            },
                            searchQuery = state.searchQuery,
                            onSearchQueryChange = screenModel::search,
                            scrollBehavior = scrollBehavior.takeIf { !tabVisible }, // For scroll overlay when no tab
                            extraOverflowAction = AppBar.OverflowAction(
                                title = defaultSourceTitle,
                                onClick = { showSourcePicker = true },
                            ),
                        )
                    }
                    if (discoveryAllowed && state.searchQuery == null && !state.selectionMode) {
                        AnimeHomeModeBar(
                            showingDiscovery = showDiscovery,
                            onDiscover = { showLibrary = false },
                            onLibrary = { showLibrary = true },
                        )
                    }
                }
            },
            bottomBar = {
                LibraryBottomActionMenu(
                    visible = state.selectionMode,
                    onChangeCategoryClicked = screenModel::openChangeCategoryDialog,
                    onMarkAsViewedClicked = { screenModel.markSeenSelection(true) },
                    onMarkAsUnviewedClicked = { screenModel.markSeenSelection(false) },
                    onDownloadClicked = screenModel::runDownloadActionSelection
                        .takeIf { state.selection.fastAll { !it.anime.isLocal() } },
                    onDeleteClicked = screenModel::openDeleteAnimeDialog,
                    isManga = false,
                )
            },
            snackbarHost = { SnackbarHost(hostState = snackbarHostState) },
        ) { contentPadding ->
            when {
                showDiscovery -> AnimeDiscoveryHome(
                    model = discoveryModel,
                    sourceId = defaultSourceId,
                    contentPadding = contentPadding,
                    watching = watching,
                    library = discoveryLibrary,
                    preferredSourceIds = preferredSourceIds,
                    onSwitchSource = selectSource,
                    onOpenGenre = { genre ->
                        navigator.push(BrowseAnimeSourceScreen(defaultSourceId, null, initialGenre = genre))
                    },
                    onResume = resumeFromLibrary,
                    onOpenAnime = { anime ->
                        if (!openingAnime) {
                            openingAnime = true
                            scope.launch {
                                try {
                                    val local = discoveryModel.openAnime(anime)
                                    if (sourcePreferences.defaultAnimeHomeSource().get() == anime.source) {
                                        navigator.push(AnimeScreen(local.id))
                                    }
                                } catch (e: CancellationException) {
                                    throw e
                                } catch (_: Exception) {
                                    snackbarHostState.showSnackbar(context.getString(R.string.lab_source_open_failed))
                                } finally {
                                    openingAnime = false
                                }
                            }
                        }
                    },
                    onOpenSource = { query -> navigator.push(BrowseAnimeSourceScreen(defaultSourceId, query)) },
                    onChooseSource = { showSourcePicker = true },
                )
                state.isLoading -> LoadingScreen(Modifier.padding(contentPadding))
                state.searchQuery.isNullOrEmpty() && !state.hasActiveFilters && state.isLibraryEmpty -> {
                    val handler = LocalUriHandler.current
                    EmptyScreen(
                        stringRes = MR.strings.information_empty_library,
                        modifier = Modifier.padding(contentPadding),
                        actions = persistentListOf(
                            EmptyScreenAction(
                                stringRes = MR.strings.getting_started_guide,
                                icon = Icons.AutoMirrored.Outlined.HelpOutline,
                                onClick = { handler.openUri(GETTING_STARTED_URL) },
                            ),
                        ),
                    )
                }
                else -> {
                    AnimeLibraryContent(
                        categories = state.categories,
                        searchQuery = state.searchQuery,
                        selection = state.selection,
                        contentPadding = contentPadding,
                        currentPage = { screenModel.activeCategoryIndex },
                        hasActiveFilters = state.hasActiveFilters,
                        showPageTabs = state.showCategoryTabs || !state.searchQuery.isNullOrEmpty(),
                        onChangeCurrentPage = { screenModel.activeCategoryIndex = it },
                        onAnimeClicked = { navigator.push(AnimeScreen(it)) },
                        onContinueWatchingClicked = resumeFromLibrary.takeIf { state.showAnimeContinueButton },
                        onResumeFromHome = resumeFromLibrary,
                        onToggleSelection = screenModel::toggleSelection,
                        onToggleRangeSelection = {
                            screenModel.toggleRangeSelection(it)
                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                        },
                        onRefresh = onClickRefresh,
                        onGlobalSearchClicked = {
                            navigator.push(
                                GlobalAnimeSearchScreen(screenModel.state.value.searchQuery ?: ""),
                            )
                        },
                        getNumberOfAnimeForCategory = { state.getAnimeCountForCategory(it) },
                        getDisplayMode = { screenModel.getDisplayMode() },
                        getColumnsForOrientation = {
                            screenModel.getColumnsPreferenceForCurrentOrientation(
                                it,
                            )
                        },
                    ) { state.getAnimelibItemsByPage(it) }
                }
            }
        }

        if (showSourcePicker) {
            DefaultAnimeSourceDialog(
                selectedSourceId = defaultSourceId,
                preferredSourceIds = preferredSourceIds,
                onTogglePreferred = { id ->
                    val preference = sourcePreferences.preferredAnimeHomeSources()
                    val current = preference.get()
                    val key = id.toString()
                    preference.set(if (key in current) current - key else current + key)
                },
                onSelect = {
                    selectSource(it)
                    showSourcePicker = false
                },
                onDismiss = { showSourcePicker = false },
            )
        }

        val onDismissRequest = screenModel::closeDialog
        when (val dialog = state.dialog) {
            is AnimeLibraryScreenModel.Dialog.SettingsSheet -> run {
                val category = state.categories.getOrNull(screenModel.activeCategoryIndex)
                if (category == null) {
                    onDismissRequest()
                    return@run
                }
                AnimeLibrarySettingsDialog(
                    onDismissRequest = onDismissRequest,
                    screenModel = settingsScreenModel,
                    category = category,
                )
            }
            is AnimeLibraryScreenModel.Dialog.ChangeCategory -> {
                ChangeCategoryDialog(
                    initialSelection = dialog.initialSelection,
                    onDismissRequest = onDismissRequest,
                    onEditCategories = {
                        screenModel.clearSelection()
                        navigator.push(CategoriesTab)
                    },
                    onConfirm = { include, exclude ->
                        screenModel.clearSelection()
                        screenModel.setAnimeCategories(dialog.anime, include, exclude)
                    },
                )
            }
            is AnimeLibraryScreenModel.Dialog.DeleteAnime -> {
                DeleteLibraryEntryDialog(
                    containsLocalEntry = dialog.anime.any(Anime::isLocal),
                    onDismissRequest = onDismissRequest,
                    onConfirm = { deleteAnime, deleteEpisode ->
                        screenModel.removeAnimes(dialog.anime, deleteAnime, deleteEpisode)
                        screenModel.clearSelection()
                    },
                    isManga = false,
                )
            }
            null -> {}
        }

        BackHandler(enabled = state.selectionMode || state.searchQuery != null) {
            when {
                state.selectionMode -> screenModel.clearSelection()
                state.searchQuery != null -> screenModel.search(null)
            }
        }

        LaunchedEffect(state.selectionMode, state.dialog) {
            HomeScreen.showBottomNav(!state.selectionMode)
        }

        LaunchedEffect(state.isLoading, showDiscovery) {
            if (!state.isLoading || showDiscovery) {
                (context as? MainActivity)?.ready = true
            }
        }

        LaunchedEffect(Unit) {
            launch { queryEvent.receiveAsFlow().collect(screenModel::search) }
            launch {
                requestSettingsSheetEvent.receiveAsFlow().collectLatest {
                    showLibrary = true
                    screenModel.showSettingsDialog()
                }
            }
        }
    }

    // For invoking search from other screen
    private val queryEvent = Channel<String>()
    suspend fun search(query: String) = queryEvent.send(query)

    // For opening settings sheet in LibraryController
    private val requestSettingsSheetEvent = Channel<Unit>()
    private suspend fun requestOpenSettingsSheet() = requestSettingsSheetEvent.send(Unit)
}
