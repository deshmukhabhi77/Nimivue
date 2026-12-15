package eu.kanade.tachiyomi.extension

import kotlinx.coroutines.CancellationException

internal suspend fun runIndependentExtensionChecks(
    checkAnime: suspend () -> Unit,
    checkManga: suspend () -> Unit,
    reportFailure: (Exception) -> Unit,
) {
    for (check in listOf(checkAnime, checkManga)) {
        try {
            check()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            reportFailure(e)
        }
    }
}
