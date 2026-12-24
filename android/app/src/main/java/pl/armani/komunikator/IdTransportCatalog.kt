package pl.armani.komunikator

/**
 * Automatic adapter selection for the identifier selected in IdTypes.
 *
 * Selecting an identifier selects a compatible protocol family; it does not
 * claim that external radio equipment, gateways, accounts or Android
 * privileged permissions are present.
 */
enum class IdTransportReadiness {
    NATIVE,                 // Implemented by the app's current transport.
    DISCOVERY_ONLY,         // Used to discover/identify a peer; not routable alone.
    PLATFORM_ADAPTER,       // Android platform API exists; app adapter still required.
    GATEWAY_REQUIRED,       // Requires a separate protocol gateway/server.
    HARDWARE_REQUIRED,      // Requires a compatible external reader/radio.
    METADATA_ONLY,          // Identifier is descriptive and cannot carry messages.
    RESTRICTED,             // OS/carrier privilege restrictions apply.
    CONTROL_ONLY,           // Configuration/control protocol, not chat messaging.
    LEGACY_BLOCKED,         // Insecure legacy protocol; disabled by default.
}

data class IdTransportProfile(
    val idKey: String,
    val system: String,
    val adapter: String,
    val readiness: IdTransportReadiness,
    val purpose: String,
    val requirement: String,
) {
    fun displayText(): String = buildString {
        append("System: ").append(system)
        append("\nAdapter: ").append(adapter)
        append("\nStatus: ").append(readinessLabel(readiness))
        append("\n").append(purpose)
        if (requirement.isNotBlank()) append("\nWymagania: ").append(requirement)
    }

    private fun readinessLabel(value: IdTransportReadiness): String = when (value) {
        IdTransportReadiness.NATIVE -> "wbudowany transport aplikacji"
        IdTransportReadiness.DISCOVERY_ONLY -> "identyfikacja/odkrywanie; wymaga adresu routowalnego"
        IdTransportReadiness.PLATFORM_ADAPTER -> "wymaga adaptera Android"
        IdTransportReadiness.GATEWAY_REQUIRED -> "wymaga serwera lub bramki"
        IdTransportReadiness.HARDWARE_REQUIRED -> "wymaga zgodnego sprzętu"
        IdTransportReadiness.METADATA_ONLY -> "tylko identyfikator — bez transportu wiadomości"
        IdTransportReadiness.RESTRICTED -> "ograniczenia Android/operatora; bez automatycznego odczytu"
        IdTransportReadiness.CONTROL_ONLY -> "konfiguracja/sterowanie — nie transport czatu"
        IdTransportReadiness.LEGACY_BLOCKED -> "niebezpieczny protokół — zablokowany domyślnie"
    }
}

object IdTransportCatalog {
    private val profiles = listOf(
        IdTransportProfile("mac", "LAN Ethernet/Wi-Fi", "ARP/NDP discovery → existing authenticated UDP", IdTransportReadiness.DISCOVERY_ONLY, "MAC służy do odnalezienia urządzenia w tej samej sieci lokalnej; nie jest adresem routowalnym.", "ten sam segment LAN; adres IP/port i sekret pary do rozmowy"),
        IdTransportProfile("ip", "Dyskretny Komunikator UDP", "Existing encrypted/pair-authenticated UDP transport", IdTransportReadiness.NATIVE, "Bezpośredni adres IP jest podstawowym wyborem dla obecnego transportu aplikacji.", "osiągalny IPv4/IPv6 host, port i poprawne parowanie"),
        IdTransportProfile("pager", "POCSAG paging (RIC/CAPCODE)", "POCSAG decoder/encoder gateway", IdTransportReadiness.HARDWARE_REQUIRED, "RIC/CAPCODE identyfikuje odbiornik pagera; sam numer nie dostarcza łącza radiowego.", "odbiornik/nadajnik i kompatybilna bramka radiowa; nadawanie tylko na uprawnionej częstotliwości"),
        IdTransportProfile("flex", "FLEX paging", "FLEX radio gateway/decoder", IdTransportReadiness.HARDWARE_REQUIRED, "Adres FLEX wymaga systemu pagingowego, nie zwykłego połączenia IP.", "kompatybilny modem/radio FLEX i bramka"),
        IdTransportProfile("twotone", "Two-tone selective calling", "Two-tone decoder + radio gateway", IdTransportReadiness.HARDWARE_REQUIRED, "Sygnał wywoławczy/alert; nie jest samodzielnym kanałem tekstowego czatu.", "radio i dekoder/enkoder tonów"),
        IdTransportProfile("aprs", "APRS / AX.25", "KISS TNC or Dire Wolf ↔ APRS-IS", IdTransportReadiness.GATEWAY_REQUIRED, "Wiadomości APRS są krótkie i zależą od sieci radiowej lub bramki APRS-IS.", "znak amatorski, TNC/radio lub dostęp do APRS-IS; transmisja zgodna z lokalnymi przepisami"),
        IdTransportProfile("meshtastic", "Meshtastic mesh", "Meshtastic Client API (Protobuf) over BLE/USB/TCP/WebSocket", IdTransportReadiness.HARDWARE_REQUIRED, "Wybiera transport do węzła Meshtastic; wiadomości są przenoszone przez sieć mesh.", "węzeł Meshtastic i zgoda na parowanie/połączenie"),
        IdTransportProfile("lora", "LoRaWAN", "LoRaWAN Network Server (ChirpStack / The Things Stack) via MQTT/Webhook", IdTransportReadiness.GATEWAY_REQUIRED, "DevEUI identyfikuje urządzenie LoRaWAN, a nie bezpośredniego odbiorcę czatu.", "gateway LoRaWAN, konto/aplikacja w LNS i mapowanie urządzenia"),
        IdTransportProfile("bluetooth", "Bluetooth Low Energy", "Android BluetoothGatt (GATT)", IdTransportReadiness.PLATFORM_ADAPTER, "Adres BLE może być losowany/prywatny; preferuj usługę i identyfikator aplikacyjny urządzenia.", "BLE włączony, uprawnienia Android i urządzenie w zasięgu"),
        IdTransportProfile("zigbee", "Zigbee", "Zigbee2MQTT or ZHA gateway", IdTransportReadiness.GATEWAY_REQUIRED, "EUI-64 identyfikuje urządzenie Zigbee za koordynatorem; komunikator łączy się z bramką.", "koordynator Zigbee i skonfigurowana bramka"),
        IdTransportProfile("thread", "Thread / Matter", "Thread Border Router + Matter controller", IdTransportReadiness.GATEWAY_REQUIRED, "EUI-64 identyfikuje węzeł Thread; komunikacja aplikacyjna przechodzi przez Border Router/Matter.", "sieć Thread i Border Router; urządzenie dodane do fabric"),
        IdTransportProfile("nfc", "Android NFC", "Android NFC Reader Mode / Tag technologies", IdTransportReadiness.PLATFORM_ADAPTER, "UID służy do lokalnego odczytu/identyfikacji tagu, nie do zdalnego adresowania wiadomości.", "telefon z NFC i tag w zasięgu; UID nie jest dowodem autentyczności"),
        IdTransportProfile("rfid", "UHF RFID / EPC", "External RFID reader SDK or reader gateway", IdTransportReadiness.HARDWARE_REQUIRED, "EPC jest identyfikatorem tagu; do komunikacji potrzebny jest czytnik i warstwa aplikacyjna.", "zgodny czytnik RFID i uprawniony dostęp do tagów"),
        IdTransportProfile("imsi", "Mobile network subscriber identity", "No message adapter", IdTransportReadiness.RESTRICTED, "IMSI jest wrażliwym identyfikatorem abonenta; nie jest adresem komunikatora.", "nie odczytujemy IMSI z urządzeń ani nie używamy go do śledzenia"),
        IdTransportProfile("iccid", "SIM/UICC identity", "No message adapter", IdTransportReadiness.RESTRICTED, "ICCID opisuje kartę SIM/UICC, a nie trasę do rozmówcy.", "dostęp zależy od roli/ uprawnień systemowych; preferuj konto aplikacji"),
        IdTransportProfile("imei", "Mobile equipment identity", "No message adapter", IdTransportReadiness.RESTRICTED, "IMEI jest identyfikatorem sprzętu, nie adresem wiadomości.", "Android ogranicza dostęp do uprzywilejowanych ról"),
        IdTransportProfile("satphone", "Satellite messaging gateway", "Provider-specific satellite modem/API adapter", IdTransportReadiness.GATEWAY_REQUIRED, "Ogólny numer telefonu satelitarnego wymaga usługi operatora i zgodnego terminala.", "konto operatora, terminal/modem i obsługiwany interfejs API"),
        IdTransportProfile("iridium", "Iridium", "Iridium messaging/SBD provider gateway", IdTransportReadiness.GATEWAY_REQUIRED, "Wiadomości przez usługę operatora; nie bezpośrednio przez sam identyfikator.", "terminal Iridium i konto/usługa dostawcy"),
        IdTransportProfile("globalstar", "Globalstar", "Globalstar provider messaging gateway", IdTransportReadiness.GATEWAY_REQUIRED, "Zakres funkcji zależy od modelu terminala i usługi Globalstar.", "terminal i aktywna usługa operatora"),
        IdTransportProfile("inmarsat", "Inmarsat", "Inmarsat partner messaging gateway", IdTransportReadiness.GATEWAY_REQUIRED, "Numer/ISN wymaga bramki konkretnej usługi Inmarsat.", "terminal, konto i API/partner operatora"),
        IdTransportProfile("thuraya", "Thuraya", "Thuraya service gateway", IdTransportReadiness.GATEWAY_REQUIRED, "Obsługa wiadomości zależy od terminala i aktywnej usługi.", "terminal i konto operatora"),
        IdTransportProfile("isn", "Inmarsat Serial Number", "No message adapter", IdTransportReadiness.METADATA_ONLY, "ISN jest identyfikatorem terminala; do wysyłki potrzebny jest właściwy adres usługi.", "nie używać ISN jako samodzielnego adresu wiadomości"),
        IdTransportProfile("esn", "Equipment Serial Number", "No message adapter", IdTransportReadiness.METADATA_ONLY, "ESN identyfikuje sprzęt i nie zapewnia transportu.", "brak uniwersalnej trasy wiadomości"),
        IdTransportProfile("meid", "Mobile Equipment Identifier", "No message adapter", IdTransportReadiness.RESTRICTED, "MEID jest identyfikatorem urządzenia, nie adresem komunikatora.", "ograniczenia systemowe; używaj konta aplikacji"),
        IdTransportProfile("sip", "SIP / VoIP", "PJSIP-compatible SIP client ↔ PBX/registrar", IdTransportReadiness.GATEWAY_REQUIRED, "SIP obsługuje sygnalizację połączeń; wiadomości tekstowe zależą od wsparcia SIP MESSAGE/serwera.", "konto SIP, registrar/PBX i konfiguracja TLS/SRTP"),
        IdTransportProfile("xcap", "XCAP / IMS configuration", "XCAP application server client", IdTransportReadiness.CONTROL_ONLY, "XCAP służy do dostępu/zmiany dokumentów konfiguracyjnych, nie do transportu czatu.", "serwer XCAP powiązany z usługą operatora/IMS"),
        IdTransportProfile("p25", "APCO Project 25", "P25 conventional/trunked radio gateway or dispatch console", IdTransportReadiness.HARDWARE_REQUIRED, "Unit ID wymaga kompatybilnej infrastruktury radiowej; nie jest internetowym adresem czatu.", "radio P25 i autoryzowana bramka/konsoleta"),
        IdTransportProfile("mdc1200", "MDC-1200 signaling", "Compatible radio decoder/encoder gateway", IdTransportReadiness.HARDWARE_REQUIRED, "ANI/ID jest sygnalizacją radiową; wiadomości wymagają dodatkowego systemu radiowego.", "radio i zgodny dekoder/bramka"),
        IdTransportProfile("fleetsync", "FleetSync", "Kenwood-compatible FleetSync radio gateway", IdTransportReadiness.HARDWARE_REQUIRED, "Identyfikator floty/jednostki działa w systemie radiowym FleetSync.", "zgodne radio i bramka/konsoleta"),
        IdTransportProfile("nxdn", "NXDN digital radio", "NXDN-compatible IP/radio gateway", IdTransportReadiness.HARDWARE_REQUIRED, "ID abonenta NXDN wymaga infrastruktury NXDN.", "zgodne radio i autoryzowana bramka"),
        IdTransportProfile("dmr", "DMR", "DMR IP Site Connect / gateway / dispatch interface", IdTransportReadiness.HARDWARE_REQUIRED, "ID DMR wskazuje abonenta; wiadomości przechodzą przez sieć DMR lub bramkę.", "zgodne radio, sieć i uprawnienia operatora"),
        IdTransportProfile("mqtt", "MQTT", "MQTT 5 client over TLS to broker", IdTransportReadiness.GATEWAY_REQUIRED, "Host brokera nie identyfikuje użytkownika; temat (topic) i ACL określają adresowanie.", "broker, konto, topic i TLS"),
        IdTransportProfile("coap", "CoAP", "CoAP client/server over UDP with DTLS or OSCORE", IdTransportReadiness.GATEWAY_REQUIRED, "Protokół IoT do zasobów/urządzeń; nie jest typowym komunikatorem.", "endpoint CoAP i klucze DTLS/OSCORE"),
        IdTransportProfile("rtsp", "RTSP media streaming", "RTSP client/player", IdTransportReadiness.CONTROL_ONLY, "RTSP steruje sesją strumienia audio/wideo; nie jest kanałem wiadomości tekstowych.", "serwer RTSP i dostęp do strumienia"),
        IdTransportProfile("onvif", "ONVIF", "ONVIF device discovery/control client", IdTransportReadiness.CONTROL_ONLY, "ONVIF służy do wykrywania i obsługi urządzeń wideo; obraz przez RTSP.", "kamera/rejestrator ONVIF i konto urządzenia"),
        IdTransportProfile("modbus", "Modbus TCP", "Modbus TCP client via OT gateway", IdTransportReadiness.CONTROL_ONLY, "Protokół automatyki przemysłowej, nie czat; domyślnie tylko odczyt.", "urządzenie/serwer Modbus; zapis wymaga osobnego świadomego zezwolenia"),
        IdTransportProfile("bacnet", "BACnet/IP", "BACnet/IP client via building-automation gateway", IdTransportReadiness.CONTROL_ONLY, "Protokół automatyki budynkowej, nie komunikator; domyślnie tylko odczyt.", "urządzenie BACnet i segment sieci OT"),
        IdTransportProfile("upnp", "UPnP / SSDP", "SSDP discovery + UPnP control client", IdTransportReadiness.CONTROL_ONLY, "Wykrywanie i sterowanie usługami w LAN; nie adres czatu.", "urządzenie UPnP w lokalnej sieci"),
        IdTransportProfile("telnet", "Telnet (legacy)", "Disabled legacy TCP adapter", IdTransportReadiness.LEGACY_BLOCKED, "Telnet przesyła dane bez ochrony; nie będzie automatycznie używany do komunikacji.", "zastąpić SSH lub TLS-owym protokołem aplikacyjnym"),
        IdTransportProfile("phone", "Telefonia/SMS Android", "Android ACTION_DIAL / user-approved SMS role adapter", IdTransportReadiness.PLATFORM_ADAPTER, "Numer telefonu jest alternatywnym ID; wybór otwiera dialer/SMS lub zatwierdzony kanał.", "domyślna aplikacja SMS/telefon i zgoda użytkownika"),
        IdTransportProfile("msisdn", "E.164 / telefonia komórkowa", "Android dialer/SMS role adapter", IdTransportReadiness.PLATFORM_ADAPTER, "MSISDN to numer abonenta; dostępność SMS/RCS zależy od operatora i aplikacji domyślnej.", "domyślna aplikacja i uprawnienia/rola Android"),
    ).associateBy { it.idKey }

    fun profileFor(type: IdType): IdTransportProfile =
        profiles[type.key] ?: IdTransportProfile(
            type.key,
            "Unknown identifier",
            "No automatic adapter",
            IdTransportReadiness.METADATA_ONLY,
            "Ten typ nie ma przypisanego transportu.",
            "sprawdź konfigurację",
        )

    fun describe(type: IdType): String = profileFor(type).displayText()
}
