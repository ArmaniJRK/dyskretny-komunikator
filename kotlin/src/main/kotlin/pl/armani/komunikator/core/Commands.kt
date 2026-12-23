package pl.armani.komunikator.core

import java.text.Normalizer

// Komendy tekstowe, odpowiedniki Pythona (parse_thought_command)
// i node/src/commands.js, z regułą ID z 2026-12-23: cel połączenia
// to id, adres sieciowy albo numer telefonu.
//
//   ksiazka                          książka adresowa
//   zadzwon do <id|adres|numer>      połączenie ze znajomym
//   odbierz / odrzuc / rozlacz       akceptacja / odrzucenie / koniec
//   mysl <tekst>                     myśl jako tekst, głos nadawcy
//   powiedz <tekst>                  tekst mówiony po akceptacji
//   wiadomosc [do <cel>] <tekst>     wiadomość tekstowa do znajomego
//   dodaj adres <id> <adres>         podstawowy adres sieciowy kontaktu
//   dodaj telefon <id> <numer>       opcjonalny numer kontaktu
//   id telefon <numer>               własny opcjonalny numer
//   id adres <adres>                 własny podstawowy adres sieciowy
//   dodaj <id> [nazwa] [znajomy]     nowy kontakt (domyślnie disabled)
//   usun <id> / oznacz <id> [m] / odznacz <id>
//   kanal sluchawki|v2k              kanał głosu odbiorcy
//   kanal wycisz|wlacz               wyłącz/włącz kanał głosu
//   zgoda                            stan zgody nadawcy na tło
//   zgoda wlacz [kanal]              świadome włączenie tła
//   zgoda wylacz [kanal]             wyłączenie tła, czyści kolejkę
//     kanal: kolejka|ponowna|telemetria|xcap|sygnalizacja;
//     bez kanału wszystkie. Jawna komenda zadzwon/mysl/wiadomosc
//     to zgoda na tę jedną transmisję i nie włącza tła.
//   chatbot status                   stan chatbota (bot, nie człowiek)
//   chatbot wlacz / chatbot wylacz   włączenie/wyłączenie przez
//     właściciela (domyślnie wyłączony; wyłączenie czyści historię)
//   rtt                              stan RTT (= rtt status)
//   rtt wlacz / rtt wylacz           RTT na żywo w zaakceptowanym
//     połączeniu ze znajomym (domyślnie wyłączony u obu stron;
//     jawne włączenie = zgoda nadawcy na ten strumień)
//   rtt status                       stan RTT i linie na żywo
//   rtt <tekst>                      tekst na żywo znak po znaku
//     (+ newline na końcu); pojedyncze słowo sterujące
//     (wlacz/wylacz/status) to komenda, dłuższy tekst to RTT
//   chatbot <tekst>                  pytanie do chatbota (tylko
//     z inicjatywy użytkownika; bot nigdy nie pisze pierwszy)
//   wiadomosc do chatbota <tekst>    to samo co chatbot <tekst>;
//     chatbot nie jest znajomym z książki i nie da się do niego
//     zadzwonić. Jawna komenda = token zgody na dokładnie tę treść.
//   pomoc                            lista komend
//   koniec                           wyjście
//
// parseCommand zwraca ParsedCommand(command, targetId, text, argument);
// nieznana/pusta komenda to command="unknown" z oryginalnym tekstem.
// Komendy działają z polskimi znakami i bez (normalizacja ogonków).

/** Rozparsowana komenda, struktura jak obiekt z node/src/commands.js. */
data class ParsedCommand(
    val command: String,
    val targetId: String? = null,
    val text: String? = null,
    val argument: String? = null,
)

/** Normalizuje słowo komendy: małe litery, bez ogonków i znaków. */
fun normalizeCommandWord(token: String?): String {
    val lowered = token?.trim()?.lowercase()?.replace('ł', 'l').orEmpty()
    val decomposed = Normalizer.normalize(lowered, Normalizer.Form.NFKD)
    return decomposed
        .replace(Regex("[\\u0300-\\u036f]"), "")
        .replace(Regex("[^a-z0-9]"), "")
}

// Cel połączenia/adres zachowujemy w oryginale (MAC, IP, pager:,
// +48..., sip:...) — normalizacja należy do książki adresowej.
// Gołe id sprowadzamy do małych liter.
private fun normalizeTarget(token: String): String =
    if (token.any { it in ":@+." }) token else token.lowercase()

// Numer telefonu może być wpisany ze spacjami: +48 600 100 200.
// Łączymy kolejne tokeny, dopóki wyglądają na części numeru.
private fun joinPhoneTokens(tokens: List<String>): String {
    val parts = mutableListOf<String>()
    for (token in tokens) {
        if (Regex("^\\+?\\d+$").matches(token) ||
            Regex("^\\(?\\d+\\)?$").matches(token)
        ) {
            parts.add(token)
        } else {
            break
        }
    }
    return if (parts.isNotEmpty()) parts.joinToString(" ") else tokens.joinToString(" ")
}

fun parseCommand(text: String?): ParsedCommand {
    val original = text?.trim().orEmpty()
    val tokens = original.split(Regex("\\s+")).filter { it.isNotEmpty() }
    if (tokens.isEmpty()) return ParsedCommand(command = "unknown", text = "")
    val normalized = tokens.map { normalizeCommandWord(it) }
    val rest = tokens.drop(1).joinToString(" ")
    val verb = normalized[0]

    if (verb == "ksiazka") return ParsedCommand(command = "book")
    if (verb == "wyjdz") return ParsedCommand(command = "exit_book")
    if (verb in setOf("pomoc", "help")) return ParsedCommand(command = "help")
    if (verb in setOf("odbierz", "akceptuj", "przyjmij", "a")) {
        return ParsedCommand(command = "accept")
    }
    if (verb in setOf("odrzuc", "r")) return ParsedCommand(command = "reject")
    if (verb in setOf("rozlacz", "e")) return ParsedCommand(command = "end")
    if (verb in setOf("dnd", "d", "nieprzeszkadzac")) {
        return ParsedCommand(command = "dnd")
    }
    if (verb in setOf("koniec", "zamknij", "q")) {
        return ParsedCommand(command = "quit")
    }
    if (verb in setOf("zgoda", "consent")) {
        // zgoda | zgoda status | zgoda wlacz [kanal|wszystko]
        // zgoda wylacz [kanal|wszystko]
        val action = normalized.getOrNull(1)
        if (action == null || action == "status") {
            return ParsedCommand(command = "consent_status")
        }
        if (action in setOf("wlacz", "on", "enable", "wylacz", "off", "disable")) {
            val channelWord = normalized.getOrNull(2)
            val argument = when {
                channelWord == null || channelWord in setOf("wszystko", "all") ->
                    "all"
                BackgroundChannel.fromWire(channelWord) != null -> channelWord
                else -> "invalid:$channelWord"
            }
            return ParsedCommand(
                command = if (action in setOf("wlacz", "on", "enable")) {
                    "consent_enable"
                } else {
                    "consent_disable"
                },
                argument = argument,
            )
        }
        return ParsedCommand(command = "unknown", text = original)
    }
    if (verb == "rtt") {
        // rtt | rtt status | rtt wlacz|wylacz | rtt <tekst>
        // Pojedyncze słowo sterujące to komenda, dłuższy tekst
        // (także zaczynający się od wlacz) to tekst na żywo.
        val action = normalized.getOrNull(1)
        if (action == null || (action == "status" && tokens.size == 2)) {
            return ParsedCommand(command = "rtt_status")
        }
        if (tokens.size == 2 &&
            action in setOf("wlacz", "on", "enable", "wylacz", "off", "disable")
        ) {
            return ParsedCommand(
                command = if (action in setOf("wlacz", "on", "enable")) {
                    "rtt_enable"
                } else {
                    "rtt_disable"
                },
            )
        }
        return ParsedCommand(command = "rtt_text", text = rest)
    }
    if (verb == "chatbot") {
        // chatbot | chatbot status | chatbot wlacz|wylacz
        // chatbot <tekst> — pytanie; pojedyncze słowo sterujące
        // (wlacz/wylacz/status) to komenda, dłuższy tekst to pytanie.
        val action = normalized.getOrNull(1)
        if (action == null || (action == "status" && tokens.size == 2)) {
            return ParsedCommand(command = "chatbot_status")
        }
        if (tokens.size == 2 &&
            action in setOf("wlacz", "on", "enable", "wylacz", "off", "disable")
        ) {
            return ParsedCommand(
                command = if (action in setOf("wlacz", "on", "enable")) {
                    "chatbot_enable"
                } else {
                    "chatbot_disable"
                },
            )
        }
        return ParsedCommand(command = "chatbot_ask", text = rest)
    }
    if (verb == "powiedz" && rest.isNotEmpty()) {
        return ParsedCommand(command = "say", text = rest)
    }
    if (verb in setOf("mysl", "thought") && rest.isNotEmpty()) {
        return ParsedCommand(command = "thought", text = rest)
    }

    if (verb in setOf("wiadomosc", "napisz", "sms") && rest.isNotEmpty()) {
        // "wiadomosc do chatbota <tekst>" — chatbot to bot poza
        // książką, nie znajomy; pytanie idzie do Chatbot.ask().
        if (normalized.getOrNull(1) == "do" &&
            normalized.getOrNull(2) in setOf("chatbot", "chatbota") &&
            tokens.size >= 4
        ) {
            return ParsedCommand(
                command = "chatbot_ask",
                targetId = CHATBOT_ID,
                text = tokens.drop(3).joinToString(" "),
            )
        }
        // "wiadomosc do bakita cześć" — cel opcjonalny; bez niego
        // wiadomość idzie do aktualnie wybranego znajomego.
        if (normalized.getOrNull(1) == "do" && tokens.size >= 4) {
            return ParsedCommand(
                command = "text",
                targetId = normalizeTarget(tokens[2]),
                text = tokens.drop(3).joinToString(" "),
            )
        }
        return ParsedCommand(command = "text", text = rest)
    }

    if (verb in setOf("kanal", "channel") && normalized.size >= 2) {
        return when (val choice = normalized[1]) {
            "wycisz", "mute", "off", "wylacz" ->
                ParsedCommand(command = "voice_channel", argument = "mute")
            "wlacz", "unmute", "on" ->
                ParsedCommand(command = "voice_channel", argument = "unmute")
            else -> ParsedCommand(command = "voice_channel", argument = choice)
        }
    }

    // dodaj adres <id> <adres> / dodaj telefon <id> <numer>
    if (verb == "dodaj" && normalized.getOrNull(1) == "adres" && tokens.size >= 4) {
        return ParsedCommand(
            command = "add_network_id",
            targetId = tokens[2].lowercase(),
            text = tokens[3],
        )
    }
    if (verb == "dodaj" && normalized.getOrNull(1) == "telefon" && tokens.size >= 4) {
        return ParsedCommand(
            command = "add_phone",
            targetId = tokens[2].lowercase(),
            text = joinPhoneTokens(tokens.drop(3)),
        )
    }
    // id telefon <numer> / id adres <adres> — własne ID właściciela
    if (verb == "id" && normalized.getOrNull(1) == "telefon" && tokens.size >= 3) {
        return ParsedCommand(
            command = "set_own_phone",
            text = joinPhoneTokens(tokens.drop(2)),
        )
    }
    if (verb == "id" && normalized.getOrNull(1) == "adres" && tokens.size >= 3) {
        return ParsedCommand(command = "set_own_network_id", text = tokens[2])
    }
    // dodaj <id> [nazwa] [znajomy|kontakt|zablokowany]
    if (verb == "dodaj" && tokens.size >= 2) {
        val relationWords = mapOf(
            "znajomy" to "friend",
            "friend" to "friend",
            "kontakt" to "acquaintance",
            "acquaintance" to "acquaintance",
            "zablokowany" to "blocked",
            "blocked" to "blocked",
        )
        var nameTokens = tokens.drop(2)
        var relation = "acquaintance"
        val last = nameTokens.lastOrNull()?.let { normalizeCommandWord(it) }
        if (nameTokens.isNotEmpty() && last != null && relationWords.containsKey(last)) {
            relation = relationWords.getValue(last)
            nameTokens = nameTokens.dropLast(1)
        }
        return ParsedCommand(
            command = "add_user",
            targetId = tokens[1].lowercase(),
            text = nameTokens.joinToString(" ").ifEmpty { tokens[1] },
            argument = relation,
        )
    }
    if (verb == "usun" && tokens.size >= 2) {
        return ParsedCommand(
            command = "remove_user",
            targetId = tokens[1].lowercase(),
        )
    }
    if (verb == "oznacz" && tokens.size >= 2) {
        return ParsedCommand(
            command = "set_dog_flag",
            targetId = tokens[1].lowercase(),
            argument = tokens.getOrNull(2),
        )
    }
    if (verb == "odznacz" && tokens.size >= 2) {
        return ParsedCommand(
            command = "clear_dog_flag",
            targetId = tokens[1].lowercase(),
        )
    }

    if (verb in setOf("zadzwon", "polacz", "polacz2user", "dzwon", "c")) {
        // "zadzwon do bakita", "zadzwon do +48 600 100 200",
        // "polacz 02:00:00:00:00:02", "polacz all/noone"
        val targetTokens =
            if (normalized.getOrNull(1) == "do") tokens.drop(2) else tokens.drop(1)
        if (targetTokens.isEmpty()) {
            return ParsedCommand(command = "unknown", text = original)
        }
        val target = if (targetTokens[0].startsWith("+")) {
            joinPhoneTokens(targetTokens)
        } else {
            normalizeTarget(targetTokens[0])
        }
        return ParsedCommand(command = "call", targetId = target)
    }

    return ParsedCommand(command = "unknown", text = original)
}

fun helpText(): String = listOf(
    "Komendy:",
    "  ksiazka                       książka adresowa",
    "  zadzwon do <id|adres|numer>   połączenie ze znajomym",
    "  odbierz / odrzuc              akceptacja / odrzucenie",
    "  rozlacz                       zakończenie połączenia",
    "  mysl <tekst>                  myśl jako tekst, głos nadawcy",
    "  powiedz <tekst>               tekst mówiony po akceptacji",
    "  wiadomosc [do <cel>] <tekst>  wiadomość tekstowa do znajomego",
    "  dodaj adres <id> <adres>      podstawowy adres sieciowy",
    "  dodaj telefon <id> <numer>    opcjonalny numer telefonu",
    "  id telefon <numer>            własny opcjonalny numer",
    "  id adres <adres>              własny adres sieciowy",
    "  dodaj <id> [nazwa] [znajomy]  nowy kontakt (domyślnie disabled)",
    "  usun <id>                     usuń kontakt",
    "  kanal sluchawki|v2k           kanał głosu odbiorcy",
    "  kanal wycisz|wlacz            wyłącz/włącz kanał głosu",
    "  zgoda                         stan zgody nadawcy na tło",
    "  zgoda wlacz [kanal]           włącz tło (kolejka/ponowna/",
    "                                telemetria/xcap/sygnalizacja)",
    "  zgoda wylacz [kanal]          wyłącz tło, czyści kolejkę myśli",
    "  rtt wlacz|wylacz|status       RTT: tekst na żywo w połączeniu",
    "                                (domyślnie wyłączony u obu stron)",
    "  rtt <tekst>                   tekst na żywo znak po znaku",
    "  chatbot status                stan chatbota (bot, nie człowiek)",
    "  chatbot wlacz|wylacz          włącz/wyłącz chatbota (domyślnie",
    "                                wyłączony; wyłączenie czyści historię)",
    "  chatbot <tekst>               pytanie do chatbota",
    "  wiadomosc do chatbota <tekst> pytanie do chatbota (nie znajomy)",
    "  pomoc                         lista komend",
    "  koniec                        wyjście",
).joinToString("\n")
