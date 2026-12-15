pluginManagement {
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
