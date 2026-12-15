plugins {
    `kotlin-dsl`
}

dependencies {
    implementation(androidx.gradle)
    implementation(kotlinx.gradle)
    implementation(kotlinx.compose.compiler.gradle)
    implementation(libs.spotless.gradle)
    implementation(gradleApi())

    implementation(files(libs.javaClass.superclass.protectionDomain.codeSource.location))
    implementation(files(androidx.javaClass.superclass.protectionDomain.codeSource.location))
    implementation(files(compose.javaClass.superclass.protectionDomain.codeSource.location))
    implementation(files(kotlinx.javaClass.superclass.protectionDomain.codeSource.location))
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
    mavenCentral()
    google()
}
