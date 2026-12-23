package pl.armani.komunikator.core

// Testy rdzenia Kotlin bez JUnit i bez zależności: własny runner
// z asercjami, odpowiednik test/core.test.js (Node), tests/core.rs
// i tests/parity.rs (Rust) oraz testów Pythona dla reguł rdzenia.
// Uruchomienie: kotlin/run-tests.sh (kotlinc + java -jar).
// Kod wyjścia 0 = wszystkie testy przeszły, 1 = porażka.

private var passed = 0
private var failed = 0

private fun check(name: String, condition: Boolean) {
    if (condition) {
        passed += 1
    } else {
        failed += 1
        println("FAIL: $name")
    }
}

private fun <T> checkEq(name: String, actual: T, expected: T) {
    if (actual == expected) {
        passed += 1
    } else {
        failed += 1
        println("FAIL: $name: jest <$actual>, oczekiwano <$expected>")
    }
}

private fun checkThrows(name: String, block: () -> Unit) {
    try {
        block()
        failed += 1
        println("FAIL: $name: brak wyjątku")
    } catch (error: IllegalArgumentException) {
        passed += 1
    } catch (error: IllegalStateException) {
        passed += 1
    }
}

private fun demoBook(): AddressBook {
    val book = AddressBook(
        User(
            id = "armani",
            displayName = "Armani",
            relation = Relation.SELF,
            enabled = true,
            networkId = "02:00:00:00:00:01",
        ),
    )
    book.addUser(
        User(
            id = "bakita",
            displayName = "Bakita",
            relation = Relation.FRIEND,
            enabled = true,
            networkId = "02:00:00:00:00:02",
            phone = "+48600100200",
        ),
    )
    book.addUser(
        User(
            id = "ewa",
            displayName = "Ewa",
            relation = Relation.ACQUAINTANCE,
            enabled = true,
            networkId = "02:00:00:00:00:04",
        ),
    )
    book.addUser(
        User(
            id = "jan",
            displayName = "Jan",
            relation = Relation.FRIEND,
            enabled = false,
            networkId = "pager:1234567",
        ),
    )
    return book
}

private fun testNetworkId() {
    // Katalog: 41 typów, każdy przykład przechodzi normalizację bez zmian.
    checkEq("katalog ma 41 typów", listNetworkIdTypes().size, 41)
    for (entry in ID_TYPE_CATALOG) {
        checkEq(
            "przykład ${entry.type} kanoniczny",
            normalizeNetworkId(entry.example),
            entry.example,
        )
        checkEq("typ ${entry.type}", networkIdType(entry.example), entry.type)
    }
    // Podstawowe ID = adres sieciowy; telefon tylko alternatywny.
    check("MAC podstawowy", isPrimaryNetworkId("AA:BB:CC:DD:EE:FF"))
    check("pager podstawowy", isPrimaryNetworkId("pager:0123456"))
    check("phone niepodstawowy", !isPrimaryNetworkId("phone:+48600100200"))
    check("msisdn niepodstawowy", !isPrimaryNetworkId("msisdn:+48600100200"))
    // Aliasy i postacie kanoniczne.
    checkEq("capcode alias", normalizeNetworkId("capcode:0123456"), "pager:0123456")
    checkEq("ble alias", normalizeNetworkId("ble:aa-bb-cc-dd-ee-ff"), "bluetooth:AA:BB:CC:DD:EE:FF")
    checkEq("deveui alias", normalizeNetworkId("deveui:70b3d57ed0001234"), "lora:70B3D57ED0001234")
    checkEq("MAC małe litery", normalizeNetworkId("aa:bb:cc:dd:ee:ff"), "AA:BB:CC:DD:EE:FF")
    checkEq("goły numer satelitarny", normalizeNetworkId("+881612345678"), "satphone:+881612345678")
    checkEq("goły numer telefonu", normalizeNetworkId("+48600100200"), "phone:+48600100200")
    checkEq("telefon polski skrót", normalizePhoneNumber("600 100 200"), "+48600100200")
    // Błędne formaty odrzucane.
    checkThrows("capcode za długi") { normalizeNetworkId("pager:12345678") }
    checkThrows("same cyfry niejednoznaczne") { normalizeNetworkId("1234567") }
    checkThrows("zły MAC") { normalizeNetworkId("ZZ:BB:CC:DD:EE:FF") }
    checkThrows("zły telefon") { normalizePhoneNumber("123") }
    checkThrows("IMEI zły Luhn") { normalizeNetworkId("imei:356938035643800") }
    checkThrows("iridium numer innej sieci") { normalizeNetworkId("iridium:+881812345678") }
    checkThrows("IoT z poświadczeniami") { normalizeNetworkId("mqtt:user:pass@broker.local") }
    checkEq("detect iridium", detectSatelliteNetwork("+881612345678"), "iridium")
    checkEq("detect brak sieci", detectSatelliteNetwork("+48600100200"), null)
}

private fun testAddressBook() {
    val book = demoBook()
    check("znajomy+enabled łączy", book.canConnect("bakita"))
    check("kontakt nie łączy", !book.canConnect("ewa"))
    check("znajomy disabled nie łączy", !book.canConnect("jan"))
    check("obcy nie łączy", !book.canConnect("ktos"))
    checkEq("friends tylko aktywni", book.friends().map { it.id }, listOf("bakita"))
    // Rozpoznanie po adresie sieciowym, capcode i numerze telefonu.
    checkEq("po MAC", book.findByNetworkId("02:00:00:00:00:02")?.id, "bakita")
    checkEq("po capcode", book.findByNetworkId("pager:1234567")?.id, "jan")
    checkEq("po telefonie", book.findByPhone("+48 600 100 200")?.id, "bakita")
    checkEq("requireFriend po numerze", book.requireFriend("+48600100200").id, "bakita")
    checkEq("requireFriend po adresie", book.requireFriend("02:00:00:00:00:02").id, "bakita")
    // Sam numer/adres nie daje połączenia obcemu ani kontaktowi.
    checkThrows("kontakt odrzucony") { book.requireFriend("ewa") }
    checkThrows("disabled odrzucony") { book.requireFriend("jan") }
    checkThrows("obcy odrzucony") { book.requireFriend("pager:9999999") }
    // Telefon nie zastępuje adresu sieciowego.
    checkThrows("setNetworkId odrzuca phone") { book.setNetworkId("bakita", "phone:+48600100200") }
    book.setPhone("ewa", "600100201")
    checkEq("setPhone E.164", book.get("ewa")?.phone, "+48600100201")
    checkThrows("zły numer odrzucony") { book.setPhone("ewa", "123") }
    checkThrows("duplikat telefonu") { book.setPhone("jan", "+48600100200") }
    checkThrows("duplikat adresu") { book.setNetworkId("jan", "02:00:00:00:00:02") }
    checkThrows("reserved all") { book.addUser(User(id = "all")) }
    // Migracja starego zapisu networkId=phone: do pola phone.
    val migrated = User(id = "stary", networkId = "phone:+48600100202")
    checkEq("migracja phone", migrated.phone, "+48600100202")
    checkEq("migracja networkId puste", migrated.networkId, null)
    // Użytkownik bez telefonu działa na samym MAC.
    val noPhone = User(
        id = "beztelefonu",
        relation = Relation.FRIEND,
        enabled = true,
        networkId = "AA:BB:CC:DD:EE:01",
    )
    check("bez telefonu canConnect", noPhone.canConnect && noPhone.phone == null)
    // Selekcja all/noone.
    checkEq("all", book.resolveSelection("all").map { it.id }, listOf("bakita"))
    checkEq("noone", book.resolveSelection("noone").size, 0)
}

private fun testCallAndSession() {
    val book = demoBook()
    val transport = InMemoryTransport()
    val session = Session(
        book = book,
        peerId = "bakita",
        transport = transport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        telemetry = Telemetry(enabled = false),
    )
    check("audio przed akceptacją zablokowane", !session.audioAllowed)
    checkThrows("ramka przed akceptacją odrzucona") { session.sendAudioFrame(ByteArray(640)) }
    // Myśl przed akceptacją czeka w kolejce, nic nie leci transportem.
    val queued = session.sendThought("czesc bakita")
    checkEq("myśl w kolejce", queued.status, "queued")
    checkEq("brak ramek przed akceptacją", transport.audioFrames.size, 0)
    // Myśl sama inicjuje dzwonienie do znajomego (jak w Pythonie/Node).
    checkEq("stan ringing", session.state, CallState.RINGING)
    check("audio w ringing zablokowane", !session.audioAllowed)
    // Odbiorca akceptuje: kolejka myśli leci głosem nadawcy.
    val callId = transport.control.last()["callId"] as String
    check("onAccept", session.onAccept(callId))
    check("audio po akceptacji", session.audioAllowed)
    check("myśl wysłana po akceptacji", transport.audioFrames.isNotEmpty())
    check("ramka po akceptacji", session.sendAudioFrame(ByteArray(640)))
    // Wiadomość tekstowa tylko do znajomego, limit 1000.
    checkEq("wiadomość tekstowa", session.sendTextMessage("hej"), "sent")
    checkThrows("pusta wiadomość") { session.sendTextMessage("  ") }
    checkThrows("za długa wiadomość") { session.sendTextMessage("x".repeat(1001)) }
    checkThrows("pusta myśl") { session.sendThought("") }
    // Ramka od obcego/kontaktu blokowana przez bramkę kanału.
    val fromStranger = session.receiveAudioFrame("ewa", ByteArray(640))
    checkEq("ramka od kontaktu blocked", fromStranger.status, "blocked")
    val fromFriend = session.receiveAudioFrame("bakita", ByteArray(640))
    checkEq("ramka od znajomego delivered", fromFriend.status, "delivered")
    // Rozłączenie w każdej chwili.
    session.endCall()
    checkEq("po rozłączeniu ended", session.state, CallState.ENDED)
    check("audio po rozłączeniu zablokowane", !session.audioAllowed)
    // Sesja z kontaktem/obcym odrzucana od razu.
    checkThrows("sesja z kontaktem") { Session(book, "ewa") }
    checkThrows("sesja z obcym") { Session(book, "ktos") }
    // Przychodzące: dzwonek, akceptacja, odrzucenie czyści kolejkę.
    val incoming = Session(book, "bakita", telemetry = Telemetry(enabled = false))
    checkEq("onInvite ring", incoming.onInvite("call-x-1"), "ring")
    check("shouldRing", incoming.call.shouldRing)
    incoming.sendThought("czekam")
    incoming.rejectCall()
    checkEq("kolejka po odrzuceniu pusta", incoming.thoughts.pending, 0)
    // Timeout dzwonienia.
    val timed = Session(book, "bakita", telemetry = Telemetry(enabled = false))
    timed.setNow(0.0)
    timed.initiateCall()
    timed.setNow(31.0)
    check("timeout połączenia", timed.tick())
    checkEq("stan po timeout", timed.state, CallState.ENDED)
}

private fun testThoughtAndDelivery() {
    checkEq("walidacja myśli", validateThoughtText("  hej  "), "hej")
    checkThrows("myśl pusta") { validateThoughtText("") }
    checkThrows("myśl za długa") { validateThoughtText("x".repeat(1001)) }
    val typed = TypedThoughtSource()
    typed.submit("jedna")
    checkEq("typed poll", typed.poll(), "jedna")
    checkEq("typed pusty", typed.poll(), null)
    check("external niedostępny", !ExternalThoughtSource().available)
    // Kolejka: limit i timeout.
    val queue = ThoughtQueue(limit = 2, timeoutSeconds = 10.0)
    val delivered = mutableListOf<String>()
    checkEq(
        "kolejka queued",
        queue.submit("a", "bakita", canConnect = true, audioAllowed = false, now = 0.0) { delivered.add(it) },
        "queued",
    )
    queue.submit("b", "bakita", canConnect = true, audioAllowed = false, now = 0.0) { delivered.add(it) }
    checkThrows("kolejka pełna") {
        queue.submit("c", "bakita", canConnect = true, audioAllowed = false, now = 0.0) { delivered.add(it) }
    }
    queue.flush(audioAllowed = true, now = 5.0) { delivered.add(it) }
    checkEq("flush po akceptacji", delivered, listOf("a", "b"))
    val expiring = ThoughtQueue(timeoutSeconds = 10.0)
    expiring.submit("stara", "bakita", canConnect = true, audioAllowed = false, now = 0.0) { }
    expiring.flush(audioAllowed = true, now = 11.0) { delivered.add(it) }
    checkEq("myśl wygasła", expiring.pending, 0)
    checkThrows("myśl do nie-znajomego") {
        ThoughtQueue().submit("x", "ewa", canConnect = false, audioAllowed = false, now = 0.0) { }
    }
    // Kanał odbiorcy: wybór, wyciszenie blokuje, brak backendu V2K = fallback.
    val heard = mutableListOf<ByteArray>()
    val router = VoiceDeliveryRouter(headphones = HeadphoneChannel { heard.add(it) })
    val ok = router.deliverPcm(ByteArray(640), senderId = "bakita", canConnect = true, audioAllowed = true)
    checkEq("słuchawki delivered", ok.status, "delivered")
    router.select("v2k")
    val fallback = router.deliverPcm(ByteArray(640), senderId = "bakita", canConnect = true, audioAllowed = true)
    checkEq("V2K bez backendu fallback", fallback.status, "fallback")
    router.setEnabled("v2k", false)
    val muted = router.deliverPcm(ByteArray(640), senderId = "bakita", canConnect = true, audioAllowed = true)
    checkEq("wyciszony kanał blocked", muted.status, "blocked")
    val noAccept = VoiceDeliveryRouter().deliverPcm(
        ByteArray(640), senderId = "bakita", canConnect = true, audioAllowed = false,
    )
    checkEq("bez akceptacji blocked", noAccept.status, "blocked")
    checkEq("normalizeChannelName", normalizeChannelName("słuchawki"), CHANNEL_HEADPHONES)
    checkThrows("nieznany kanał") { normalizeChannelName("radio") }
}

private fun testCommands() {
    checkEq("ksiazka", parseCommand("ksiazka").command, "book")
    checkEq("książka z ogonkami", parseCommand("książka").command, "book")
    val call = parseCommand("zadzwon do bakita")
    checkEq("zadzwon", call.command, "call")
    checkEq("zadzwon cel", call.targetId, "bakita")
    checkEq("zadzwon numer", parseCommand("zadzwon do +48 600 100 200").targetId, "+48 600 100 200")
    checkEq("mysl", parseCommand("mysl czesc bakita").text, "czesc bakita")
    checkEq("kanal v2k", parseCommand("kanal v2k").argument, "v2k")
    checkEq("nieznana", parseCommand("blah blah").command, "unknown")
    check("help niepuste", helpText().contains("zadzwon"))
}

private fun testTelemetry() {
    val off = Telemetry(enabled = false)
    off.record("call.initiate", "ringing")
    checkEq("wyłączona nie zapisuje", off.records.size, 0)
    val records = mutableListOf<Map<String, Any?>>()
    // Sama włączona telemetria bez zgody nadawcy nic nie wysyła.
    val consent = SenderConsent()
    val gated = Telemetry(enabled = true, sink = { records.add(it) }, consent = consent)
    gated.record("call.initiate", "ringing")
    checkEq("telemetria bez zgody nic nie wysyła", records.size, 0)
    check("telemetria bez zgody nieaktywna", !gated.active)
    consent.enable(BackgroundChannel.TELEMETRY)
    val on = Telemetry(enabled = true, sink = { records.add(it) }, consent = consent)
    on.record(
        "thought.delivered",
        "ok",
        mapOf(
            "channel" to "v2k",
            "text" to "tajna myśl",
            "contact" to "bakita",
            "ip" to "192.168.1.20",
            "queue_size" to 3,
        ),
    )
    checkEq("jeden rekord", records.size, 1)
    val attrs = records[0]["attributes"] as Map<*, *>
    checkEq("kanał w telemetrii", attrs["channel"], "v2k")
    check("treść odrzucona", !attrs.containsKey("text"))
    check("nazwa odrzucona", !attrs.containsKey("contact"))
    check("IP odrzucone", !attrs.containsKey("ip"))
    on.record("nieznane.zdarzenie", "ok")
    checkEq("nieznane zdarzenie ignorowane", records.size, 1)
    consent.disable(BackgroundChannel.TELEMETRY)
    on.record("call.end", "ended")
    checkEq("telemetria po wyłączeniu zgody milczy", records.size, 1)
    checkEq("lengthBucket", lengthBucket(5), "1-10")
    check("env wyłączona domyślnie", !telemetryEnabledFromEnv(emptyMap()))
    check("env włączona", telemetryEnabledFromEnv(mapOf("COMMUNICATOR_TELEMETRY" to "1")))
}

private fun testXcap() {
    val book = demoBook()
    // Bez konfiguracji: wyłączone, zero wywołań transportu.
    val transport = InMemoryXcapTransport()
    val disabled = XcapClient(transport = transport)
    check("xcap wyłączony bez konfiguracji", !disabled.enabled)
    checkThrows("wyłączony rzuca") { disabled.getResourceLists() }
    checkEq("zero wywołań transportu", transport.calls.size, 0)
    // Sama konfiguracja bez zgody nadawcy: nic nie wychodzi.
    val consent = SenderConsent()
    val gated = XcapClient(
        serverUrl = "https://xcap.example.com/xcap-root",
        user = "xcap:armani@example.com",
        transport = transport,
        consent = consent,
    )
    check("xcap skonfigurowany bez zgody", gated.configured && !gated.enabled)
    checkThrows("xcap GET bez zgody") { gated.getResourceLists() }
    checkThrows("xcap PUT bez zgody") {
        gated.putResourceLists(listOf(XcapContact("sip:bakita@example.com", "Bakita")))
    }
    checkEq("xcap bez zgody zero wywołań transportu", transport.calls.size, 0)
    // Round-trip listy kontaktów i pres-rules po świadomym włączeniu.
    consent.enable(BackgroundChannel.XCAP)
    val client = gated
    check("xcap włączony po zgodzie", client.enabled)
    client.putResourceLists(listOf(XcapContact("sip:bakita@example.com", "Bakita")))
    val contacts = client.getResourceLists()
    checkEq("kontakty round-trip", contacts.map { it.uri }, listOf("sip:bakita@example.com"))
    client.putPresRulesFromAddressBook(book)
    val rules = client.getPresRules()
    check("pres-rules allow znajomy", presRulesAllow(rules, "sip:bakita@example.com", book) ||
        presRulesAllow(rules, "02:00:00:00:00:02", book))
    check("pres-rules obcy odmowa", !presRulesAllow(rules, "sip:obcy@example.com", book))
    // Serwerowy allow dla obcego nie omija książki.
    val evil = listOf(PresRule("sip:ewa@example.com", "allow"))
    check("allow dla kontaktu odrzucone", !presRulesAllow(evil, "sip:ewa@example.com", book))
    checkEq("evaluate brak reguły block", evaluatePresRules(emptyList(), "sip:x@example.com"), "block")
    // XML escapowanie.
    val xml = buildResourceListsXml(listOf(XcapContact("sip:a@example.com", "A & B <C>")))
    checkEq("xml round-trip displayName", parseResourceListsXml(xml)[0].displayName, "A & B <C>")
    // Wyłączenie zgody blokuje kolejne żądania od razu.
    val callsBefore = transport.calls.size
    consent.disable(BackgroundChannel.XCAP)
    checkThrows("xcap po wyłączeniu zgody") { client.getResourceLists() }
    checkEq("xcap po wyłączeniu zero nowych wywołań", transport.calls.size, callsBefore)
}

private fun testSenderConsent() {
    val book = demoBook()
    // Domyślnie całe tło wyłączone; jawna komenda przechodzi.
    val consent = SenderConsent()
    for (channel in BackgroundChannel.entries) {
        check("tło domyślnie wyłączone: ${channel.wireName}", !consent.isEnabled(channel))
        check(
            "automatyczna bez zgody zablokowana: ${channel.wireName}",
            !consent.allows(TransmissionOrigin.AUTOMATIC, channel),
        )
    }
    check(
        "jawna komenda przechodzi bez tła",
        consent.allows(TransmissionOrigin.EXPLICIT_COMMAND),
    )
    checkThrows("require automatycznej bez zgody") {
        consent.require(
            TransmissionOrigin.AUTOMATIC, BackgroundChannel.RETRY, "ponowna wysyłka",
        )
    }
    // Jedna jawna komenda = jedna transmisja, permit jednorazowy.
    val permit = consent.issueExplicitPermit("wiadomosc")
    consent.requirePermit(permit)
    checkThrows("permit drugi raz odrzucony") { consent.requirePermit(permit) }
    check("permit nie włącza tła", consent.enabled().isEmpty())
    // Włączenie jednego kanału nie włącza pozostałych.
    consent.enable(BackgroundChannel.RETRY)
    check("kanał ponowna włączony", consent.isEnabled(BackgroundChannel.RETRY))
    check("kanał kolejka nadal wyłączony", !consent.isEnabled(BackgroundChannel.QUEUED_THOUGHT))
    check("status zgody po polsku", consent.statusText().contains("wyłączona"))

    // Sesja: jawna wiadomość przechodzi, ponowna w tle nie.
    val transport = InMemoryTransport()
    val session = Session(
        book = book, peerId = "bakita", transport = transport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        telemetry = Telemetry(enabled = false),
    )
    checkEq("jawna wiadomość przechodzi", session.sendTextMessage("hej"), "sent")
    val controlBefore = transport.control.size
    checkThrows("ponowna wysyłka bez zgody") { session.resendTextMessage("hej") }
    checkThrows("ponowne dzwonienie bez zgody") { session.retryCall() }
    checkEq("zablokowane tło nic nie wysłało", transport.control.size, controlBefore)
    session.enableBackgroundConsent(BackgroundChannel.RETRY)
    checkEq("ponowna wysyłka po zgodzie", session.resendTextMessage("hej"), "sent")

    // Myśl automatyczna bez zgody: brak dzwonienia i brak kolejki.
    val autoTransport = InMemoryTransport()
    val auto = Session(
        book = book, peerId = "bakita", transport = autoTransport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        telemetry = Telemetry(enabled = false),
    )
    checkThrows("myśl automatyczna bez zgody") { auto.submitAutomaticThought("sama") }
    checkEq("myśl automatyczna bez zgody: kolejka pusta", auto.thoughts.pending, 0)
    checkEq("myśl automatyczna bez zgody: nic nie wyszło", autoTransport.control.size, 0)
    checkEq("myśl automatyczna bez zgody: brak dzwonienia", auto.state, CallState.IDLE)
    // Bramka przed poll: źródło nie jest odpytywane bez zgody.
    var polls = 0
    val source = object : ThoughtSource {
        override val name: String = "test"
        override fun poll(): String {
            polls += 1
            return "z pliku"
        }
    }
    checkThrows("poll źródła bez zgody") { auto.pollThoughtSource(source) }
    checkEq("źródło nieodpytane bez zgody", polls, 0)
    // Po świadomym włączeniu kolejki myśl automatyczna działa.
    auto.enableBackgroundConsent(BackgroundChannel.QUEUED_THOUGHT)
    val queuedAuto = auto.pollThoughtSource(source)
    checkEq("myśl automatyczna po zgodzie w kolejce", queuedAuto?.status, "queued")
    checkEq("źródło odpytane po zgodzie", polls, 1)
    // Wyłączenie zgody czyści kolejkę; ponowne włączenie nie wznawia.
    val cleared = auto.disableBackgroundConsent()
    checkEq("wyłączenie czyści kolejkę", cleared.size, 1)
    checkEq("kolejka po wyłączeniu pusta", auto.thoughts.pending, 0)
    auto.enableBackgroundConsent(BackgroundChannel.QUEUED_THOUGHT)
    val inviteId = autoTransport.control.last()["callId"] as String
    check("akceptacja po ponownym włączeniu", auto.onAccept(inviteId))
    checkEq("brak cichego wznowienia kolejki", autoTransport.audioFrames.size, 0)

    // Jawna myśl w kolejce też jest czyszczona przy wyłączeniu zgody.
    val explicitTransport = InMemoryTransport()
    val explicit = Session(
        book = book, peerId = "bakita", transport = explicitTransport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        telemetry = Telemetry(enabled = false),
    )
    checkEq("jawna myśl w kolejce", explicit.sendThought("czesc").status, "queued")
    checkEq(
        "wyłączenie czyści też jawną kolejkę",
        explicit.disableBackgroundConsent().size, 1,
    )
    checkEq("jawna kolejka pusta po wyłączeniu", explicit.thoughts.pending, 0)

    // Bramka kolejki w chwili dostarczenia (bez sesji).
    val queue = ThoughtQueue()
    val delivered = mutableListOf<String>()
    queue.submit(
        "auto", "bakita", canConnect = true, audioAllowed = false, now = 0.0,
        origin = TransmissionOrigin.AUTOMATIC,
    ) { delivered.add(it) }
    val flushed = queue.flush(
        audioAllowed = true, now = 1.0, canDeliver = { false },
    ) { delivered.add(it) }
    checkEq("automatyczna myśl bez zgody wyczyszczona", flushed[0].status, "cleared")
    checkEq("automatyczna myśl bez zgody niedostarczona", delivered.size, 0)

    // Telemetria sesji: włączona, ale bez zgody nic nie wychodzi.
    val records = mutableListOf<Map<String, Any?>>()
    val telemetrySession = Session(
        book = book, peerId = "bakita", transport = InMemoryTransport(),
        telemetry = Telemetry(enabled = true, sink = { records.add(it) }),
    )
    telemetrySession.initiateCall()
    checkEq("telemetria sesji bez zgody milczy", records.size, 0)
    telemetrySession.enableBackgroundConsent(BackgroundChannel.TELEMETRY)
    telemetrySession.sendTextMessage("hej")
    check("telemetria sesji po zgodzie zapisuje", records.isNotEmpty())
    val recordsBefore = records.size
    telemetrySession.disableBackgroundConsent(BackgroundChannel.TELEMETRY)
    telemetrySession.sendTextMessage("hej znowu")
    checkEq("telemetria sesji po wyłączeniu milczy", records.size, recordsBefore)

    // Automatyczna odpowiedź sygnalizacyjna tylko po zgodzie;
    // jawne odbierz przechodzi zawsze.
    val incomingTransport = InMemoryTransport()
    val incoming = Session(
        book = book, peerId = "bakita", transport = incomingTransport,
        telemetry = Telemetry(enabled = false),
    )
    checkEq("przychodzące dzwoni lokalnie", incoming.onInvite("call-in-1"), "ring")
    checkEq("ringing bez zgody nie wychodzi", incomingTransport.control.size, 0)
    incoming.enableBackgroundConsent(BackgroundChannel.SIGNALING)
    checkEq("duplikat zaproszenia", incoming.onInvite("call-in-1"), "duplicate")
    checkEq("ringing po zgodzie wychodzi", incomingTransport.control.size, 1)
    incoming.acceptCall()
    check("ramka audio po jawnym odbierz", incoming.sendAudioFrame(ByteArray(640)))

    // Komendy CLI zgody.
    checkEq("zgoda status", parseCommand("zgoda").command, "consent_status")
    val enableAll = parseCommand("zgoda wlacz")
    checkEq("zgoda wlacz", enableAll.command, "consent_enable")
    checkEq("zgoda wlacz wszystko", enableAll.argument, "all")
    checkEq(
        "zgoda wylacz telemetria",
        parseCommand("zgoda wylacz telemetria").argument, "telemetria",
    )
    checkEq(
        "zgoda wlacz kolejka",
        parseCommand("zgoda włącz kolejka").argument, "kolejka",
    )
    check(
        "zgoda nieznany kanał",
        parseCommand("zgoda wlacz radio").argument?.startsWith("invalid:") == true,
    )
    check("help zawiera zgoda", helpText().contains("zgoda wlacz"))
}

private fun testChatbot() {
    val book = demoBook()
    // Bot poza książką: nie znajomy, nie łączy się jak znajomy.
    check("chatbot nie w książce", book.get(CHATBOT_ID) == null)
    check("chatbot canConnect false w książce", !book.canConnect(CHATBOT_ID))
    checkThrows("chatbot nie requireFriend") { book.requireFriend(CHATBOT_ID) }

    val fake = FakeChatbotBackend(providerKind = ChatbotProviderKind.EXTERNAL)
    val chatbot = Chatbot(backend = fake)
    checkEq("chatbot id", chatbot.id, "chatbot")
    check("chatbot etykieta bot nie człowiek", chatbot.label.contains("bot, nie człowiek"))
    check("chatbot isBot", chatbot.isBot)
    check("chatbot nie znajomy", !chatbot.isFriend && !chatbot.canConnect)
    // Domyślnie wyłączony i nie pisze pierwszy.
    check("chatbot domyślnie wyłączony", !chatbot.enabled)
    checkEq("bot nie pisze pierwszy (0 wywołań)", fake.calls, 0)
    checkThrows("ask przy wyłączonym") {
        chatbot.ask("hej", chatbot.consentFor("hej"))
    }
    checkEq("wyłączony nic nie wysłał", fake.calls, 0)
    // Włączenie przez właściciela: ostrzeżenie o zewnętrznym dostawcy,
    // samo włączenie niczego nie wysyła.
    val warning = chatbot.enable()
    check("ostrzeżenie zewnętrzny dostawca", warning.contains("zewnętrzny dostawca"))
    check("chatbot włączony", chatbot.enabled)
    checkEq("włączenie nie wysyła (bot nie pisze pierwszy)", fake.calls, 0)
    // Zgoda nadawcy: bez tokenu blokada, token na inną treść blokada.
    checkThrows("ask bez tokenu zgody") { chatbot.ask("hej") }
    checkThrows("ask token na inną treść") {
        chatbot.ask("inna treść", chatbot.consentFor("hej"))
    }
    checkEq("blokada zgody nic nie wysłała", fake.calls, 0)
    // Poprawny token na dokładnie tę treść: odpowiedź oznaczona jako bot.
    val token = chatbot.consentFor("jak się masz?")
    val reply = chatbot.ask("jak się masz?", token)
    checkEq("odpowiedź senderId chatbot", reply.senderId, "chatbot")
    check("odpowiedź oznaczona bot", reply.isBot && reply.senderLabel.contains("bot"))
    check("odpowiedź display z etykietą", reply.displayText().startsWith("[Chatbot (bot, nie człowiek)]"))
    checkEq("głos odpowiedzi system_tts", reply.voiceMode, "system_tts")
    check("odpowiedź nie klon głosu", reply.voiceMode != "cloned_voice")
    checkEq("historia po pytaniu", chatbot.history.size, 2)
    // Token jednorazowy: ponowne użycie blokuje.
    checkThrows("token zgody drugi raz") { chatbot.ask("jak się masz?", token) }
    checkEq("ponowny token nic nie wysłał", fake.calls, 1)
    // Historia tylko tej rozmowy idzie do backendu.
    chatbot.ask("drugie pytanie", chatbot.consentFor("drugie pytanie"))
    checkEq("backend dostał historię sesji", fake.lastMessages.size, 3)
    checkEq("historia rośnie w sesji", chatbot.history.size, 4)
    // Izolacja: drugi chatbot nie widzi historii pierwszego.
    val fake2 = FakeChatbotBackend()
    val other = Chatbot(backend = fake2)
    other.enable()
    other.ask("osobne", other.consentFor("osobne"))
    checkEq("izolacja historii rozmów", fake2.lastMessages.size, 1)
    // Limit 1000 znaków i puste pytanie.
    checkThrows("pytanie za długie") {
        chatbot.ask("x".repeat(1001), chatbot.consentFor("krótkie"))
    }
    checkThrows("pytanie puste") { chatbot.consentFor("   ") }
    val longOk = "x".repeat(1000)
    chatbot.ask(longOk, chatbot.consentFor(longOk))
    check("pytanie 1000 znaków przechodzi", fake.calls >= 3)
    // Wyłączenie czyści historię; ponowne włączenie jej nie odtwarza.
    chatbot.disable()
    check("chatbot wyłączony po disable", !chatbot.enabled)
    checkEq("historia wyczyszczona przy disable", chatbot.history.size, 0)
    chatbot.enable()
    checkEq("historia pusta po ponownym włączeniu", chatbot.history.size, 0)
    check("status zawiera etykietę bota", chatbot.statusText().contains("bot, nie człowiek"))

    // Bez klucza: niedostępny z jasnym powodem, włączenie odrzucone.
    val noKey = OpenAiCompatibleChatbotBackend(apiKey = null)
    check("deepseek bez klucza niedostępny", !noKey.available)
    check(
        "powód braku klucza jasny",
        noKey.unavailableReason?.contains("DEEPSEEK_API_KEY") == true,
    )
    val unavailable = Chatbot(backend = noKey)
    checkThrows("włączenie bez klucza odrzucone") { unavailable.enable() }
    check("bez klucza zostaje wyłączony", !unavailable.enabled)
    check(
        "status bez klucza pokazuje powód",
        unavailable.statusText().contains("DEEPSEEK_API_KEY"),
    )
    check(
        "backend z env bez klucza niedostępny",
        !chatbotBackendFromEnv(emptyMap()).available,
    )
    // Z kluczem (atrapa transportu, bez sieci): klucz tylko w nagłówku,
    // nigdy w statusie/toString/ciele; endpoint i model konfigurowalne.
    var seenUrl = ""
    var seenHeaders: Map<String, String> = emptyMap()
    var seenBody = ""
    val deepSeek = OpenAiCompatibleChatbotBackend(
        endpoint = "https://example.invalid/chat/completions",
        model = "deepseek-chat",
        apiKey = "sekret-testowy-klucz",
        transport = { url, headers, body ->
            seenUrl = url
            seenHeaders = headers
            seenBody = body
            200 to "{\"choices\":[{\"message\":{\"role\":\"assistant\"," +
                "\"content\":\"Cześć! Jestem botem.\\nDruga linia.\"}}]}"
        },
    )
    check("deepseek z kluczem dostępny", deepSeek.available)
    val deepSeekBot = Chatbot(backend = deepSeek)
    deepSeekBot.enable()
    val deepSeekReply = deepSeekBot.ask("hej", deepSeekBot.consentFor("hej"))
    checkEq("deepseek odpowiedź sparsowana", deepSeekReply.text, "Cześć! Jestem botem.\nDruga linia.")
    checkEq("endpoint konfigurowalny", seenUrl, "https://example.invalid/chat/completions")
    check("model deepseek-chat w żądaniu", seenBody.contains("\"model\":\"deepseek-chat\""))
    checkEq(
        "klucz tylko w nagłówku Authorization",
        seenHeaders["Authorization"], "Bearer sekret-testowy-klucz",
    )
    check("klucza nie ma w ciele żądania", !seenBody.contains("sekret-testowy-klucz"))
    check("klucza nie ma w statusie", !deepSeekBot.statusText().contains("sekret-testowy-klucz"))
    check("klucza nie ma w toString", !deepSeek.toString().contains("sekret-testowy-klucz"))
    // Błąd HTTP: tylko kod statusu, bez ciała i bez klucza.
    val failing = OpenAiCompatibleChatbotBackend(
        apiKey = "sekret-testowy-klucz",
        transport = { _, _, _ -> 401 to "sekret-testowy-klucz w ciele błędu" },
    )
    val failingBot = Chatbot(backend = failing)
    failingBot.enable()
    var errorText = ""
    try {
        failingBot.ask("hej", failingBot.consentFor("hej"))
    } catch (error: IllegalStateException) {
        errorText = error.message ?: ""
    }
    check("błąd HTTP pokazuje kod", errorText.contains("401"))
    check("błąd HTTP bez klucza i ciała", !errorText.contains("sekret-testowy-klucz"))
    checkEq("historia po błędzie backendu pusta", failingBot.history.size, 0)

    // Ollama lokalnie: bez klucza, ostrzeżenie o lokalnym działaniu.
    val ollama = OllamaChatbotBackend(
        transport = { _, _, _ ->
            200 to "{\"message\":{\"role\":\"assistant\",\"content\":\"Lokalna odpowiedź.\"}}"
        },
    )
    check("ollama lokalna", ollama.providerKind == ChatbotProviderKind.LOCAL)
    val ollamaBot = Chatbot(backend = ollama)
    check("ostrzeżenie ollama lokalnie", ollamaBot.enable().contains("lokalnie"))
    checkEq(
        "ollama odpowiedź",
        ollamaBot.ask("hej", ollamaBot.consentFor("hej")).text,
        "Lokalna odpowiedź.",
    )
    check(
        "env ollama wybiera lokalny backend",
        chatbotBackendFromEnv(mapOf("OLLAMA_MODEL" to "llama3.2"))
            .providerKind == ChatbotProviderKind.LOCAL,
    )

    // Komendy CLI chatbota.
    checkEq("chatbot status", parseCommand("chatbot status").command, "chatbot_status")
    checkEq("chatbot sam", parseCommand("chatbot").command, "chatbot_status")
    checkEq("chatbot wlacz", parseCommand("chatbot wlacz").command, "chatbot_enable")
    checkEq("chatbot włącz", parseCommand("chatbot włącz").command, "chatbot_enable")
    checkEq("chatbot wylacz", parseCommand("chatbot wylacz").command, "chatbot_disable")
    val askCmd = parseCommand("chatbot jaka jest pogoda?")
    checkEq("chatbot pytanie", askCmd.command, "chatbot_ask")
    checkEq("chatbot pytanie tekst", askCmd.text, "jaka jest pogoda?")
    val msgCmd = parseCommand("wiadomosc do chatbota cześć bocie")
    checkEq("wiadomosc do chatbota", msgCmd.command, "chatbot_ask")
    checkEq("wiadomosc do chatbota cel", msgCmd.targetId, "chatbot")
    checkEq("wiadomosc do chatbota tekst", msgCmd.text, "cześć bocie")
    checkEq(
        "wiadomosc do chatbot",
        parseCommand("wiadomosc do chatbot hej").command, "chatbot_ask",
    )
    check("help zawiera chatbot", helpText().contains("chatbot wlacz"))
}

private fun acceptedSession(
    book: AddressBook,
    transport: InMemoryTransport,
    telemetry: Telemetry = Telemetry(enabled = false),
    webRtcBackend: WebRtcBackend? = null,
    deliveryRouter: VoiceDeliveryRouter = VoiceDeliveryRouter(),
): Pair<Session, String> {
    val session = Session(
        book = book, peerId = "bakita", transport = transport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        deliveryRouter = deliveryRouter,
        telemetry = telemetry,
        webRtcBackend = webRtcBackend,
    )
    val callId = session.initiateCall()
    check("sesja testowa zaakceptowana", session.onAccept(callId))
    return session to callId
}

private fun testRtt() {
    val book = demoBook()
    // Domyślnie wyłączony u obu stron; włączenie i wysyłka przed
    // akceptacją to wyjątek i nic nie wychodzi.
    val earlyTransport = InMemoryTransport()
    val early = Session(
        book = book, peerId = "bakita", transport = earlyTransport,
        telemetry = Telemetry(enabled = false),
    )
    check("RTT domyślnie wyłączony lokalnie", !early.rttStatus().localEnabled)
    check("RTT domyślnie wyłączony u rozmówcy", !early.rttStatus().peerEnabled)
    check("RTT domyślnie nieaktywny", !early.rttStatus().active)
    checkThrows("RTT włączenie przed akceptacją") { early.setRttEnabled(true) }
    checkThrows("RTT wysyłka przed akceptacją") { early.sendRttText("hej") }
    checkEq("RTT przed akceptacją nic nie wyszło", earlyTransport.control.size, 0)
    check("RTT po odmowie nadal wyłączony", !early.rttStatus().localEnabled)
    // Stan rozmówcy przed akceptacją nie włącza strumienia.
    early.onRttState(true)
    check("rtt_state przed akceptacją ignorowane", !early.rttStatus().peerEnabled)

    val transport = InMemoryTransport()
    val (session, callId) = acceptedSession(book, transport)
    fun peerFrame(
        seq: Int, op: String, text: String = "", count: Int = 0,
    ): Map<String, Any?> = mapOf(
        "type" to "rtt", "callId" to callId, "seq" to seq,
        "op" to op, "text" to text, "count" to count,
    )
    // Wysyłka bez włączenia zablokowana; samo lokalne włączenie
    // nie wystarczy (obie strony muszą włączyć).
    checkThrows("RTT wysyłka bez włączenia") { session.sendRttText("hej") }
    session.setRttEnabled(true)
    checkEq(
        "rtt_state true wysłane",
        transport.control.last()["type"], "rtt_state",
    )
    checkEq("rtt_state enabled true", transport.control.last()["enabled"], true)
    val controlBeforePeer = transport.control.size
    checkThrows("RTT wysyłka bez włączenia rozmówcy") { session.sendRttText("hej") }
    checkEq(
        "RTT bez rozmówcy nic nie wyszło",
        transport.control.size, controlBeforePeer,
    )
    session.onRttState(true)
    check("RTT aktywny po obu włączeniach", session.rttStatus().active)

    // Znaki na żywo: ramka insert od razu, snapshot przed newline.
    val frames = session.sendRttText("czesc")
    checkEq("RTT jedna ramka insert", frames.size, 1)
    checkEq("RTT ramka type", frames[0]["type"], "rtt")
    checkEq("RTT ramka callId", frames[0]["callId"], callId)
    checkEq("RTT ramka seq od 0", frames[0]["seq"], 0)
    checkEq("RTT ramka op insert", frames[0]["op"], "insert")
    checkEq("RTT ramka text", frames[0]["text"], "czesc")
    checkEq("RTT własna linia na żywo", session.rttStatus().ownCurrent, "czesc")
    val live = session.receiveRttFrame("bakita", peerFrame(0, "insert", "he"))
    checkEq("RTT znaki rozmówcy na żywo przed końcem", live?.current, "he")
    checkEq(
        "RTT kolejna porcja na żywo",
        session.receiveRttFrame("bakita", peerFrame(1, "insert", "j"))?.current,
        "hej",
    )
    // Backspace i newline własnej linii; historia tylko sesji.
    val backspace = session.sendRttBackspace(1)
    checkEq("RTT backspace op", backspace["op"], "backspace")
    checkEq("RTT backspace count", backspace["count"], 1)
    checkEq("RTT backspace seq", backspace["seq"], 1)
    checkEq("RTT linia po backspace", session.rttStatus().ownCurrent, "czes")
    session.sendRttNewline()
    checkEq("RTT własna historia po newline", session.rttStatus().ownHistory, listOf("czes"))
    checkEq("RTT własna linia pusta po newline", session.rttStatus().ownCurrent, "")
    // Chunki maks. 32 znaki.
    val chunked = session.sendRttText("a".repeat(40))
    checkEq("RTT chunki 40 znaków = 2 ramki", chunked.size, 2)
    checkEq("RTT chunk maks 32", (chunked[0]["text"] as String).length, 32)
    checkEq("RTT chunk reszta 8", (chunked[1]["text"] as String).length, 8)
    checkEq("RTT seq rośnie", chunked[1]["seq"], 4)
    session.sendRttNewline()

    // Obcy/kontakt i zły callId/format odrzucane bez zmiany stanu.
    checkEq(
        "RTT ramka od kontaktu odrzucona",
        session.receiveRttFrame("ewa", peerFrame(2, "insert", "x")), null,
    )
    checkEq(
        "RTT ramka od obcego odrzucona",
        session.receiveRttFrame("ktos", peerFrame(2, "insert", "x")), null,
    )
    checkEq(
        "RTT zły callId odrzucony",
        session.receiveRttFrame(
            "bakita",
            peerFrame(2, "insert", "x") + ("callId" to "call-inny-9"),
        ),
        null,
    )
    checkEq(
        "RTT nieznana operacja odrzucona",
        session.receiveRttFrame("bakita", peerFrame(2, "skok", "x")), null,
    )
    checkEq("RTT stan bez zmian po obcych", session.rttStatus().current, "hej")

    // Kolejność buforem i duplikaty.
    checkEq(
        "RTT ramka z przyszłości czeka",
        session.receiveRttFrame("bakita", peerFrame(3, "insert", "!")), null,
    )
    checkEq(
        "RTT brakująca ramka domyka kolejność",
        session.receiveRttFrame("bakita", peerFrame(2, "insert", "?"))?.current,
        "hej?!",
    )
    checkEq(
        "RTT duplikat zastosowanej odrzucony",
        session.receiveRttFrame("bakita", peerFrame(2, "insert", "?")), null,
    )
    checkEq(
        "RTT przyszła czeka w buforze",
        session.receiveRttFrame("bakita", peerFrame(5, "insert", "b")), null,
    )
    checkEq(
        "RTT duplikat w buforze odrzucony",
        session.receiveRttFrame("bakita", peerFrame(5, "insert", "b")), null,
    )
    checkEq(
        "RTT bufor zastosowany w kolejności",
        session.receiveRttFrame("bakita", peerFrame(4, "insert", "a"))?.current,
        "hej?!ab",
    )
    // Newline rozmówcy: linia do historii sesji; clear czyści bieżącą.
    val afterNewline = session.receiveRttFrame("bakita", peerFrame(6, "newline"))
    checkEq("RTT historia rozmówcy", afterNewline?.history, listOf("hej?!ab"))
    checkEq("RTT bieżąca pusta po newline", afterNewline?.current, "")
    session.receiveRttFrame("bakita", peerFrame(7, "insert", "now"))
    checkEq("RTT bieżąca przed wyłączeniem rozmówcy", session.rttStatus().current, "now")

    // Wyłączenie przez odbiorcę/rozmówcę zatrzymuje strumień.
    session.onRttState(false)
    check("RTT rozmówca wyłączony", !session.rttStatus().peerEnabled)
    checkEq("RTT linia rozmówcy wyczyszczona", session.rttStatus().current, "")
    checkEq(
        "RTT historia zostaje do rozłączenia",
        session.rttStatus().history, listOf("hej?!ab"),
    )
    checkThrows("RTT wysyłka po wyłączeniu rozmówcy") { session.sendRttText("hej") }
    checkEq(
        "RTT ramka po wyłączeniu rozmówcy odrzucona",
        session.receiveRttFrame("bakita", peerFrame(8, "insert", "x")), null,
    )

    // Wyłączenie przez nadawcę/właściciela: rtt_state false,
    // bieżący tekst/historia/bufory czyszczone lokalnie.
    session.setRttEnabled(false)
    checkEq("rtt_state false wysłane", transport.control.last()["type"], "rtt_state")
    checkEq("rtt_state enabled false", transport.control.last()["enabled"], false)
    check("RTT lokalnie wyłączony", !session.rttStatus().localEnabled)
    checkEq("RTT historia wyczyszczona przy wyłączeniu", session.rttStatus().history.size, 0)
    checkEq(
        "RTT własna historia wyczyszczona",
        session.rttStatus().ownHistory.size, 0,
    )
    checkThrows("RTT wysyłka po wyłączeniu lokalnym") { session.sendRttText("hej") }

    // Ponowne włączenie obu stron działa, seq biegnie dalej.
    session.setRttEnabled(true)
    session.onRttState(true)
    val resumed = session.sendRttText("znowu")
    checkEq("RTT seq po ponownym włączeniu biegnie dalej", resumed[0]["seq"], 6)
    checkEq(
        "RTT odbiór po ponownym włączeniu",
        session.receiveRttFrame("bakita", peerFrame(8, "insert", "x"))?.current,
        "x",
    )
    session.sendRttNewline()
    session.receiveRttFrame("bakita", peerFrame(9, "newline"))

    // Rozłączenie resetuje RTT i czyści historię.
    session.endCall()
    check("RTT po rozłączeniu wyłączony", !session.rttStatus().active)
    checkEq("RTT historia po rozłączeniu pusta", session.rttStatus().history.size, 0)
    checkEq(
        "RTT własna historia po rozłączeniu pusta",
        session.rttStatus().ownHistory.size, 0,
    )
    checkEq("RTT bieżąca po rozłączeniu pusta", session.rttStatus().current, "")
    checkThrows("RTT włączenie po rozłączeniu") { session.setRttEnabled(true) }

    // zgoda wylacz resetuje RTT, czyści historię i powiadamia peer.
    val consentTransport = InMemoryTransport()
    val (consentSession, consentCallId) = acceptedSession(book, consentTransport)
    consentSession.setRttEnabled(true)
    consentSession.onRttState(true)
    consentSession.sendRttText("hej")
    consentSession.sendRttNewline()
    consentSession.receiveRttFrame(
        "bakita",
        mapOf(
            "type" to "rtt", "callId" to consentCallId, "seq" to 0,
            "op" to "insert", "text" to "czesc",
        ),
    )
    consentSession.receiveRttFrame(
        "bakita",
        mapOf(
            "type" to "rtt", "callId" to consentCallId, "seq" to 1,
            "op" to "newline",
        ),
    )
    checkEq("RTT historia przed zgoda wylacz", consentSession.rttStatus().history.size, 1)
    consentSession.disableBackgroundConsent()
    check("RTT po zgoda wylacz wyłączony", !consentSession.rttStatus().active)
    checkEq(
        "RTT historia po zgoda wylacz pusta",
        consentSession.rttStatus().history.size, 0,
    )
    checkEq(
        "zgoda wylacz wysyła rtt_state false",
        consentTransport.control.last()["enabled"], false,
    )
    checkThrows("RTT wysyłka po zgoda wylacz") { consentSession.sendRttText("hej") }

    // Zdalne rozłączenie też czyści RTT.
    val remoteTransport = InMemoryTransport()
    val (remoteSession, remoteCallId) = acceptedSession(book, remoteTransport)
    remoteSession.setRttEnabled(true)
    remoteSession.onRttState(true)
    remoteSession.sendRttText("hej")
    remoteSession.sendRttNewline()
    check("onRemoteEnd", remoteSession.onRemoteEnd(remoteCallId))
    checkEq(
        "RTT historia po zdalnym rozłączeniu pusta",
        remoteSession.rttStatus().ownHistory.size, 0,
    )
    check("RTT po zdalnym rozłączeniu wyłączony", !remoteSession.rttStatus().active)

    // Limity: tempo 100 znaków/s wg zegara sesji, nadmiar = nic.
    val rateTransport = InMemoryTransport()
    val (rateSession, _) = acceptedSession(book, rateTransport)
    rateSession.setRttEnabled(true)
    rateSession.onRttState(true)
    rateSession.setNow(100.0)
    rateSession.sendRttText("x".repeat(100))
    val rateControl = rateTransport.control.size
    checkThrows("RTT limit tempa 100/s") { rateSession.sendRttText("y") }
    checkEq("RTT nadmiar tempa nic nie wysłał", rateTransport.control.size, rateControl)
    rateSession.setNow(101.0)
    rateSession.sendRttText("y")
    check("RTT po sekundzie znowu wysyła", rateTransport.control.size > rateControl)

    // Limit bieżącej linii 1000 znaków.
    val lineTransport = InMemoryTransport()
    val (lineSession, _) = acceptedSession(book, lineTransport)
    lineSession.setRttEnabled(true)
    lineSession.onRttState(true)
    var lineNow = 200.0
    repeat(10) {
        lineSession.setNow(lineNow)
        lineSession.sendRttText("z".repeat(100))
        lineNow += 1.1
    }
    checkEq("RTT linia 1000 znaków", lineSession.rttStatus().ownCurrent.length, 1000)
    val lineControl = lineTransport.control.size
    lineSession.setNow(lineNow)
    checkThrows("RTT limit linii 1000") { lineSession.sendRttText("z") }
    checkEq("RTT nadmiar linii nic nie wysłał", lineTransport.control.size, lineControl)

    // Kanał wprost: luka >32 przeskakuje, historia maks. 100 linii,
    // odbierana linia przycinana do 1000.
    val gapChannel = RttChannel()
    var gapSnapshot: RttSnapshot? = null
    for (seq in 1..33) {
        gapSnapshot = gapChannel.applyFrame(
            RttFrame(seq = seq, op = RTT_OP_INSERT, text = "x"),
        ) ?: gapSnapshot
    }
    checkEq("RTT luka >32 przeskok do najstarszej", gapSnapshot?.current?.length, 33)
    val historyChannel = RttChannel()
    var historySeq = 0
    for (line in 0..104) {
        historyChannel.applyFrame(
            RttFrame(seq = historySeq++, op = RTT_OP_INSERT, text = "l$line"),
        )
        historyChannel.applyFrame(RttFrame(seq = historySeq++, op = RTT_OP_NEWLINE))
    }
    checkEq(
        "RTT historia maks 100 linii",
        historyChannel.status().history.size, 100,
    )
    checkEq("RTT historia trzyma najnowsze", historyChannel.status().history.first(), "l5")
    checkEq("RTT historia ostatnia linia", historyChannel.status().history.last(), "l104")
    val truncChannel = RttChannel()
    var truncSnapshot: RttSnapshot? = null
    for (seq in 0 until 40) {
        truncSnapshot = truncChannel.applyFrame(
            RttFrame(seq = seq, op = RTT_OP_INSERT, text = "q".repeat(32)),
        )
    }
    checkEq("RTT odbierana linia maks 1000", truncSnapshot?.current?.length, 1000)

    // Telemetria rtt.frame: tylko direction i length_bucket.
    val records = mutableListOf<Map<String, Any?>>()
    val telemetryTransport = InMemoryTransport()
    val (telemetrySession, telemetryCallId) = acceptedSession(
        book, telemetryTransport,
        telemetry = Telemetry(enabled = true, sink = { records.add(it) }),
    )
    telemetrySession.enableBackgroundConsent(BackgroundChannel.TELEMETRY)
    telemetrySession.setRttEnabled(true)
    telemetrySession.onRttState(true)
    telemetrySession.sendRttText("hej")
    telemetrySession.receiveRttFrame(
        "bakita",
        mapOf(
            "type" to "rtt", "callId" to telemetryCallId, "seq" to 0,
            "op" to "insert", "text" to "czesc",
        ),
    )
    val rttRecords = records.filter { it["name"] == "rtt.frame" }
    checkEq("telemetria rtt.frame out+in", rttRecords.size, 2)
    val outAttrs = rttRecords[0]["attributes"] as Map<*, *>
    val inAttrs = rttRecords[1]["attributes"] as Map<*, *>
    checkEq("telemetria RTT direction out", outAttrs["direction"], "out")
    checkEq("telemetria RTT direction in", inAttrs["direction"], "in")
    checkEq("telemetria RTT length_bucket", outAttrs["length_bucket"], "1-10")
    check(
        "telemetria RTT bez treści",
        !outAttrs.containsKey("text") && !inAttrs.containsKey("text"),
    )
    check(
        "telemetria RTT tylko dozwolone klucze",
        outAttrs.keys.all { it in setOf("outcome", "direction", "length_bucket") },
    )

    // Komendy CLI RTT.
    checkEq("rtt samo = status", parseCommand("rtt").command, "rtt_status")
    checkEq("rtt status", parseCommand("rtt status").command, "rtt_status")
    checkEq("rtt wlacz", parseCommand("rtt wlacz").command, "rtt_enable")
    checkEq("rtt włącz", parseCommand("rtt włącz").command, "rtt_enable")
    checkEq("rtt wylacz", parseCommand("rtt wylacz").command, "rtt_disable")
    val rttText = parseCommand("rtt czesc bakita")
    checkEq("rtt tekst komenda", rttText.command, "rtt_text")
    checkEq("rtt tekst treść", rttText.text, "czesc bakita")
    checkEq(
        "rtt wlacz teraz to tekst",
        parseCommand("rtt wlacz teraz").text, "wlacz teraz",
    )
    check("help zawiera rtt", helpText().contains("rtt wlacz"))
}

private fun testWebRtc() {
    val book = demoBook()
    // Brak domyślnych serwerów: pusta lista ICE, żaden obcy STUN.
    val defaultConfig = WebRtcConfig()
    checkEq("WebRTC domyślnie zero serwerów ICE", defaultConfig.iceServers.size, 0)
    check("WebRTC domyślnie brak ICE", !defaultConfig.hasIceServers)
    check(
        "WebRTC status mówi o braku obcego STUN",
        defaultConfig.statusText().contains("żaden obcy STUN/TURN"),
    )
    // Serwer tylko od użytkownika, dane TURN poza statusem/logami.
    val userConfig = WebRtcConfig(
        listOf(
            IceServer(
                listOf("turn:turn.example.com:3478"),
                username = "armani-turn",
                credential = "sekret-turn-haslo",
            ),
        ),
    )
    check("WebRTC serwer użytkownika", userConfig.hasIceServers)
    check(
        "WebRTC status bez credential",
        !userConfig.statusText().contains("sekret-turn-haslo"),
    )
    check(
        "IceServer toString bez credential",
        !userConfig.iceServers[0].toString().contains("sekret-turn-haslo"),
    )
    checkThrows("IceServer zły schemat") { IceServer(listOf("https://example.com")) }
    checkThrows("IceServer bez adresu") { IceServer(emptyList()) }
    // Sygnał offer/answer/ice: mapa tam i z powrotem, zły format null.
    val offerSignal = WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 x")
    checkEq(
        "WebRTC signal round-trip",
        WebRtcSignal.fromMap(offerSignal.toMap("call-1"))?.sdp, "v=0 x",
    )
    checkEq(
        "WebRTC signal zły format null",
        WebRtcSignal.fromMap(mapOf("type" to "webrtc", "kind" to "offer")), null,
    )
    // Transport samodzielny: obcy/kontakt odrzucony od razu.
    checkThrows("WebRTC sesja z kontaktem") {
        WebRtcTransport(book, "ewa", backend = FakeWebRtcBackend())
    }

    // Bez backendu niedostępny z powodem, także po akceptacji.
    val noBackendTransport = InMemoryTransport()
    val (noBackendSession, _) = acceptedSession(book, noBackendTransport)
    check("WebRTC bez backendu niedostępny", !noBackendSession.webRtc.available)
    check(
        "WebRTC powód braku backendu jasny",
        noBackendSession.webRtc.statusText().contains("org.webrtc"),
    )
    checkThrows("WebRTC włączenie bez backendu") { noBackendSession.webRtc.enable() }
    checkEq(
        "WebRTC bez backendu nic nie wysłał",
        noBackendTransport.control.count { it["type"] == "webrtc" }, 0,
    )

    // Fałszywy backend: blokada przed akceptacją i bez zgody.
    val fake = FakeWebRtcBackend(
        localCandidates = listOf(
            WebRtcSignal(
                kind = WebRtcSignalKind.ICE,
                candidate = "candidate:1 1 udp 1 192.168.1.2 5000 typ host",
                sdpMid = "0", sdpMLineIndex = 0,
            ),
        ),
    )
    val heard = mutableListOf<ByteArray>()
    val router = VoiceDeliveryRouter(
        headphones = HeadphoneChannel { heard.add(it) },
    )
    val transport = InMemoryTransport()
    val session = Session(
        book = book, peerId = "bakita", transport = transport,
        synthesizer = FakeSynthesizer(),
        voiceProfile = SenderVoiceProfile("armani", "Armani"),
        deliveryRouter = router,
        telemetry = Telemetry(enabled = false),
        webRtcBackend = fake,
    )
    check("WebRTC domyślnie wyłączony", !session.webRtc.enabled)
    checkThrows("WebRTC włączenie przed akceptacją") { session.webRtc.enable() }
    checkEq("WebRTC przed akceptacją backend nietknięty", fake.calls.size, 0)
    val callId = session.initiateCall()
    checkThrows("WebRTC włączenie w ringing") { session.webRtc.enable() }
    check("WebRTC sesja zaakceptowana", session.onAccept(callId))
    // Po akceptacji, ale bez jawnego włączenia (zgody): blokada.
    checkThrows("WebRTC offer bez zgody") { session.webRtc.createOfferAndSend() }
    checkThrows("WebRTC audio bez zgody") { session.webRtc.sendAudioFrame(ByteArray(640)) }
    checkEq(
        "WebRTC offer od rozmówcy bez zgody odrzucony",
        session.webRtc.receiveSignal(
            "bakita",
            WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 peer").toMap(callId),
        ),
        null,
    )
    fake.emitLocalCandidates()
    checkEq("WebRTC kandydat ICE bez zgody odrzucony", session.webRtc.droppedLocalCandidates, 1)
    checkEq("WebRTC bez zgody backend nietknięty", fake.calls.size, 0)
    checkEq(
        "WebRTC bez zgody zero sygnalizacji",
        transport.control.count { it["type"] == "webrtc" }, 0,
    )

    // Jawne włączenie właściciela: offer/ice/audio przez fake.
    session.webRtc.enable()
    check("WebRTC włączony przez właściciela", session.webRtc.enabled)
    val offer = session.webRtc.createOfferAndSend()
    checkEq("WebRTC offer kind", offer.kind, WebRtcSignalKind.OFFER)
    checkEq("WebRTC offer sygnalizacja type", transport.control.last()["type"], "webrtc")
    checkEq("WebRTC offer sygnalizacja kind", transport.control.last()["kind"], "offer")
    checkEq("WebRTC offer callId", transport.control.last()["callId"], callId)
    fake.emitLocalCandidates()
    checkEq("WebRTC ice sygnalizacja kind", transport.control.last()["kind"], "ice")
    check(
        "WebRTC ice kandydat w sygnalizacji",
        (transport.control.last()["candidate"] as String).startsWith("candidate:"),
    )
    check("WebRTC audio po włączeniu", session.webRtc.sendAudioFrame(ByteArray(640)))
    checkEq("WebRTC audio w backendzie", fake.sentAudioFrames.size, 1)

    // Answer i ICE od znajomego; offer od znajomego -> answer.
    checkEq(
        "WebRTC answer od znajomego przyjęty",
        session.webRtc.receiveSignal(
            "bakita",
            WebRtcSignal(WebRtcSignalKind.ANSWER, sdp = "v=0 peer-answer")
                .toMap(callId),
        ),
        null,
    )
    checkEq(
        "WebRTC answer w backendzie",
        fake.remoteDescriptions.last(),
        WebRtcSignalKind.ANSWER to "v=0 peer-answer",
    )
    session.webRtc.receiveSignal(
        "bakita",
        WebRtcSignal(
            kind = WebRtcSignalKind.ICE,
            candidate = "candidate:2 1 udp 1 192.168.1.3 5001 typ host",
            sdpMid = "0", sdpMLineIndex = 0,
        ).toMap(callId),
    )
    checkEq("WebRTC ice rozmówcy w backendzie", fake.addedCandidates.size, 1)
    val answer = session.webRtc.receiveSignal(
        "bakita",
        WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 peer-offer").toMap(callId),
    )
    checkEq("WebRTC answer na offer", answer?.kind, WebRtcSignalKind.ANSWER)
    checkEq("WebRTC answer sygnalizacja", transport.control.last()["kind"], "answer")

    // Obcy/kontakt i zły callId: odrzucane, backend nietknięty.
    val callsBeforeStranger = fake.calls.size
    checkEq(
        "WebRTC offer od kontaktu odrzucony",
        session.webRtc.receiveSignal(
            "ewa",
            WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 ewa").toMap(callId),
        ),
        null,
    )
    checkEq(
        "WebRTC offer od obcego odrzucony",
        session.webRtc.receiveSignal(
            "ktos",
            WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 ktos").toMap(callId),
        ),
        null,
    )
    checkEq(
        "WebRTC zły callId odrzucony",
        session.webRtc.receiveSignal(
            "bakita",
            WebRtcSignal(WebRtcSignalKind.OFFER, sdp = "v=0 x")
                .toMap("call-inny-9"),
        ),
        null,
    )
    checkEq("WebRTC obcy nie rusza backendu", fake.calls.size, callsBeforeStranger)

    // Zdalne audio kanałem odbiorcy; wyciszenie blokuje.
    fake.emitRemoteAudioFrame(ByteArray(640))
    checkEq("WebRTC zdalne audio na słuchawkach", heard.size, 1)
    checkEq(
        "WebRTC zdalne audio delivered",
        session.webRtc.lastRemoteDelivery?.status, "delivered",
    )
    router.setEnabled(CHANNEL_HEADPHONES, false)
    fake.emitRemoteAudioFrame(ByteArray(640))
    checkEq("WebRTC wyciszony kanał blokuje audio", heard.size, 1)
    checkEq(
        "WebRTC wyciszenie status blocked",
        session.webRtc.lastRemoteDelivery?.status, "blocked",
    )
    router.setEnabled(CHANNEL_HEADPHONES, true)

    // zgoda wylacz zamyka WebRTC; ponowne włączenie wymaga komendy.
    session.disableBackgroundConsent()
    check("WebRTC zamknięty przy zgoda wylacz", !session.webRtc.enabled)
    checkEq("WebRTC backend zamknięty przy zgoda wylacz", fake.closeCount, 1)
    checkThrows("WebRTC offer po zgoda wylacz") { session.webRtc.createOfferAndSend() }
    session.webRtc.enable()
    check("WebRTC ponowne jawne włączenie działa", session.webRtc.enabled)
    // Rozłączenie też zamyka.
    session.endCall()
    check("WebRTC zamknięty przy rozłączeniu", !session.webRtc.enabled)
    checkEq("WebRTC backend zamknięty przy rozłączeniu", fake.closeCount, 2)
    checkThrows("WebRTC włączenie po rozłączeniu") { session.webRtc.enable() }
}

fun main() {
    testNetworkId()
    testAddressBook()
    testCallAndSession()
    testThoughtAndDelivery()
    testCommands()
    testTelemetry()
    testXcap()
    testSenderConsent()
    testChatbot()
    testRtt()
    testWebRtc()
    println("Kotlin core tests: $passed passed, $failed failed")
    if (failed > 0) kotlin.system.exitProcess(1)
}
