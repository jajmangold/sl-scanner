#!/bin/sh
# Build slproj.dex. Needs JDK 17 + build-tools 34 (d8) + android-34 android.jar, all in ~/tools (see AGENTS.md).
set -e
T=${SL_TOOLS:-$HOME/tools}
cd "$(dirname "$0")"
rm -rf out && mkdir out
"$T/jdk17/bin/javac" -source 8 -target 8 -Xlint:-options -cp "$T/android-34/android.jar" -d out SlProj.java
"$T/jdk17/bin/java" -cp "$T/build-tools-34/lib/d8.jar" com.android.tools.r8.D8 \
    --lib "$T/android-34/android.jar" --min-api 34 --output out out/*.class
mv out/classes.dex slproj.dex && rm -rf out
ls -l slproj.dex
