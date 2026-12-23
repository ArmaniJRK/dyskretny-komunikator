package pl.armani.komunikator.core

import kotlin.system.exitProcess

// CLI demo portu Kotlin: przykładowa książka (Armani/Bakita/Ewa/Jan),
// komendy z argumentów albo REPL ze stdin. Bez sieci i audio
// sprzętowego — transport w pamięci pokazuje, co poszłoby do
// znajomego; syntezator to atrapa (FakeSynthesizer), nie klon głosu.
//
//   komunikator ksiazka
//   komunikator zadzwon do bakita
//   komunikator "mysl czesc; odbierz; rozlacz"
//   komunikator            (REPL, komenda koniec kończy)
//
// Przykładowa książka pokazuje regułę ID: Armani ma tylko adres
// sieciowy MAC (bez telefonu), Bakita ma MAC i opcjonalny numer,
// Jan ma pager i jest domyślnie disabled, Ewa to kontakt bez
// prawa połączenia. Armani jest tu przykładowym lokalnym
// właścicielem/rootem swojego systemu: każdy użytkownik u siebie
// jest „Armanim", nie ma globalnego administratora i nikt
// z zewnątrz nie ma ROOT_PERMISSION w cudzym systemie.

private fun relationFromWord(word: String?): Relation = when (word) {
    "friend" -> Relation.FRIEND
    "blocked" -> Relation.BLOCKED
    else -> Relation.ACQUAINTANCE
}

private fun exampleBook(): AddressBook {
    val me = User(
        id = "armani",
        displayName = "Armani",
        relation = Relation.SELF,
        enabled = true,
        networkId = "02:00:00:00:00:01",
        // bez telefonu: podstawowe ID to adres sieciowy
    )
    return AddressBook(
        me,
        listOf(
            User(
                id = "bakita",
                displayName = "Bakita",
                relation = Relation.FRIEND,
                enabled = true,
                networkId = "02:00:00:00:00:02",
                phone = "+48600100200", // przykładowy opcjonalny numer alternatywny
            ),
            User(
                id = "ewa",
                displayName = "Ewa",
                relation = Relation.ACQUAINTANCE,
                enabled = true,
                networkId = "02:00:00:00:00:04",
            ),
            User(
                id = "jan",
                displayName = "Jan",
                relation = Relation.FRIEND,
                // enabled domyślnie false: znajomy, ale wyłączony
                networkId = "pager:1234567",
            ),
        ),
    )
}

private class Demo {
    val book: AddressBook = exampleBook()
    val router: VoiceDeliveryRouter = VoiceDeliveryRouter(
        preferred = CHANNEL_HEADPHONES,
        headphones = HeadphoneChannel { pcm ->
            println("  [słuchawki] ramka audio ${pcm.size} B")
        },
        v2k = V2KChannel(null), // brak backendu: fallback na słuchawki
    )
    val transport: InMemoryTransport = InMemoryTransport()
    val synthesizer: FakeSynthesizer = FakeSynthesizer()
    // Jedna zgoda lokalnego właściciela na całe demo (przełączenie
    // rozmówcy jej nie resetuje ani nie włącza po cichu).
    val consent: SenderConsent = SenderConsent()
    // Chatbot (bot, nie człowiek, nie znajomy): backend z env
    // właściciela (DEEPSEEK_API_KEY albo Ollama), ale domyślnie
    // WYŁĄCZONY do jawnego `chatbot wlacz`. Sama konfiguracja
    // niczego nie włącza ani nie wysyła.
    val chatbot: Chatbot = Chatbot(chatbotBackendFromEnv(), consent)
    var session: Session = newSession("bakita")

    private fun newSession(peerSelector: String): Session = Session(
        book = book,
        peerId = peerSelector,
        transport = transport,
        synthesizer = synthesizer,
        voiceProfile = SenderVoiceProfile(book.selfUser.id, book.selfUser.displayName),
        deliveryRouter = router,
        consent = consent,
    )

    fun printBook() {
        fun format(user: User): String {
            val phone = user.phone?.let { " telefon: $it" } ?: " telefon: -"
            val network = " adres sieciowy: ${user.networkId ?: "-"}"
            return "  ${user.id.padEnd(10)} ${user.displayName.padEnd(10)} " +
                "${relationLabelPl(user.relation)}$network$phone " +
                "połączenie: ${if (user.canConnect) "TAK" else "NIE"}"
        }
        println(format(book.selfUser))
        for (user in book.users.values) println(format(user))
        // Poza książką: bot nie jest znajomym ani kontaktem.
        println(
            "  ${CHATBOT_ID.padEnd(10)} $CHATBOT_LABEL — poza książką, " +
                "połączenie: NIE, chatbot: " +
                if (chatbot.enabled) "włączony" else "wyłączony",
        )
    }

    /** Wykonuje jedną komendę; zwraca false, gdy demo ma się skończyć. */
    fun run(line: String): Boolean {
        // Zegar sesji z czasu monotonicznego (limit tempa RTT,
        // timeouty kolejki myśli); testy ustawiają go ręcznie.
        session.setNow(System.nanoTime() / 1_000_000_000.0)
        val parsed = parseCommand(line)
        when (parsed.command) {
            "quit" -> return false
            "help" -> println(helpText())
            "book" -> printBook()
            "exit_book" -> println("Wyszedłeś z książki.")
            "call" -> {
                if (parsed.targetId in setOf(CHATBOT_ID, "chatbota")) {
                    // Bot nie jest znajomym: nie dzwoni i nie odbiera.
                    println(
                        "$CHATBOT_LABEL nie jest znajomym z książki: " +
                            "nie da się do niego zadzwonić. Pytanie: " +
                            "chatbot <tekst> (po chatbot wlacz).",
                    )
                    return true
                }
                val friend = book.resolveSelection(parsed.targetId!!).first()
                if (friend.id != session.peerId) {
                    session = newSession(friend.id)
                    println("Rozmówca przełączony na: ${friend.id}.")
                }
                session.initiateCall()
                println(
                    "Dzwonię do ${friend.id}… czekam na akceptację " +
                        "(w demo: komenda odbierz).",
                )
            }
            "accept" -> {
                // Demo: akceptacja drugiej strony (albo nasza, gdy przychodzące).
                val callId = session.call.callId
                if (callId == null || !session.onAccept(callId)) {
                    session.acceptCall()
                }
                println("Połączenie zaakceptowane. Audio dozwolone.")
            }
            "reject" -> {
                val callId = session.call.callId
                if (callId != null && session.onReject(callId)) {
                    println("Rozmówca odrzucił. Stan: disabled.")
                } else {
                    session.rejectCall()
                    println("Odrzucono. Stan: disabled.")
                }
            }
            "end" -> {
                session.endCall()
                println("Rozłączono. Stan: disabled.")
            }
            "dnd" -> println(
                "DND: ${if (session.call.toggleDnd()) "włączone" else "wyłączone"}",
            )
            "thought" -> {
                val delivery = session.sendThought(parsed.text)
                if (delivery.status == "queued") {
                    println("Myśl czeka w kolejce na akceptację: ${delivery.text}")
                } else {
                    println("Myśl wypowiedziana (${delivery.mode}): ${delivery.text}")
                }
            }
            "say" -> {
                if (!session.audioAllowed) {
                    println(
                        "Brak zaakceptowanego połączenia. Najpierw zadzwon do " +
                            "${session.peerId} i poczekaj na akceptację.",
                    )
                } else {
                    val delivery = session.sendThought(parsed.text)
                    println("Ty (${delivery.mode}): ${parsed.text}")
                }
            }
            "text" -> {
                val targetId = parsed.targetId
                if (targetId != null &&
                    book.resolveUser(targetId)?.id != session.peerId
                ) {
                    val friend = book.requireFriend(targetId)
                    println(
                        "Wysłano wiadomość do ${friend.id} (demo, transport " +
                            "w pamięci): ${parsed.text}",
                    )
                } else {
                    session.sendTextMessage(parsed.text)
                    println("Wysłano wiadomość do ${session.peerId}: ${parsed.text}")
                }
            }
            "add_network_id" -> {
                book.setNetworkId(parsed.targetId!!, parsed.text)
                val user = book.get(parsed.targetId)!!
                println("Adres sieciowy ${user.id}: ${user.networkId}")
            }
            "add_phone" -> {
                book.setPhone(parsed.targetId!!, parsed.text)
                val user = book.get(parsed.targetId)!!
                println("Telefon (alternatywne ID) ${user.id}: ${user.phone}")
            }
            "set_own_phone" -> {
                book.setPhone(book.selfUser.id, parsed.text)
                println("Twój telefon (alternatywne ID): ${book.selfUser.phone}")
            }
            "set_own_network_id" -> {
                book.setNetworkId(book.selfUser.id, parsed.text)
                println("Twój adres sieciowy: ${book.selfUser.networkId}")
            }
            "add_user" -> {
                if (parsed.targetId == CHATBOT_ID) {
                    // Bot nie wchodzi do książki jako znajomy/kontakt.
                    println(
                        "$CHATBOT_LABEL jest poza książką adresową: " +
                            "nie da się go dodać jako znajomego.",
                    )
                    return true
                }
                book.addUser(
                    User(
                        id = parsed.targetId!!,
                        displayName = parsed.text ?: parsed.targetId,
                        relation = relationFromWord(parsed.argument),
                        // enabled domyślnie false, także dla znajomego
                    ),
                )
                val user = book.get(parsed.targetId)!!
                println(
                    "Dodano ${user.id} (${relationLabelPl(user.relation)}, disabled).",
                )
            }
            "remove_user" -> {
                val user = book.removeUser(parsed.targetId!!)
                println("Usunięto ${user.id} z książki.")
            }
            "set_dog_flag" -> {
                val distance = parsed.argument?.toDoubleOrNull()
                book.setDogFlag(parsed.targetId!!, true, distance)
                val user = book.get(parsed.targetId)!!
                println(
                    "Oznaczono ${user.id} flagą psów Przypała " +
                        "(${user.alertDistanceM} m).",
                )
            }
            "clear_dog_flag" -> {
                book.setDogFlag(parsed.targetId!!, false)
                val user = book.get(parsed.targetId)!!
                println("Zdjęto flagę psów z ${user.id}.")
            }
            "consent_status" -> println(consent.statusText())
            "consent_enable", "consent_disable" -> {
                val argument = parsed.argument ?: "all"
                if (argument.startsWith("invalid:")) {
                    println(
                        "Nieznany kanał zgody: ${argument.removePrefix("invalid:")}. " +
                            "Kanały: kolejka, ponowna, telemetria, xcap, " +
                            "sygnalizacja (bez kanału: wszystkie).",
                    )
                } else {
                    val channel = BackgroundChannel.fromWire(argument)
                    if (parsed.command == "consent_enable") {
                        session.enableBackgroundConsent(channel)
                        println("Zgoda na tło włączona świadomie przez właściciela.")
                    } else {
                        val cleared = session.disableBackgroundConsent(channel)
                        println(
                            "Zgoda na tło wyłączona. Kolejka myśli " +
                                "wyczyszczona (${cleared.size}); nic nie " +
                                "wznowi się po cichu.",
                        )
                    }
                    println(consent.statusText())
                }
            }
            "rtt_status" -> println(session.rttStatus().statusText())
            "rtt_enable" -> {
                // Jawne włączenie właściciela; przed akceptacją
                // sesja rzuca wyjątek i nic nie wychodzi.
                session.setRttEnabled(true)
                println(
                    "RTT włączony lokalnie (zgoda na ten strumień). " +
                        "Czekam, aż rozmówca też włączy RTT.",
                )
                // Demo bez drugiej strony: symulacja rtt_state
                // rozmówcy, jak symulowana akceptacja (odbierz).
                session.onRttState(true)
                println("[demo] Rozmówca włączył RTT (symulacja).")
                println(session.rttStatus().statusText())
            }
            "rtt_disable" -> {
                session.setRttEnabled(false)
                println(
                    "RTT wyłączony: strumień zatrzymany, bieżący " +
                        "tekst i historia wyczyszczone lokalnie.",
                )
                println(session.rttStatus().statusText())
            }
            "rtt_text" -> {
                // Tekst na żywo znak po znaku + newline na końcu;
                // bramki sesji (obie strony, akceptacja, znajomy,
                // limity) rzucają wyjątek, gdy coś blokuje.
                session.sendRttText(parsed.text)
                session.sendRttNewline()
                println("RTT (na żywo): ${parsed.text}")
                println(session.rttStatus().statusText())
            }
            "chatbot_status" -> println(chatbot.statusText())
            "chatbot_enable" -> {
                try {
                    // Tylko lokalny właściciel w CLI; ostrzeżenie
                    // o zewnętrznym dostawcy vs Ollama lokalnie.
                    println(chatbot.enable())
                    println(chatbot.statusText())
                } catch (error: Exception) {
                    println("Błąd chatbota: ${error.message}")
                }
            }
            "chatbot_disable" -> {
                chatbot.disable()
                println(
                    "Chatbot wyłączony. Historia rozmowy wyczyszczona; " +
                        "bot nie pisze pierwszy.",
                )
            }
            "chatbot_ask" -> {
                try {
                    // Jawna komenda właściciela = token zgody na
                    // dokładnie tę treść do odbiorcy "chatbot".
                    val token = chatbot.consentFor(parsed.text)
                    val reply = chatbot.ask(parsed.text, token)
                    println(reply.displayText())
                } catch (error: Exception) {
                    println("Błąd chatbota: ${error.message}")
                }
            }
            "voice_channel" -> {
                when (parsed.argument) {
                    "mute" -> {
                        router.setEnabled(router.preferred, false)
                        println("Kanał głosu wyłączony/wyciszony przez odbiorcę.")
                    }
                    "unmute" -> {
                        router.setEnabled(router.preferred, true)
                        println("Kanał głosu włączony.")
                    }
                    else -> {
                        router.select(parsed.argument!!)
                        println("Kanał głosu odbiorcy zmieniony.")
                        if (router.preferred == CHANNEL_V2K &&
                            !router.preferredAvailable
                        ) {
                            println(
                                "Uwaga: brak backendu V2K (prototyp nie zawiera " +
                                    "nadajnika); dostarczenie wróci na słuchawki.",
                            )
                        }
                    }
                }
                println(
                    "Kanał: ${router.preferred}, " +
                        "${if (router.preferredEnabled) "włączony" else "wyciszony"}.",
                )
            }
            else -> {
                if (!parsed.text.isNullOrEmpty()) {
                    println("Nieznana komenda: \"${parsed.text}\"")
                    println(helpText())
                }
            }
        }
        return true
    }
}

fun main(args: Array<String>) {
    val demo = Demo()
    println("Dyskretny komunikator (port Kotlin, rdzeń bez sieci).")
    println("Rozmówca (znajomy): bakita. Stan: disabled.")

    if (args.isNotEmpty()) {
        if (args[0] == "--help" || args[0] == "-h") {
            println(helpText())
            return
        }
        // Jedna komenda z argumentów; kilka komend rozdziel średnikiem:
        // komunikator "mysl czesc; odbierz; rozlacz"
        val commands = args.joinToString(" ").split(";")
            .map { it.trim() }
            .filter { it.isNotEmpty() }
        for (command in commands) {
            try {
                if (!demo.run(command)) break
            } catch (error: Exception) {
                System.err.println("Błąd: ${error.message}")
                exitProcess(1)
            }
        }
        return
    }

    println(helpText())
    while (true) {
        print("> ")
        System.out.flush()
        val line = readlnOrNull() ?: break
        val keepGoing = try {
            demo.run(line)
        } catch (error: Exception) {
            println("Błąd: ${error.message}")
            true
        }
        if (!keepGoing) break
    }
}
