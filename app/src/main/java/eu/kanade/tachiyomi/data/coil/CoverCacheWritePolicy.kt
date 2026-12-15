package eu.kanade.tachiyomi.data.coil

internal fun canWriteCoverCache(writeEnabled: Boolean, hasTarget: Boolean): Boolean {
    return writeEnabled && hasTarget
}
