package eu.kanade.presentation.more.settings.screen.about

import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.core.net.toUri
import androidx.work.WorkInfo
import androidx.work.WorkManager
import cafe.adriel.voyager.navigator.LocalNavigator
import cafe.adriel.voyager.navigator.currentOrThrow
import eu.kanade.presentation.components.AppBar
import eu.kanade.presentation.more.settings.widget.TextPreferenceWidget
import eu.kanade.tachiyomi.BuildConfig
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.updater.NimivueBetaUpdate
import eu.kanade.tachiyomi.data.updater.NimivueBetaUpdateClient
import eu.kanade.tachiyomi.data.updater.NimivueBetaUpdateWork
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tachiyomi.presentation.core.components.ScrollbarLazyColumn
import tachiyomi.presentation.core.components.material.Scaffold

@Composable
internal fun NimivueBetaUpdatesContent() {
    val navigator = LocalNavigator.currentOrThrow
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var refresh by remember { mutableIntStateOf(0) }
    var checking by remember { mutableStateOf(true) }
    var checkFailed by remember { mutableStateOf(false) }
    var installFailed by remember { mutableStateOf(false) }
    var downloaded by remember { mutableStateOf(false) }
    var update by remember { mutableStateOf<NimivueBetaUpdate?>(null) }
    val workFlow = remember(context) {
        WorkManager.getInstance(context).getWorkInfosForUniqueWorkFlow(NimivueBetaUpdateWork.DOWNLOAD_WORK)
    }
    val workInfos by workFlow.collectAsState(initial = emptyList())
    val candidate = update
    val activeWork = workInfos.firstOrNull { !it.state.isFinished }
    val completedWork = workInfos.firstOrNull {
        it.outputData.getInt(NimivueBetaUpdateWork.KEY_VERSION, -1) == candidate?.versionCode
    }

    LaunchedEffect(refresh) {
        checking = true
        checkFailed = false
        installFailed = false
        try {
            update = NimivueBetaUpdateClient.findLatest(context.applicationContext)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            update = null
            checkFailed = true
        } finally {
            checking = false
        }
    }

    LaunchedEffect(candidate, activeWork?.state, completedWork?.state) {
        downloaded = withContext(Dispatchers.IO) {
            candidate != null && NimivueBetaUpdateClient.hasDownloaded(context, candidate)
        }
    }

    val message = when {
        checking -> stringResource(R.string.nimivue_beta_update_checking)
        checkFailed -> stringResource(R.string.nimivue_releases_failed)
        candidate != null -> stringResource(R.string.nimivue_beta_update_available)
        else -> stringResource(R.string.nimivue_beta_update_current)
    }
    Scaffold(
        topBar = {
            AppBar(
                title = stringResource(R.string.nimivue_beta_update_check),
                navigateUp = navigator::pop,
                scrollBehavior = it,
            )
        },
    ) { contentPadding ->
        ScrollbarLazyColumn(contentPadding = contentPadding) {
            item {
                TextPreferenceWidget(
                    title = message,
                    subtitle = stringResource(
                        R.string.nimivue_beta_update_installed,
                        BuildConfig.VERSION_NAME,
                        BuildConfig.VERSION_CODE,
                    ),
                )
            }
            if (!checking) {
                item {
                    TextPreferenceWidget(
                        title = stringResource(R.string.nimivue_releases_retry),
                        onPreferenceClick = { refresh++ },
                    )
                }
            }
            if (activeWork != null) {
                item {
                    val progress = activeWork.progress.getInt(NimivueBetaUpdateWork.KEY_PROGRESS, -1)
                    TextPreferenceWidget(
                        title = stringResource(R.string.nimivue_beta_update_downloading),
                        subtitle = if (progress >= 0) {
                            stringResource(R.string.nimivue_beta_update_progress, progress)
                        } else {
                            stringResource(R.string.nimivue_beta_update_waiting)
                        },
                    )
                }
                item {
                    TextPreferenceWidget(
                        title = stringResource(R.string.nimivue_beta_update_cancel),
                        onPreferenceClick = { NimivueBetaUpdateWork.cancel(context) },
                    )
                }
            } else if (!checking && candidate != null) {
                if (downloaded) {
                    item {
                        TextPreferenceWidget(
                            title = stringResource(R.string.nimivue_beta_update_install),
                            subtitle = stringResource(R.string.nimivue_beta_update_ready),
                            onPreferenceClick = {
                                scope.launch {
                                    installFailed = false
                                    try {
                                        NimivueBetaUpdateClient.install(context, candidate)
                                    } catch (e: CancellationException) {
                                        throw e
                                    } catch (_: Exception) {
                                        installFailed = true
                                    }
                                }
                            },
                        )
                    }
                } else {
                    item {
                        TextPreferenceWidget(
                            title = stringResource(R.string.nimivue_beta_update_download),
                            subtitle = stringResource(R.string.nimivue_beta_update_version, candidate.versionCode),
                            onPreferenceClick = {
                                NimivueBetaUpdateWork.download(context, candidate.versionCode)
                            },
                        )
                    }
                }
                if (completedWork?.state == WorkInfo.State.FAILED) {
                    item { TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_beta_update_failed)) }
                }
            }
            if (installFailed) {
                item {
                    TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_beta_update_install_failed))
                }
            }
            item {
                TextPreferenceWidget(
                    title = stringResource(R.string.nimivue_beta_update_notifications),
                    onPreferenceClick = {
                        val intent = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                                .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                        } else {
                            Intent(
                                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                "package:${context.packageName}".toUri(),
                            )
                        }
                        context.startActivity(intent)
                    },
                )
            }
            item {
                TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_beta_update_permission_note))
            }
            item {
                TextPreferenceWidget(subtitle = stringResource(R.string.nimivue_beta_update_security))
            }
        }
    }
}
