//! Testy parzystości rdzenia Rust z Pythonem/Node: katalog
//! ID 41 typów (w tym satelitarne i IoT), klient XCAP
//! (resource-lists/pres-rules, domyślnie wyłączony, ETag)
//! i telemetria z białą listą atrybutów.

use std::collections::BTreeMap;

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::network_id::{
    detect_satellite_network, is_primary_network_id,
    list_network_id_types, network_id_type, normalize_iot_id,
    normalize_network_id, normalize_satellite_id, ID_TYPE_CATALOG,
    IOT_DEFAULT_PORTS, IOT_ID_TYPES, SATELLITE_ID_TYPES,
};
use dyskretny_komunikator::telemetry::{
    configure_telemetry, env_flag, length_bucket, sanitize_attributes,
    Telemetry, TelemetryValue, KNOWN_EVENTS,
};
use dyskretny_komunikator::xcap::{
    build_pres_rules_xml, build_resource_lists_xml, parse_pres_rules_xml,
    parse_resource_lists_xml, pres_rule_allows, pres_rules_allow,
    pres_rules_from_address_book, resource_list_from_address_book,
    InMemoryXcapTransport, ResourceList, ResourceListEntry, XcapClient,
    XcapError,
};

const BASE: &str = "https://xcap.example.org/xcap-root";
const FRIEND_URI: &str = "sip:bakita@example.org";
const OTHER_URI: &str = "sip:ewa@example.org";
const STRANGER_URI: &str = "sip:obcy@example.org";

fn xcap_book() -> AddressBook {
    let mut book = AddressBook::new(
        User::new("armani", "Armani", Relation::SelfUser)
            .with_network_id("xcap:armani@example.org")
            .unwrap(),
    );
    book.add_user(
        User::new("bakita", "Bakita", Relation::Friend)
            .with_network_id("xcap:bakita@example.org")
            .unwrap(),
    )
    .unwrap();
    book.add_user(
        User::new("ewa", "Ewa", Relation::Acquaintance)
            .with_network_id("sip:ewa@example.org")
            .unwrap(),
    )
    .unwrap();
    let mut ola = User::new("ola", "Ola", Relation::Friend)
        .with_network_id("xcap:ola@example.org")
        .unwrap();
    ola.enabled = false;
    book.add_user(ola).unwrap();
    book.add_user(
        User::new("jan", "Jan", Relation::Friend)
            .with_network_id("pager:1234567")
            .unwrap(),
    )
    .unwrap();
    book.add_user(
        User::new("spam", "Spam", Relation::Blocked)
            .with_network_id("sip:spam@example.org")
            .unwrap(),
    )
    .unwrap();
    book
}

fn make_client() -> XcapClient<InMemoryXcapTransport> {
    XcapClient::new(
        Some(BASE),
        Some("armani@example.org"),
        InMemoryXcapTransport::new(),
    )
    .unwrap()
}

// ---------------------------------------------------------------------------
// Katalog ID: 41 typów, przykłady kanoniczne jak w Pythonie
// ---------------------------------------------------------------------------

#[test]
fn catalog_has_41_types_with_python_canonical_examples() {
    // (typ, przykład) dokładnie jak ID_TYPE_CATALOG
    // w communicator.py.
    let expected: &[(&str, &str)] = &[
        ("mac", "AA:BB:CC:DD:EE:FF"),
        ("ip", "192.168.1.50"),
        ("pager", "pager:1234567"),
        ("flex", "flex:1234567"),
        ("twotone", "twotone:871-1050"),
        ("aprs", "aprs:SP3ABC-9"),
        ("meshtastic", "meshtastic:!a1b2c3d4"),
        ("lora", "lora:0011223344556677"),
        ("bluetooth", "bluetooth:AA:BB:CC:DD:EE:FF"),
        ("zigbee", "zigbee:00124B0001ABCDEF"),
        ("thread", "thread:00124B0001ABCDEF"),
        ("nfc", "nfc:04A1B2C3D4E5F6"),
        ("rfid", "rfid:3014257BF7194E4000000001"),
        ("imsi", "imsi:260010123456789"),
        ("iccid", "iccid:8948001234567890120"),
        ("imei", "imei:356938035643809"),
        ("satphone", "satphone:+881612345678"),
        ("iridium", "iridium:+881612345678"),
        ("globalstar", "globalstar:+881812345678"),
        ("inmarsat", "inmarsat:+870123456789"),
        ("thuraya", "thuraya:+882161234567"),
        ("isn", "isn:123456789"),
        ("esn", "esn:A1B2C3D4"),
        ("meid", "meid:A1000012345678"),
        ("sip", "sip:armani@pbx.local"),
        ("xcap", "xcap:armani@example.org"),
        ("p25", "p25:1234567"),
        ("mdc1200", "mdc1200:1A2B"),
        ("fleetsync", "fleetsync:100-1234"),
        ("nxdn", "nxdn:1234"),
        ("dmr", "dmr:2601234"),
        ("mqtt", "mqtt:broker.local"),
        ("coap", "coap:czujnik.local"),
        ("rtsp", "rtsp:kamera.local/stream1"),
        ("onvif", "onvif:kamera.local"),
        ("modbus", "modbus:plc.local/1"),
        ("bacnet", "bacnet:sterownik.local/1234"),
        ("upnp", "upnp:router.local"),
        ("telnet", "telnet:urzadzenie.local"),
        ("phone", "phone:+48600100200"),
        ("msisdn", "msisdn:+48600100200"),
    ];
    assert_eq!(expected.len(), 41);
    assert_eq!(ID_TYPE_CATALOG.len(), 41);
    assert_eq!(list_network_id_types().len(), 41);
    for ((kind, description, example), (want_kind, want_example)) in
        ID_TYPE_CATALOG.iter().zip(expected.iter())
    {
        assert_eq!(kind, want_kind);
        assert_eq!(example, want_example, "typ {kind}");
        assert!(!description.is_empty(), "typ {kind}");
        // Przykład z katalogu jest już postacią kanoniczną.
        assert_eq!(
            normalize_network_id(example).unwrap(),
            *example,
            "typ {kind}"
        );
        assert_eq!(network_id_type(example).unwrap(), *kind);
        // Wszystko poza telefonem to podstawowe ID.
        assert_eq!(
            is_primary_network_id(example),
            *kind != "phone" && *kind != "msisdn",
            "typ {kind}"
        );
    }
    assert_eq!(SATELLITE_ID_TYPES.len(), 8);
    assert_eq!(IOT_ID_TYPES.len(), 8);
    assert_eq!(IOT_DEFAULT_PORTS.len(), 8);
}

// ---------------------------------------------------------------------------
// ID satelitarne
// ---------------------------------------------------------------------------

#[test]
fn satellite_id_valid_formats() {
    for (input, canonical) in [
        ("satphone:+881612345678", "satphone:+881612345678"),
        // satphone przyjmuje dowolną sieć satelitarną.
        ("satphone:+882161234567", "satphone:+882161234567"),
        ("satphone:+870123456789", "satphone:+870123456789"),
        ("iridium:+881612345678", "iridium:+881612345678"),
        ("iridium:+881712345678", "iridium:+881712345678"),
        // Bez '+' też działa, separatory są usuwane.
        ("iridium:881612345678", "iridium:+881612345678"),
        ("iridium:+8816 1234-5678", "iridium:+881612345678"),
        ("globalstar:+881812345678", "globalstar:+881812345678"),
        ("globalstar:+881912345678", "globalstar:+881912345678"),
        // Globalstar: 8-12 cyfr abonenta (E.164 ucina do 15).
        ("globalstar:+881812345678901", "globalstar:+881812345678901"),
        ("inmarsat:+870123456789", "inmarsat:+870123456789"),
        ("inmarsat:+870123456789012", "inmarsat:+870123456789012"),
        // Thuraya: prefiks 88216 + 7-9 cyfr abonenta.
        ("thuraya:+882161234567", "thuraya:+882161234567"),
        ("thuraya:+8821612345678", "thuraya:+8821612345678"),
        ("thuraya:+88216123456789", "thuraya:+88216123456789"),
        ("isn:123456789", "isn:123456789"),
        ("isn:+123456789012345", "isn:123456789012345"),
        ("esn:a1b2c3d4", "esn:A1B2C3D4"),
        ("esn:A1-B2-C3-D4", "esn:A1B2C3D4"),
        ("meid:a1000012345678", "meid:A1000012345678"),
    ] {
        assert_eq!(
            normalize_network_id(input).unwrap(),
            canonical,
            "wejście {input}"
        );
        assert!(is_primary_network_id(input), "wejście {input}");
    }
    assert_eq!(
        network_id_type("esn:a1b2c3d4").unwrap(),
        "esn"
    );
    assert_eq!(
        normalize_satellite_id("meid", "a1000012345678").unwrap(),
        "meid:A1000012345678"
    );
    // Wykrywanie sieci po prefiksie i długości.
    assert_eq!(
        detect_satellite_network("+881612345678"),
        Some("iridium")
    );
    assert_eq!(
        detect_satellite_network("+881912345678"),
        Some("globalstar")
    );
    assert_eq!(
        detect_satellite_network("+870123456789"),
        Some("inmarsat")
    );
    assert_eq!(
        detect_satellite_network("+882161234567"),
        Some("thuraya")
    );
    assert_eq!(detect_satellite_network("+48600100200"), None);
    assert_eq!(detect_satellite_network("+8816123"), None);
}

#[test]
fn bare_satellite_number_becomes_satphone() {
    // Goły numer satelitarny -> satphone: (podstawowe ID),
    // jak w Pythonie; zwykły numer dalej phone:.
    assert_eq!(
        normalize_network_id("+881612345678").unwrap(),
        "satphone:+881612345678"
    );
    assert_eq!(
        normalize_network_id("+882161234567").unwrap(),
        "satphone:+882161234567"
    );
    assert_eq!(
        normalize_network_id("+8816 1234-5678").unwrap(),
        "satphone:+881612345678"
    );
    assert_eq!(network_id_type("+881612345678").unwrap(), "satphone");
    assert!(is_primary_network_id("+881612345678"));
    assert_eq!(
        normalize_network_id("+48600100200").unwrap(),
        "phone:+48600100200"
    );
    assert!(!is_primary_network_id("+48600100200"));
}

#[test]
fn satellite_id_invalid_formats_rejected() {
    for input in [
        // Konkretna sieć odrzuca numer innej sieci.
        "iridium:+870123456789",
        "iridium:+881812345678",
        "globalstar:+881612345678",
        "inmarsat:+882161234567",
        "thuraya:+881612345678",
        // satphone nie przyjmuje zwykłego numeru.
        "satphone:+48600100200",
        // Zła długość numeru abonenta dla sieci.
        "iridium:+88161234567",
        "iridium:+8816123456789",
        "globalstar:+88181234567",
        "inmarsat:+87012345678",
        "thuraya:+88216123456",
        "thuraya:+882161234567890",
        "satphone:+88161234567",
        // ESN/MEID/ISN: zła długość albo znaki.
        "esn:A1B2C3",
        "esn:A1B2C3D4E5",
        "esn:XYZ12345",
        "meid:A10000123456",
        "meid:A10000123456789",
        "meid:ZZZZZZZZZZZZZZ",
        "isn:12345678",
        "isn:1234567890123456",
        "isn:12345abcd",
        "satphone:",
        "iridium:+0123456789",
        "esn:",
    ] {
        assert!(
            normalize_network_id(input).is_err(),
            "wejście {input}"
        );
        assert!(!is_primary_network_id(input), "wejście {input}");
    }
    assert!(normalize_satellite_id("nieznany", "123").is_err());
}

// ---------------------------------------------------------------------------
// ID IoT
// ---------------------------------------------------------------------------

#[test]
fn iot_id_valid_formats() {
    for (input, canonical) in [
        ("mqtt:broker.local", "mqtt:broker.local"),
        ("mqtt:Broker.Local", "mqtt:broker.local"),
        // Domyślny port pomijany, inny zostaje.
        ("mqtt:broker.local:1883", "mqtt:broker.local"),
        ("mqtt:broker.local:8883", "mqtt:broker.local:8883"),
        ("mqtt:broker.local:1883/klient", "mqtt:broker.local/klient"),
        ("coap:czujnik.local", "coap:czujnik.local"),
        ("coap:192.168.1.50", "coap:192.168.1.50"),
        ("coap:czujnik.local:5683/temp", "coap:czujnik.local/temp"),
        ("coap:czujnik.local:5684", "coap:czujnik.local:5684"),
        ("rtsp:kamera.local/stream1", "rtsp:kamera.local/stream1"),
        // Postać URL z // i wielkie litery hosta.
        ("rtsp://Kamera.Local/stream1", "rtsp:kamera.local/stream1"),
        ("rtsp:kamera.local:554/stream1", "rtsp:kamera.local/stream1"),
        ("rtsp:kamera.local:8554/Stream_1", "rtsp:kamera.local:8554/Stream_1"),
        ("onvif:kamera.local", "onvif:kamera.local"),
        ("onvif:kamera.local:80", "onvif:kamera.local"),
        ("onvif:kamera.local:8080/onvif", "onvif:kamera.local:8080/onvif"),
        ("modbus:plc.local/1", "modbus:plc.local/1"),
        ("modbus:plc.local/01", "modbus:plc.local/1"),
        ("modbus:plc.local/0", "modbus:plc.local/0"),
        ("modbus:plc.local/247", "modbus:plc.local/247"),
        ("modbus:plc.local:502/1", "modbus:plc.local/1"),
        ("modbus:plc.local:1502/1", "modbus:plc.local:1502/1"),
        ("modbus:plc.local", "modbus:plc.local"),
        ("bacnet:sterownik.local/1234", "bacnet:sterownik.local/1234"),
        ("bacnet:sterownik.local/0", "bacnet:sterownik.local/0"),
        (
            "bacnet:sterownik.local/4194303",
            "bacnet:sterownik.local/4194303",
        ),
        (
            "bacnet:sterownik.local:47808/1234",
            "bacnet:sterownik.local/1234",
        ),
        ("upnp:router.local", "upnp:router.local"),
        ("upnp:router.local:1900", "upnp:router.local"),
        ("upnp:router.local:5000/opis.xml", "upnp:router.local:5000/opis.xml"),
        ("telnet:urzadzenie.local", "telnet:urzadzenie.local"),
        ("telnet:192.168.1.1:2323", "telnet:192.168.1.1:2323"),
        ("telnet:192.168.1.1:23", "telnet:192.168.1.1"),
        // IPv6 w nawiasach z portem i gołe IPv6 bez portu.
        ("mqtt:[::1]:1883", "mqtt:::1"),
        ("mqtt:[2001:DB8::1]:8883", "mqtt:2001:db8::1:8883"),
        ("mqtt:::1", "mqtt:::1"),
        ("coap:2001:db8::1", "coap:2001:db8::1"),
        // IPv6 ze strefą i mapowany z IPv4: postać jak
        // ipaddress w Pythonie.
        ("mqtt:[fe80::1%eth0]:5683", "mqtt:fe80::1%eth0:5683"),
        ("mqtt:[::ffff:192.168.1.1]:1883", "mqtt:::ffff:c0a8:101"),
        // Pusta ścieżka po / i pusty port po : jak w Pythonie.
        ("mqtt:broker.local/", "mqtt:broker.local"),
        ("mqtt:broker.local:", "mqtt:broker.local"),
        ("mqtt:broker.local:01883", "mqtt:broker.local"),
    ] {
        assert_eq!(
            normalize_network_id(input).unwrap(),
            canonical,
            "wejście {input}"
        );
        assert!(is_primary_network_id(input), "wejście {input}");
        assert!(canonical.len() <= 45, "wejście {input}");
    }
    // Domyślny port każdego typu jest pomijany.
    for (kind, port) in IOT_DEFAULT_PORTS {
        let input = format!("{kind}:host.local:{port}");
        assert_eq!(
            normalize_network_id(&input).unwrap(),
            format!("{kind}:host.local"),
            "typ {kind}"
        );
    }
    assert_eq!(
        normalize_iot_id("rtsp", "//kamera.local/stream1").unwrap(),
        "rtsp:kamera.local/stream1"
    );
}

#[test]
fn iot_id_invalid_formats_rejected() {
    for input in [
        "mqtt:",
        "mqtt:zla nazwa.local",
        // Poświadczenia w ID są zabronione.
        "mqtt:uzytkownik:haslo@broker.local",
        "rtsp:admin:haslo@kamera.local/stream1",
        "mqtt:broker.local:0",
        "mqtt:broker.local:65536",
        "mqtt:broker.local:70000",
        "mqtt:broker.local:abc",
        "mqtt:broker.local:99999999999999999999",
        "modbus:plc.local/248",
        "modbus:plc.local/-1",
        "modbus:plc.local/abc",
        "modbus:plc.local/1/2",
        "bacnet:sterownik.local/4194304",
        "bacnet:sterownik.local/abc",
        "coap:-zla-.local",
        "coap:zla-.local",
        "coap:-zla.local",
        "coap:zla..local",
        "coap:zla_host.local",
        "coap:.local",
        "onvif:kamera.local/zla sciezka",
        "rtsp:kamera.local/stream?token=1",
        "rtsp:kamera.local//stream1",
        "rtsp:kamera.local/stream1/",
        "mqtt:żaba.local",
        "rtsp:kamera.local/ścieżka",
        "mqtt://",
        "mqtt:/sciezka",
    ] {
        assert!(
            normalize_network_id(input).is_err(),
            "wejście {input}"
        );
        assert!(!is_primary_network_id(input), "wejście {input}");
    }
    // Za długie na 45 znaków nagłówka.
    let too_long = format!("mqtt:{}.local", "a".repeat(40));
    assert!(normalize_network_id(&too_long).is_err());
    assert!(normalize_iot_id("nieznany", "host.local").is_err());
}

#[test]
fn satellite_and_iot_ids_are_primary_in_address_book() {
    let mut book = AddressBook::new(User::new(
        "armani",
        "Armani",
        Relation::SelfUser,
    ));
    book.add_user(
        User::new("bakita", "Bakita", Relation::Friend)
            .with_network_id("satphone:+881612345678")
            .unwrap(),
    )
    .unwrap();
    book.add_user(
        User::new("kamera", "Kamera", Relation::Friend)
            .with_network_id("rtsp:kamera.local/stream1")
            .unwrap(),
    )
    .unwrap();
    assert!(book.can_connect("satphone:+881612345678"));
    assert!(book.can_connect("+881612345678"));
    assert!(book.can_connect("rtsp://kamera.local/stream1"));
    // Sam adres obcego nie łączy: friend+enabled nadal rządzi.
    assert!(!book.can_connect("satphone:+881712345678"));
    assert!(!book.can_connect("mqtt:obcy.local"));
}

// ---------------------------------------------------------------------------
// XCAP: domyślnie wyłączony
// ---------------------------------------------------------------------------

#[test]
fn xcap_disabled_without_config_zero_transport_calls() {
    for (server_url, user) in [
        (None, None),
        (Some(BASE), None),
        (None, Some("armani@example.org")),
        (Some(""), Some("armani@example.org")),
        (Some(BASE), Some("  ")),
    ] {
        let mut client = XcapClient::new(
            server_url,
            user,
            InMemoryXcapTransport::new(),
        )
        .unwrap();
        assert!(!client.enabled());
        assert_eq!(
            client.get_resource_lists(),
            Err(XcapError::Disabled)
        );
        assert_eq!(
            client.put_resource_lists(&[]),
            Err(XcapError::Disabled)
        );
        assert_eq!(client.get_pres_rules(), Err(XcapError::Disabled));
        assert_eq!(
            client.put_pres_rules(&[FRIEND_URI.to_string()], &[]),
            Err(XcapError::Disabled)
        );
        assert_eq!(
            client.check_pres_rule(FRIEND_URI),
            Err(XcapError::Disabled)
        );
        assert!(client.transport().calls.is_empty());
    }
    let mut client =
        XcapClient::disabled(InMemoryXcapTransport::new());
    assert!(!client.enabled());
    assert_eq!(client.get_resource_lists(), Err(XcapError::Disabled));
    assert!(client.into_transport().calls.is_empty());
}

#[test]
fn xcap_invalid_config_rejected_when_complete() {
    assert!(matches!(
        XcapClient::new(
            Some("ftp://xcap.example.org"),
            Some("armani@example.org"),
            InMemoryXcapTransport::new(),
        ),
        Err(XcapError::InvalidConfig(_))
    ));
    assert!(matches!(
        XcapClient::new(
            Some(BASE),
            Some("armani"),
            InMemoryXcapTransport::new(),
        ),
        Err(XcapError::InvalidConfig(_))
    ));
    // Użytkownik z prefiksem xcap:/sip:, domena małymi.
    let client = XcapClient::new(
        Some("https://xcap.example.org/xcap-root/"),
        Some("xcap:Armani@Example.ORG"),
        InMemoryXcapTransport::new(),
    )
    .unwrap();
    assert!(client.enabled());
    assert_eq!(client.user(), Some("Armani@example.org"));
    assert_eq!(
        client.user_id().as_deref(),
        Some("xcap:Armani@example.org")
    );
    assert_eq!(
        client.document_url("resource-lists").unwrap(),
        format!("{BASE}/resource-lists/users/Armani@example.org/index")
    );
}

// ---------------------------------------------------------------------------
// XCAP: resource-lists
// ---------------------------------------------------------------------------

#[test]
fn xcap_resource_lists_xml_round_trip_with_escaping() {
    let lists = vec![
        ResourceList::new(
            "friends",
            vec![
                ResourceListEntry::new(
                    FRIEND_URI,
                    "Bakita <&> \"Test\"",
                ),
                ResourceListEntry::new(OTHER_URI, "Ewa Żółta"),
                ResourceListEntry::new(STRANGER_URI, ""),
            ],
        ),
        ResourceList::new("pusta", Vec::new()),
    ];
    let xml = build_resource_lists_xml(&lists);
    assert!(xml.contains("&lt;&amp;&gt;"), "{xml}");
    assert!(!xml.contains("<&>"), "{xml}");
    assert_eq!(parse_resource_lists_xml(&xml).unwrap(), lists);
}

#[test]
fn xcap_resource_lists_parse_server_variants() {
    // Prefiksy przestrzeni nazw, pojedyncze cudzysłowy, encje
    // numeryczne, wpis samozamykający, wpis bez uri pomijany.
    let xml = r#"<?xml version="1.0" encoding="UTF-8"?>
<rl:resource-lists xmlns:rl="urn:ietf:params:xml:ns:resource-lists">
  <rl:list name='friends'>
    <rl:entry uri='sip:bakita@example.org'><rl:display-name>Bakita &#38; Co</rl:display-name></rl:entry>
    <rl:entry uri="sip:ewa@example.org"/>
    <rl:entry><rl:display-name>Bez URI</rl:display-name></rl:entry>
  </rl:list>
</rl:resource-lists>"#;
    let lists = parse_resource_lists_xml(xml).unwrap();
    assert_eq!(
        lists,
        vec![ResourceList::new(
            "friends",
            vec![
                ResourceListEntry::new(FRIEND_URI, "Bakita & Co"),
                ResourceListEntry::new(OTHER_URI, ""),
            ],
        )]
    );
    assert!(matches!(
        parse_resource_lists_xml("<ruleset/>"),
        Err(XcapError::Xml(_))
    ));
    assert!(matches!(
        parse_resource_lists_xml("to nie jest xml"),
        Err(XcapError::Xml(_))
    ));
    assert!(matches!(
        parse_resource_lists_xml(
            "<resource-lists><list></resource-lists>"
        ),
        Err(XcapError::Xml(_))
    ));
}

#[test]
fn xcap_parses_python_and_node_style_documents() {
    // Dokument w stylu ElementTree z xcap.py.
    let python_xml = "<?xml version='1.0' encoding='utf-8'?>\n\
        <resource-lists \
        xmlns=\"urn:ietf:params:xml:ns:resource-lists\">\
        <list name=\"friends\">\
        <entry uri=\"sip:bakita@example.org\">\
        <display-name>Bakita</display-name></entry>\
        <entry uri=\"sip:ewa@example.org\" /></list>\
        </resource-lists>";
    let lists = parse_resource_lists_xml(python_xml).unwrap();
    assert_eq!(lists[0].entries.len(), 2);
    assert_eq!(lists[0].entries[0].display_name, "Bakita");

    // Dokument w stylu node/src/xcap.js (prefiksy cr:/pr:).
    let node_xml = r#"<?xml version="1.0" encoding="UTF-8"?>
<cr:ruleset xmlns:cr="urn:ietf:params:xml:ns:common-policy" xmlns:pr="urn:ietf:params:xml:ns:pres-rules">
  <cr:rule id="allow-bakita">
    <cr:conditions>
      <cr:identity>
        <cr:one id="sip:bakita@example.org"/>
      </cr:identity>
    </cr:conditions>
    <cr:actions>
      <pr:sub-handling>allow</pr:sub-handling>
    </cr:actions>
    <cr:transformations/>
  </cr:rule>
</cr:ruleset>"#;
    let rules = parse_pres_rules_xml(node_xml).unwrap();
    assert!(pres_rule_allows(&rules, FRIEND_URI));
    assert!(!pres_rule_allows(&rules, STRANGER_URI));
}

#[test]
fn xcap_put_and_get_resource_lists_via_memory_transport() {
    let mut client = make_client();
    assert_eq!(client.get_resource_lists().unwrap(), None);
    let lists = vec![ResourceList::new(
        "friends",
        vec![ResourceListEntry::new(FRIEND_URI, "Bakita")],
    )];
    let etag = client.put_resource_lists(&lists).unwrap();
    assert!(etag.is_some());
    assert_eq!(
        client.get_resource_lists().unwrap(),
        Some(lists)
    );
    let methods: Vec<&str> = client
        .transport()
        .calls
        .iter()
        .map(|call| call.method.as_str())
        .collect();
    assert_eq!(methods, ["GET", "PUT", "GET"]);
    let put = &client.transport().calls[1];
    assert_eq!(
        put.header("Content-Type"),
        Some("application/resource-lists+xml")
    );
}

// ---------------------------------------------------------------------------
// XCAP: pres-rules
// ---------------------------------------------------------------------------

#[test]
fn xcap_pres_rules_round_trip_allow_friend_block_stranger() {
    let xml = build_pres_rules_xml(
        &[FRIEND_URI.to_string()],
        &[OTHER_URI.to_string()],
    );
    let rules = parse_pres_rules_xml(&xml).unwrap();
    let expected: BTreeMap<String, String> = [
        (FRIEND_URI.to_string(), "allow".to_string()),
        (OTHER_URI.to_string(), "block".to_string()),
    ]
    .into_iter()
    .collect();
    assert_eq!(rules, expected);
    assert!(pres_rule_allows(&rules, FRIEND_URI));
    assert!(!pres_rule_allows(&rules, OTHER_URI));
    // Obcy bez reguły zawsze dostaje odmowę.
    assert!(!pres_rule_allows(&rules, STRANGER_URI));
    // Block wygrywa z allow dla tego samego URI.
    let conflict = build_pres_rules_xml(
        &[FRIEND_URI.to_string()],
        &[FRIEND_URI.to_string()],
    );
    let rules = parse_pres_rules_xml(&conflict).unwrap();
    assert!(!pres_rule_allows(&rules, FRIEND_URI));
    assert!(matches!(
        parse_pres_rules_xml("<resource-lists/>"),
        Err(XcapError::Xml(_))
    ));
}

#[test]
fn xcap_pres_rules_put_get_and_check_via_client() {
    let mut client = make_client();
    // Brak dokumentu = odmowa, też dla znajomego.
    assert!(!client.check_pres_rule(FRIEND_URI).unwrap());
    client
        .put_pres_rules(
            &[FRIEND_URI.to_string()],
            &[OTHER_URI.to_string()],
        )
        .unwrap();
    let rules = client.get_pres_rules().unwrap().unwrap();
    assert!(pres_rule_allows(&rules, FRIEND_URI));
    assert!(client.check_pres_rule(FRIEND_URI).unwrap());
    assert!(!client.check_pres_rule(OTHER_URI).unwrap());
    assert!(!client.check_pres_rule(STRANGER_URI).unwrap());
}

#[test]
fn xcap_pres_rules_from_book_friend_enabled_only() {
    let book = xcap_book();
    let (allow, block) = pres_rules_from_address_book(&book);
    // Tylko friend+enabled z adresem sip/xcap; jan (pager)
    // nie ma reprezentacji SIP i jest pomijany.
    assert_eq!(allow, [FRIEND_URI]);
    assert_eq!(
        block,
        [
            OTHER_URI,
            "sip:ola@example.org",
            "sip:spam@example.org"
        ]
    );
    let list = resource_list_from_address_book(&book);
    assert_eq!(list.name, "friends");
    let uris: Vec<&str> =
        list.entries.iter().map(|e| e.uri.as_str()).collect();
    assert_eq!(
        uris,
        [
            FRIEND_URI,
            OTHER_URI,
            "sip:ola@example.org",
            "sip:spam@example.org"
        ]
    );
    assert_eq!(list.entries[0].display_name, "Bakita");

    let mut client = make_client();
    client.put_pres_rules_from_address_book(&book).unwrap();
    assert!(client
        .check_pres_rule_with_book(FRIEND_URI, &book)
        .unwrap());
    assert!(!client
        .check_pres_rule_with_book(OTHER_URI, &book)
        .unwrap());
    assert!(!client
        .check_pres_rule_with_book(STRANGER_URI, &book)
        .unwrap());
}

#[test]
fn xcap_server_allow_for_stranger_does_not_bypass_book() {
    let book = xcap_book();
    let mut client = make_client();
    // Serwer ma allow dla wszystkich, też obcego, kontaktu
    // i wyłączonego znajomego.
    client
        .put_pres_rules(
            &[
                FRIEND_URI.to_string(),
                OTHER_URI.to_string(),
                "sip:ola@example.org".to_string(),
                STRANGER_URI.to_string(),
            ],
            &[],
        )
        .unwrap();
    // Samo sprawdzenie serwerowe widzi allow obcego...
    assert!(client.check_pres_rule(STRANGER_URI).unwrap());
    // ...ale z książką obcy, kontakt i wyłączony dostają
    // odmowę, a aktywny znajomy przechodzi.
    assert!(!client
        .check_pres_rule_with_book(STRANGER_URI, &book)
        .unwrap());
    assert!(!client
        .check_pres_rule_with_book(OTHER_URI, &book)
        .unwrap());
    assert!(!client
        .check_pres_rule_with_book("sip:ola@example.org", &book)
        .unwrap());
    assert!(client
        .check_pres_rule_with_book(FRIEND_URI, &book)
        .unwrap());
    // Tożsamość bez prefiksu i z domeną wielkimi literami
    // też jest rozpoznawana jako ten sam znajomy.
    assert!(client
        .check_pres_rule_with_book("bakita@EXAMPLE.org", &book)
        .unwrap());
    assert!(client
        .check_pres_rule_with_book("xcap:bakita@example.org", &book)
        .unwrap());

    // Ta sama reguła wprost na mapie reguł.
    let rules = client.get_pres_rules().unwrap().unwrap();
    assert!(pres_rules_allow(&rules, STRANGER_URI, None));
    assert!(!pres_rules_allow(&rules, STRANGER_URI, Some(&book)));
    assert!(pres_rules_allow(&rules, FRIEND_URI, Some(&book)));
}

// ---------------------------------------------------------------------------
// XCAP: ETag / If-Match
// ---------------------------------------------------------------------------

#[test]
fn xcap_etag_if_match_sent_and_conflict_412() {
    let mut client = make_client();
    let lists = vec![ResourceList::new(
        "friends",
        vec![ResourceListEntry::new(FRIEND_URI, "Bakita")],
    )];
    client.put_resource_lists(&lists).unwrap();
    client.get_resource_lists().unwrap();
    // Ktoś inny zmienia dokument na serwerze: symulacja
    // bezpośrednim zapisem z nowym ETag w transporcie
    // pamięciowym naszego klienta.
    let url = client.document_url("resource-lists").unwrap();
    let changed = build_resource_lists_xml(&[ResourceList::new(
        "inne",
        Vec::new(),
    )]);
    client
        .transport_mut()
        .documents
        .insert(url.clone(), (changed.into_bytes(), "\"999\"".into()));
    // Nasz PUT ze starym ETag: 412, bez nadpisania.
    assert_eq!(
        client.put_resource_lists(&lists),
        Err(XcapError::Conflict("resource-lists".to_string()))
    );
    let after = client.get_resource_lists().unwrap().unwrap();
    assert_eq!(after[0].name, "inne");
    // If-Match faktycznie poszedł w wywołaniu PUT.
    let put_calls: Vec<_> = client
        .transport()
        .calls
        .iter()
        .filter(|call| call.method == "PUT")
        .collect();
    assert_eq!(put_calls.len(), 2);
    assert!(put_calls[0].header("If-Match").is_none());
    assert!(put_calls[1].header("If-Match").is_some());
}

#[test]
fn xcap_fresh_put_after_get_works() {
    let mut client = make_client();
    client
        .put_resource_lists(&[ResourceList::new("a", Vec::new())])
        .unwrap();
    client.get_resource_lists().unwrap();
    client
        .put_resource_lists(&[ResourceList::new("b", Vec::new())])
        .unwrap();
    let lists = client.get_resource_lists().unwrap().unwrap();
    assert_eq!(lists[0].name, "b");
}

// ---------------------------------------------------------------------------
// Telemetria
// ---------------------------------------------------------------------------

#[test]
fn telemetry_disabled_by_default_and_env_flag() {
    for mut telemetry in [
        Telemetry::default(),
        Telemetry::new(false),
        Telemetry::disabled(),
        configure_telemetry(Some(false)),
    ] {
        assert!(!telemetry.is_enabled());
        assert!(!telemetry.active());
        assert!(!telemetry.record("call.initiate", "ok", &[]));
        let value = telemetry.span("voice.synthesis", "ok", &[], |_| 42);
        assert_eq!(value, 42);
        assert!(telemetry.records().is_empty());
    }
    // Włączanie opcją i zmienną COMMUNICATOR_TELEMETRY=1.
    assert!(configure_telemetry(Some(true)).is_enabled());
    for (value, expected) in [
        (Some("1"), true),
        (Some("true"), true),
        (Some("YES"), true),
        (Some(" on "), true),
        (Some("0"), false),
        (Some(""), false),
        (Some("cokolwiek"), false),
        (None, false),
    ] {
        assert_eq!(env_flag(value), expected, "wartość {value:?}");
    }
}

#[test]
fn telemetry_whitelist_rejects_content_names_ips_and_ids() {
    let clean = sanitize_attributes(&[
        ("outcome", TelemetryValue::from("ok")),
        ("channel", TelemetryValue::from("v2k")),
        ("mode", TelemetryValue::from("cloned_voice")),
        ("source", TelemetryValue::from("typed")),
        ("direction", TelemetryValue::from("out")),
        ("length_bucket", TelemetryValue::from("11-50")),
        ("queue_size", TelemetryValue::from(3i64)),
        ("duration_ms", TelemetryValue::from(12.5f64)),
        ("count", TelemetryValue::from(2usize)),
        ("frame_count", TelemetryValue::from(50i32)),
        // Wszystko poniżej ma zostać odrzucone.
        ("thought", TelemetryValue::from("treść myśli")),
        ("message", TelemetryValue::from("treść wiadomości")),
        ("contact", TelemetryValue::from("Bakita")),
        ("name", TelemetryValue::from("Bakita")),
        ("ip", TelemetryValue::from("192.168.1.50")),
        ("network_id", TelemetryValue::from("AA:BB:CC:DD:EE:FF")),
        ("device_id", TelemetryValue::from("esn:A1B2C3D4")),
        ("phone", TelemetryValue::from("+48600100200")),
        ("outcome2", TelemetryValue::from("ok")),
    ]);
    let keys: Vec<&str> = clean.keys().map(String::as_str).collect();
    assert_eq!(
        keys,
        [
            "channel",
            "count",
            "direction",
            "duration_ms",
            "frame_count",
            "length_bucket",
            "mode",
            "outcome",
            "queue_size",
            "source"
        ]
    );

    // Wartości spoza zamkniętych zbiorów i złe typy odpadają.
    let clean = sanitize_attributes(&[
        ("outcome", TelemetryValue::from("cokolwiek")),
        ("channel", TelemetryValue::from("glosnik")),
        ("mode", TelemetryValue::from("inny")),
        ("length_bucket", TelemetryValue::from("dokladnie-37")),
        ("queue_size", TelemetryValue::from("trzy")),
        ("count", TelemetryValue::from(true)),
        ("duration_ms", TelemetryValue::from(f64::NAN)),
        ("frame_count", TelemetryValue::from(f64::INFINITY)),
        ("direction", TelemetryValue::from(1i64)),
    ]);
    assert!(clean.is_empty(), "{clean:?}");
}

#[test]
fn telemetry_record_known_events_only_and_length_buckets() {
    let mut telemetry = Telemetry::new(true);
    assert!(telemetry.record(
        "thought.queued",
        "queued",
        &[
            ("source", TelemetryValue::from("typed")),
            (
                "length_bucket",
                TelemetryValue::from(length_bucket(37))
            ),
            ("queue_size", TelemetryValue::from(1i64)),
            ("thought", TelemetryValue::from("sekretna treść")),
            ("contact", TelemetryValue::from("Bakita")),
        ],
    ));
    // Zdarzenie spoza zamkniętej listy jest odrzucane.
    assert!(!telemetry.record("thought.content", "ok", &[]));
    assert!(!telemetry.record("cokolwiek", "ok", &[]));
    // Zły outcome odpada, ale zdarzenie się zapisuje.
    assert!(telemetry.record("call.end", "nieznany-wynik", &[]));

    let records = telemetry.take_records();
    assert_eq!(records.len(), 2);
    assert_eq!(records[0].name, "thought.queued");
    assert_eq!(records[0].duration_ms, None);
    assert_eq!(
        records[0].attributes.get("outcome"),
        Some(&TelemetryValue::from("queued"))
    );
    assert_eq!(
        records[0].attributes.get("length_bucket"),
        Some(&TelemetryValue::from("11-50"))
    );
    assert!(!records[0].attributes.contains_key("thought"));
    assert!(!records[0].attributes.contains_key("contact"));
    assert_eq!(records[1].name, "call.end");
    assert!(!records[1].attributes.contains_key("outcome"));
    // take_records czyści sink.
    assert!(telemetry.records().is_empty());

    for (length, bucket) in [
        (0, "0"),
        (1, "1-10"),
        (10, "1-10"),
        (11, "11-50"),
        (50, "11-50"),
        (51, "51-200"),
        (200, "51-200"),
        (201, "201-1000"),
        (1000, "201-1000"),
        (1001, "1000+"),
    ] {
        assert_eq!(length_bucket(length), bucket, "długość {length}");
    }
    // Zamknięta lista zdarzeń jak w telemetry.py.
    assert_eq!(KNOWN_EVENTS.len(), 18);
    for event in [
        "call.initiate",
        "thought.delivered",
        "voice.synthesis",
        "message.text",
    ] {
        assert!(KNOWN_EVENTS.contains(&event), "zdarzenie {event}");
    }
}

#[test]
fn telemetry_span_records_duration_and_sanitizes() {
    let mut telemetry = Telemetry::new(true);
    let value = telemetry.span(
        "voice.synthesis",
        "ok",
        &[("mode", TelemetryValue::from("piper_cloned_voice"))],
        |attrs| {
            attrs.insert(
                "outcome".to_string(),
                TelemetryValue::from("error"),
            );
            // Treść dopisana w środku spanu też nie przejdzie.
            attrs.insert(
                "thought".to_string(),
                TelemetryValue::from("sekretna treść"),
            );
            attrs.insert(
                "channel".to_string(),
                TelemetryValue::from("headphones"),
            );
            7
        },
    );
    assert_eq!(value, 7);
    let records = telemetry.records();
    assert_eq!(records.len(), 1);
    assert_eq!(records[0].name, "voice.synthesis");
    assert!(records[0].duration_ms.is_some_and(|ms| ms >= 0.0));
    assert_eq!(
        records[0].attributes.get("outcome"),
        Some(&TelemetryValue::from("error"))
    );
    assert_eq!(
        records[0].attributes.get("mode"),
        Some(&TelemetryValue::from("piper_cloned_voice"))
    );
    assert!(!records[0].attributes.contains_key("thought"));
}
