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
    val on = Telemetry(enabled = true, sink = { records.add(it) })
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
    // Round-trip listy kontaktów i pres-rules.
    val client = XcapClient(
        serverUrl = "https://xcap.example.com/xcap-root",
        user = "xcap:armani@example.com",
        transport = transport,
    )
    check("xcap włączony", client.enabled)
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
}

fun main() {
    testNetworkId()
    testAddressBook()
    testCallAndSession()
    testThoughtAndDelivery()
    testCommands()
    testTelemetry()
    testXcap()
    println("Kotlin core tests: $passed passed, $failed failed")
    if (failed > 0) kotlin.system.exitProcess(1)
}
