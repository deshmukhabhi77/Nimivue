package eu.kanade.tachiyomi.data.updater

import com.google.common.collect.HashBiMap
import com.google.common.util.concurrent.SettableFuture
import kotlinx.coroutines.guava.await
import kotlinx.coroutines.runBlocking
import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import org.jsoup.safety.Safelist
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertFalse
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class MavenSecurityDependencyTest {

    @Test
    fun htmlSelectorsAndRelativeLinksRemainCompatible() {
        val document = Jsoup.parse(
            "<article><a class='chapter' href='/chapter/1'>Chapter 1</a></article>",
            "https://example.invalid/",
        )
        val link = document.select("article > a.chapter").single()
        assertEquals("Chapter 1", link.text())
        assertEquals("https://example.invalid/chapter/1", link.absUrl("href"))
    }

    @Test
    fun xmlParsingRetainsNestedElementsAndNamespaceAttributes() {
        val xml = "<root xmlns:x='urn:sample'><x:item id='1'>Title</x:item></root>"
        val document = Jsoup.parse(xml, "", Parser.xmlParser())
        val child = document.selectFirst("root")!!.child(0)
        assertEquals("x:item", child.tagName())
        assertEquals("1", child.attr("id"))
        assertEquals("Title", child.text())
    }

    @Test
    fun cleanerPreservesExpectedTextWithoutActiveScript() {
        val cleaned = Jsoup.clean("<p>Hello <b>world</b></p><script>ignored()</script>", Safelist.basic())
        assertTrue(cleaned.contains("<b>world</b>"))
        assertFalse(cleaned.contains("<script"))
    }

    @Test
    fun guavaBidirectionalMapRetainsReverseLookup() {
        val map = HashBiMap.create<String, Int>()
        map["first"] = 1
        map["second"] = 2
        assertEquals("first", map.inverse()[1])
        assertEquals(2, map["second"])
    }

    @Test
    fun coroutineBridgeAwaitsGuavaFuture() = runBlocking {
        val future = SettableFuture.create<String>()
        assertTrue(future.set("verified"))
        assertEquals("verified", future.await())
    }
}
