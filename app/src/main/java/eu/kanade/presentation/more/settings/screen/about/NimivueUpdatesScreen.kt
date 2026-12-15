package eu.kanade.presentation.more.settings.screen.about

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.res.stringResource
import cafe.adriel.voyager.navigator.LocalNavigator
import cafe.adriel.voyager.navigator.currentOrThrow
import eu.kanade.presentation.components.AppBar
import eu.kanade.presentation.more.settings.widget.TextPreferenceWidget
import eu.kanade.presentation.util.Screen
import eu.kanade.tachiyomi.BuildConfig
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.updater.NimivueBetaUpdateClient
import eu.kanade.tachiyomi.data.updater.NimivueReleaseChecker
import eu.kanade.tachiyomi.data.updater.NimivueReleaseChecker.Status
import tachiyomi.presentation.core.components.ScrollbarLazyColumn
import tachiyomi.presentation.core.components.material.Scaffold

class NimivueUpdatesScreen : Screen() {
    @Composable
    override fun Content() {
        if (NimivueBetaUpdateClient.enabled) {
            NimivueBetaUpdatesContent()
            return
        }
        val navigator = LocalNavigator.currentOrThrow
        val uriHandler = LocalUriHandler.current
        val beta = BuildConfig.APPLICATION_ID.endsWith(".beta") || BuildConfig.DEBUG
        var refresh by remember { mutableIntStateOf(0) }
        var status by remember { mutableStateOf<Status>(Status.Checking) }

        LaunchedEffect(refresh) {
            status = Status.Checking
            status = NimivueReleaseChecker.check(BuildConfig.VERSION_NAME, beta)
        }

        val message = when (val result = status) {
            Status.Checking -> stringResource(R.string.nimivue_releases_checking)
            Status.NoRelease -> stringResource(R.string.nimivue_releases_none)
            Status.Current -> stringResource(R.string.nimivue_releases_current)
            Status.Failed -> stringResource(R.string.nimivue_releases_failed)
            is Status.Available -> stringResource(R.string.nimivue_releases_available, result.version)
        }
        Scaffold(
            topBar = {
                AppBar(
                    title = stringResource(R.string.nimivue_check_releases),
                    navigateUp = navigator::pop,
                    scrollBehavior = it,
                )
            },
        ) { contentPadding ->
            ScrollbarLazyColumn(contentPadding = contentPadding) {
                item {
                    TextPreferenceWidget(title = message, subtitle = BuildConfig.VERSION_NAME)
                }
                if (beta) {
                    item {
                        TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_releases_beta_note))
                    }
                }
                val available = status as? Status.Available
                if (available != null) {
                    item {
                        TextPreferenceWidget(
                            title = stringResource(R.string.nimivue_releases_open),
                            onPreferenceClick = { uriHandler.openUri(available.releaseUrl) },
                        )
                    }
                }
                item {
                    TextPreferenceWidget(
                        title = stringResource(R.string.nimivue_releases_all),
                        onPreferenceClick = { uriHandler.openUri(NimivueReleaseChecker.RELEASES_URL) },
                    )
                }
                if (status != Status.Checking) {
                    item {
                        TextPreferenceWidget(
                            title = stringResource(R.string.nimivue_releases_retry),
                            onPreferenceClick = { refresh++ },
                        )
                    }
                }
                item {
                    TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_releases_security))
                }
            }
        }
    }
}
