package eu.kanade.tachiyomi.ui.deeplink

enum class DeepLinkScreenType {
    ANIME,
    MANGA,
}

/** Unknown search types use the same default as a missing or blank intent extra. */
internal fun parseDeepLinkScreenType(value: String?): DeepLinkScreenType {
    return DeepLinkScreenType.entries.firstOrNull { it.name == value } ?: DeepLinkScreenType.ANIME
}
