[app]
title = MediStock
package.name = medistock
package.domain = it.ambulatorio
source.dir = .
source.include_exts = py,gz
source.exclude_dirs = tests, ui_windows, windows_tools, .github, .git, bin, build, dist, .buildozer
source.exclude_patterns = requirements*.txt, README.md
version = 1.2.0
icon.filename = %(source.dir)s/assets/icon.png
requirements = python3,kivy==2.3.0,sqlite3,openssl,android,pyjnius
orientation = portrait,landscape
fullscreen = 0
android.permissions = INTERNET
android.enable_androidx = True
android.gradle_dependencies = com.google.android.gms:play-services-code-scanner:16.1.0
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
p4a.branch = v2024.01.21
# SDK e build-tools stabili sono preparati dal workflow (vedi .github/workflows/build-android.yml)
android.skip_update = True

[buildozer]
log_level = 2
warn_on_root = 1
