#!/bin/sh
# Buduje CLI demo rdzenia Kotlin do jednego jara (bez Gradle,
# bez zależności). Wymaga JDK 17+ i kotlinc w PATH.
# Użycie: ./build.sh && java -Dfile.encoding=UTF-8 -jar build/komunikator-kotlin.jar ksiazka
set -eu
cd "$(dirname "$0")"
mkdir -p build
kotlinc src/main/kotlin/pl/armani/komunikator/core/AddressBook.kt \
    src/main/kotlin/pl/armani/komunikator/core/Call.kt \
    src/main/kotlin/pl/armani/komunikator/core/Chatbot.kt \
    src/main/kotlin/pl/armani/komunikator/core/ChatbotHttp.kt \
    src/main/kotlin/pl/armani/komunikator/core/Commands.kt \
    src/main/kotlin/pl/armani/komunikator/core/Main.kt \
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
    -include-runtime -d build/komunikator-kotlin.jar
echo "Zbudowano build/komunikator-kotlin.jar"
