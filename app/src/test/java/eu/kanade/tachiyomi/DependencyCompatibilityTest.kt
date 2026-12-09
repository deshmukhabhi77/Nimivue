package eu.kanade.tachiyomi

import com.google.common.util.concurrent.Futures
import kotlinx.coroutines.guava.await
import kotlinx.coroutines.runBlocking
import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class DependencyCompatibilityTest {

    @Test
    fun `HTML source links retain relative URL resolution`() {
        val doc = Jsoup.parse(
            """<a class="episode" href="/episode/1">Episode 1</a>""",
            "https://example.org/catalogue",
        )
        val link = doc.selectFirst("a.episode")!!
        assertEquals("Episode 1", link.text())
        assertEquals("https://example.org/episode/1", link.absUrl("href"))
    }

    @Test
    fun `XML source metadata remains readable`() {
        val doc = Jsoup.parse(
            """<feed xmlns="urn:example"><entry><title>Episode 1</title></entry></feed>""",
            "",
            Parser.xmlParser(),
        )
        assertEquals("Episode 1", doc.selectFirst("entry > title")?.text())
    }

    @Test
    fun `Guava future remains compatible with coroutine await`() = runBlocking {
        assertEquals("ready", Futures.immediateFuture("ready").await())
    }
}
