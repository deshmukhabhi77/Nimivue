package eu.kanade.tachiyomi.ui.deeplink

import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class DeepLinkScreenTypeTest {

    @Test
    fun explicitSearchTypesKeepTheirRouting() {
        assertEquals(DeepLinkScreenType.ANIME, parseDeepLinkScreenType("ANIME"))
        assertEquals(DeepLinkScreenType.MANGA, parseDeepLinkScreenType("MANGA"))
    }

    @Test
    fun missingAndBlankTypesKeepAnimeDefault() {
        for (value in listOf(null, "", " ", "\t\n")) {
            assertEquals(DeepLinkScreenType.ANIME, parseDeepLinkScreenType(value))
        }
    }

    @Test
    fun unsupportedNonblankTypesUseAnimeDefault() {
        for (value in listOf("VIDEO", "MANGA,ANIME", "unsupported")) {
            assertEquals(DeepLinkScreenType.ANIME, parseDeepLinkScreenType(value))
        }
    }

    @Test
    fun enumNamesRemainCaseSensitiveAndUntrimmed() {
        for (value in listOf("manga", "Manga", " MANGA ", "MANGA\n")) {
            assertEquals(DeepLinkScreenType.ANIME, parseDeepLinkScreenType(value))
        }
    }
}
