pluginManagement {
    resolutionStrategy {
        eachPlugin {
            val regex = "com.android.(library|application)".toRegex()
            if (regex matches requested.id.id) {
                useModule("com.android.tools.build:gradle:${requested.version}")
            }
        }
    }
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
        google()
        mavenCentral()
        maven(url = "https://www.jitpack.io")
    }
}

dependencyResolutionManagement {
    versionCatalogs {
        create("kotlinx") {
            from(files("gradle/kotlinx.versions.toml"))
        }
        create("androidx") {
            from(files("gradle/androidx.versions.toml"))
        }
        create("compose") {
            from(files("gradle/compose.versions.toml"))
        }
        create("aniyomilibs") {
            from(files("gradle/aniyomi.versions.toml"))
        }
    }
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        // CI-only alternate endpoint for the two groups observed returning HTTP 429.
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
                }
            }
        }
        mavenCentral()
        google()
        maven(url = "https://www.jitpack.io")
    }
}

plugins {
    id("org.gradle.toolchains.foojay-resolver-convention") version "0.9.0"
}

enableFeaturePreview("TYPESAFE_PROJECT_ACCESSORS")

rootProject.name = "Aniyomi"
include(":app")
include(":core-metadata")
include(":core:archive")
include(":core:common")
include(":data")
include(":domain")
include(":i18n")
include(":i18n-aniyomi")
include(":macrobenchmark")
include(":presentation-core")
include(":presentation-widget")
include(":source-api")
include(":source-local")
