plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "com.financas.aberto"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.financas.aberto"
        minSdk = 24
        targetSdk = 34
        versionCode = 2
        versionName = "1.0.1"

        // Chaquopy: ABI filters
        ndk {
            abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64")
        }
    }

    val releaseKeystorePath = System.getenv("OPENKOFRE_KEYSTORE_PATH")
    if (!releaseKeystorePath.isNullOrBlank()) {
        signingConfigs {
            create("release") {
                storeFile = file(releaseKeystorePath)
                storePassword = System.getenv("OPENKOFRE_STORE_PASSWORD")
                keyAlias = System.getenv("OPENKOFRE_KEY_ALIAS")
                keyPassword = System.getenv("OPENKOFRE_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            if (!releaseKeystorePath.isNullOrBlank()) {
                signingConfig = signingConfigs.getByName("release")
            }
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }

    kotlinOptions {
        jvmTarget = "11"
    }

    base {
        archivesName.set("OpenKofre-v${defaultConfig.versionName}")
    }
}

chaquopy {
    defaultConfig {
        // Python 3.11 — compatível com Chaquopy 17.2.0 e wheels cp311
        version = "3.11"

        pip {
            // reportlab >= 4.0.0 é puro-Python (py3-none-any) e usa pillow (wheel cp311 no Chaquopy)
            install("reportlab>=4.0.0")
            install("openpyxl")
            install("pillow")
        }
    }

    sourceSets {
        getByName("main") {
            srcDir(layout.buildDirectory.dir("generated/python"))
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.activity:activity-ktx:1.9.3")
}

// Copia server.py, reports.py e static/ da raiz do projeto para build/generated/python antes do merge
val syncPythonSources = tasks.register<Copy>("syncPythonSources") {
    from(rootProject.file("..")) {
        include("server.py", "reports.py", "static/**")
    }
    into(layout.buildDirectory.dir("generated/python"))
}

tasks.configureEach {
    if (name.startsWith("merge") && name.endsWith("PythonSources")) {
        dependsOn(syncPythonSources)
    }
}
