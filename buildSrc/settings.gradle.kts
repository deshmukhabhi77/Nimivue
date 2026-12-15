pluginManagement {
    repositories {
        // CI-only alternate endpoint for build dependencies observed returning HTTP 429.
        val centralMirror = when (System.getenv("NIMIVUE_CENTRAL_MIRROR")) {
            "google" -> "https://maven-central.storage-download.googleapis.com/maven2/"
            "repo1" -> "https://repo1.maven.org/maven2/"
            else -> null
        }
        if (centralMirror != null) {
            maven(centralMirror) {
                name = "NimivueScopedCentralMirror"
                content {
                    includeGroup("com.google.code.gson")
                    includeGroup("org.jetbrains.kotlin")
                    includeModule("org.jetbrains", "annotations")
                    includeModule("org.sonatype.oss", "oss-parent")
                    includeModule("org.jetbrains.kotlinx", "kotlinx-coroutines-bom")
                    includeModule("org.jetbrains.kotlinx", "kotlinx-coroutines-core-jvm")
                    includeModule("org.jetbrains.intellij.deps", "trove4j")
                    includeModule("com.diffplug.spotless", "spotless-lib")
                    includeModule("com.diffplug.spotless", "spotless-lib-extra")
                    includeModule("com.squareup", "javawriter")
                    includeModule("org.ow2.asm", "asm")
                    includeModule("org.ow2", "ow2")
                }
            }
        }
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    versionCatalogs {
        create("libs") {
            from(files("../gradle/libs.versions.toml"))
        }
        create("androidx") {
            from(files("../gradle/androidx.versions.toml"))
        }
        create("compose") {
            from(files("../gradle/compose.versions.toml"))
        }
        create("kotlinx") {
            from(files("../gradle/kotlinx.versions.toml"))
        }
        create("aniyomilibs") {
            from(files("../gradle/aniyomi.versions.toml"))
        }
    }
}

rootProject.name = "Aniyomi"
