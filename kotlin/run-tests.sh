#!/bin/sh
# Testy rdzenia Kotlin bez Gradle i bez zależności: kotlinc + java.
# Wymaga JDK 17+ i kotlinc w PATH (na telefonie: pkg install kotlin
# w Termuxie daje kotlinc; Android Studio ma własny kompilator).
set -eu
cd "$(dirname "$0")"
OUT="${TMPDIR:-/tmp}/komunikator-kotlin-test.jar"
kotlinc src/main/kotlin/pl/armani/komunikator/core/AddressBook.kt \
    src/main/kotlin/pl/armani/komunikator/core/Call.kt \
    src/main/kotlin/pl/armani/komunikator/core/Chatbot.kt \
    src/main/kotlin/pl/armani/komunikator/core/ChatbotHttp.kt \
    src/main/kotlin/pl/armani/komunikator/core/Commands.kt \
    src/main/kotlin/pl/armani/komunikator/core/NetworkId.kt \
    src/main/kotlin/pl/armani/komunikator/core/Rtt.kt \
    src/main/kotlin/pl/armani/komunikator/core/SenderConsent.kt \
    src/main/kotlin/pl/armani/komunikator/core/Session.kt \
    src/main/kotlin/pl/armani/komunikator/core/Telemetry.kt \
    src/main/kotlin/pl/armani/komunikator/core/Thought.kt \
    src/main/kotlin/pl/armani/komunikator/core/Transport.kt \
    src/main/kotlin/pl/armani/komunikator/core/Voice.kt \
    src/main/kotlin/pl/armani/komunikator/core/VoiceDelivery.kt \
    src/main/kotlin/pl/armani/komunikator/core/WebRtc.kt \
    src/main/kotlin/pl/armani/komunikator/core/Xcap.kt \
    src/main/kotlin/pl/armani/komunikator/core/XcapHttp.kt \
    test/CoreTest.kt \
    -include-runtime -d "$OUT"
java -Dfile.encoding=UTF-8 -jar "$OUT"
