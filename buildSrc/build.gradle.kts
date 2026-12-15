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
    mavenCentral()
    google()
}
