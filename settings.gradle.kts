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
        // Experiment 12: a single verified SQLite AAR, never a default dependency.
        providers.gradleProperty("nimivue-hybrid-sqlite-repo").orNull?.let { path ->
            require(providers.gradleProperty("nimivue-hybrid-arm64").orNull == "true") {
                "The hybrid SQLite mirror requires explicit ARM64 experiment mode."
            }
            require(!providers.gradleProperty("nimivue-native-probe-repo").isPresent) {
                "Do not combine the independent native integration experiments."
            }
            exclusiveContent {
                forRepository {
                    maven {
                        url = uri(path)
                        metadataSources {
                            mavenPom()
                            ignoreGradleMetadataRedirection()
                        }
                    }
                }
                filter {
                    includeModule("com.github.requery", "sqlite-android")
                }
            }
        }
        // Experiment 12.1: QuickJS trial only, alongside the verified SQLite mirror.
        providers.gradleProperty("nimivue-hybrid-quickjs-repo").orNull?.let { path ->
            require(providers.gradleProperty("nimivue-hybrid-arm64").orNull == "true") {
                "QuickJS hybrid requires explicit ARM64 experiment mode."
            }
            require(providers.gradleProperty("nimivue-hybrid-sqlite-repo").isPresent) {
                "QuickJS trial must preserve the SQLite hybrid."
            }
            require(!providers.gradleProperty("nimivue-native-probe-repo").isPresent) {
                "Do not combine independent native integration experiments."
            }
            exclusiveContent {
                forRepository {
                    maven {
                        url = uri(path)
                        metadataSources {
                            mavenPom()
                            ignoreGradleMetadataRedirection()
                        }
                    }
                }
                filter {
                    includeModule("app.cash.quickjs", "quickjs-android")
                }
            }
        }
        // Experiment 12.2: one TorrServer replacement after SQLite and QuickJS.
        providers.gradleProperty("nimivue-hybrid-torrserver-repo").orNull?.let { path ->
            require(providers.gradleProperty("nimivue-hybrid-arm64").orNull == "true") {
                "TorrServer hybrid requires explicit ARM64 experiment mode."
            }
            require(
                providers.gradleProperty("nimivue-hybrid-sqlite-repo").isPresent &&
                    providers.gradleProperty("nimivue-hybrid-quickjs-repo").isPresent,
            ) {
                "TorrServer trial must preserve the SQLite and QuickJS hybrid."
            }
            require(!providers.gradleProperty("nimivue-native-probe-repo").isPresent) {
                "Do not combine independent native integration experiments."
            }
            exclusiveContent {
                forRepository {
                    maven {
                        url = uri(path)
                        metadataSources {
                            mavenPom()
                            ignoreGradleMetadataRedirection()
                        }
                    }
                }
                filter {
                    includeModule("io.github.secozzi", "torrserver")
                }
            }
        }
        // Opt-in local mirror for the isolated ARM64 native integration only.
        providers.gradleProperty("nimivue-native-probe-repo").orNull?.let { path ->
            exclusiveContent {
                forRepository {
                    maven {
                        url = uri(path)
                        metadataSources {
                            mavenPom()
                            ignoreGradleMetadataRedirection()
                        }
                    }
                }
                filter {
                    includeModule("com.github.aniyomiorg", "aniyomi-mpv-lib")
                    includeModule("com.github.jmir1", "ffmpeg-kit")
                    includeModule("io.github.secozzi", "torrserver")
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
