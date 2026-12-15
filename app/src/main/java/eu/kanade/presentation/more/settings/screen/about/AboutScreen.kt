// Modified for Nimivue by Dhiyugata Systems (under Swaraj Enterprises).

package eu.kanade.presentation.more.settings.screen.about

import android.text.TextUtils
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import cafe.adriel.voyager.navigator.LocalNavigator
import cafe.adriel.voyager.navigator.currentOrThrow
import eu.kanade.domain.ui.UiPreferences
import eu.kanade.presentation.components.AppBar
import eu.kanade.presentation.more.LogoHeader
import eu.kanade.presentation.more.settings.widget.TextPreferenceWidget
import eu.kanade.presentation.util.LocalBackPress
import eu.kanade.presentation.util.Screen
import eu.kanade.tachiyomi.BuildConfig
import eu.kanade.tachiyomi.R
import eu.kanade.tachiyomi.data.updater.NimivueBetaUpdateClient
import eu.kanade.tachiyomi.data.updater.RELEASE_URL
import eu.kanade.tachiyomi.util.CrashLogUtil
import eu.kanade.tachiyomi.util.lang.toDateTimestampString
import eu.kanade.tachiyomi.util.system.copyToClipboard
import eu.kanade.tachiyomi.util.system.isPreviewBuildType
import tachiyomi.i18n.MR
import tachiyomi.presentation.core.components.LinkIcon
import tachiyomi.presentation.core.components.ScrollbarLazyColumn
import tachiyomi.presentation.core.components.material.Scaffold
import tachiyomi.presentation.core.i18n.stringResource
import tachiyomi.presentation.core.icons.CustomIcons
import tachiyomi.presentation.core.icons.Github
import uy.kohesive.injekt.Injekt
import uy.kohesive.injekt.api.get
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId
import androidx.compose.ui.res.stringResource as androidStringResource

object AboutScreen : Screen() {

    @Composable
    override fun Content() {
        val context = LocalContext.current
        val uriHandler = LocalUriHandler.current
        val handleBack = LocalBackPress.current
        val navigator = LocalNavigator.currentOrThrow

        Scaffold(
            topBar = { scrollBehavior ->
                AppBar(
                    title = stringResource(MR.strings.pref_category_about),
                    navigateUp = if (handleBack != null) handleBack::invoke else null,
                    scrollBehavior = scrollBehavior,
                )
            },
        ) { contentPadding ->
            ScrollbarLazyColumn(
                contentPadding = contentPadding,
            ) {
                item {
                    LogoHeader()
                }

                item {
                    TextPreferenceWidget(
                        title = stringResource(MR.strings.version),
                        subtitle = getVersionName(withBuildDate = true),
                        onPreferenceClick = {
                            val deviceInfo = CrashLogUtil(context).getDebugInfo()
                            context.copyToClipboard("Debug information", deviceInfo)
                        },
                    )
                }

                item {
                    TextPreferenceWidget(
                        title = androidStringResource(R.string.nimivue_publisher),
                        subtitle = androidStringResource(R.string.nimivue_company),
                    )
                }
                item {
                    TextPreferenceWidget(
                        title = androidStringResource(R.string.nimivue_maintainer_label),
                        subtitle = androidStringResource(R.string.nimivue_maintainer),
                    )
                }
                item {
                    TextPreferenceWidget(
                        title = androidStringResource(R.string.nimivue_project_credits),
                        subtitle = androidStringResource(R.string.nimivue_credit_summary),
                        onPreferenceClick = {
                            val notices = context.assets.open("licenses/NOTICE.txt").bufferedReader().use {
                                it.readText()
                            }
                            navigator.push(
                                OpenSourceLibraryLicenseScreen(
                                    name = context.getString(R.string.nimivue_project_credits),
                                    website = "https://github.com/aniyomiorg/aniyomi",
                                    license = TextUtils.htmlEncode(notices).replace("\n", "<br>"),
                                ),
                            )
                        },
                    )
                }
                item {
                    TextPreferenceWidget(
                        title = "Apache License 2.0",
                        onPreferenceClick = {
                            val license = context.assets.open("licenses/Apache-2.0.txt").bufferedReader().use {
                                it.readText()
                            }
                            navigator.push(
                                OpenSourceLibraryLicenseScreen(
                                    name = "Apache License 2.0",
                                    website = "https://www.apache.org/licenses/LICENSE-2.0",
                                    license = TextUtils.htmlEncode(license).replace("\n", "<br>"),
                                ),
                            )
                        },
                    )
                }

                item {
                    TextPreferenceWidget(
                        title = androidStringResource(
                            if (NimivueBetaUpdateClient.enabled) {
                                R.string.nimivue_beta_update_check
                            } else {
                                R.string.nimivue_check_releases
                            },
                        ),
                        subtitle = androidStringResource(
                            if (NimivueBetaUpdateClient.enabled) {
                                R.string.nimivue_beta_update_summary
                            } else {
                                R.string.nimivue_check_releases_summary
                            },
                        ),
                        onPreferenceClick = { navigator.push(NimivueUpdatesScreen()) },
                    )
                }

                if (!BuildConfig.DEBUG) {
                    item {
                        TextPreferenceWidget(
                            title = stringResource(MR.strings.whats_new),
                            onPreferenceClick = { uriHandler.openUri(RELEASE_URL) },
                        )
                    }
                }

                item {
                    TextPreferenceWidget(
                        title = androidStringResource(R.string.nimivue_extension_guide),
                        subtitle = androidStringResource(R.string.nimivue_extension_guide_summary),
                        onPreferenceClick = {
                            uriHandler.openUri("https://deshmukhabhi77.github.io/Nimivue/extensions.html")
                        },
                    )
                }

                item {
                    TextPreferenceWidget(
                        title = stringResource(MR.strings.licenses),
                        onPreferenceClick = { navigator.push(OpenSourceLicensesScreen()) },
                    )
                }

                item {
                    TextPreferenceWidget(
                        title = stringResource(MR.strings.privacy_policy),
                        onPreferenceClick = {
                            uriHandler.openUri(
                                "https://github.com/deshmukhabhi77/Nimivue/blob/experiment-ui/PRIVACY.md",
                            )
                        },
                    )
                }

                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 8.dp),
                        horizontalArrangement = Arrangement.Center,
                    ) {
                        LinkIcon(
                            label = "GitHub",
                            icon = CustomIcons.Github,
                            url = "https://github.com/deshmukhabhi77/Nimivue",
                        )
                    }
                }
            }
        }
    }

    fun getVersionName(withBuildDate: Boolean): String {
        return when {
            BuildConfig.DEBUG -> {
                "Debug ${BuildConfig.COMMIT_SHA}".let {
                    if (withBuildDate) {
                        "$it (${getFormattedBuildTime()})"
                    } else {
                        it
                    }
                }
            }
            isPreviewBuildType -> {
                "Nimivue ${BuildConfig.VERSION_NAME}".let {
                    if (withBuildDate) {
                        "$it (${BuildConfig.COMMIT_SHA}, ${getFormattedBuildTime()})"
                    } else {
                        "$it (${BuildConfig.COMMIT_SHA})"
                    }
                }
            }
            else -> {
                "Nimivue ${BuildConfig.VERSION_NAME}".let {
                    if (withBuildDate) {
                        "$it (${getFormattedBuildTime()})"
                    } else {
                        it
                    }
                }
            }
        }
    }

    internal fun getFormattedBuildTime(): String {
        return try {
            LocalDateTime.ofInstant(
                Instant.parse(BuildConfig.BUILD_TIME),
                ZoneId.systemDefault(),
            )
                .toDateTimestampString(
                    UiPreferences.dateFormat(
                        Injekt.get<UiPreferences>().dateFormat().get(),
                    ),
                )
        } catch (e: Exception) {
            BuildConfig.BUILD_TIME
        }
    }
}
