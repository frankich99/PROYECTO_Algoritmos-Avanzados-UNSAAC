import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val keystoreProperties = Properties()
val keystorePropertiesFile = rootProject.file("key.properties")
val hasReleaseKeystore = keystorePropertiesFile.isFile
if (hasReleaseKeystore) {
    FileInputStream(keystorePropertiesFile).use { keystoreProperties.load(it) }
}

android {
    namespace = "com.unsaac.rutas_cusco_mobile"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "com.unsaac.rutas_cusco_mobile"
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    signingConfigs {
        if (hasReleaseKeystore) {
            create("release") {
                keyAlias = requireNotNull(keystoreProperties.getProperty("keyAlias")) {
                    "Falta 'keyAlias' en android/key.properties."
                }
                keyPassword = requireNotNull(keystoreProperties.getProperty("keyPassword")) {
                    "Falta 'keyPassword' en android/key.properties."
                }
                val storeFilePath = requireNotNull(keystoreProperties.getProperty("storeFile")) {
                    "Falta 'storeFile' en android/key.properties."
                }
                storeFile = file(storeFilePath)
                storePassword = requireNotNull(keystoreProperties.getProperty("storePassword")) {
                    "Falta 'storePassword' en android/key.properties."
                }
            }
        }
    }

    buildTypes {
        release {
            // Usa android/key.properties (no versionado) cuando existe; mantiene
            // firma de depuración únicamente para compilaciones locales/CI sin keystore.
            signingConfig = if (hasReleaseKeystore) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
