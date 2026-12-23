//! Kluczowe testy portu Rust: odpowiedniki testów Pythona
//! (obcy odrzucony, brak audio przed akceptacją, myśl po
//! akceptacji, kanał V2K wyłączony przez odbiorcę, pusty tekst).

use std::cell::RefCell;
use std::rc::Rc;

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::commands::{parse_command, Command};
use dyskretny_komunikator::network_id::{
    is_primary_network_id, list_network_id_types, network_id_type,
    normalize_network_id, normalize_phone_number, ID_TYPE_CATALOG,
};
use dyskretny_komunikator::session::Session;
use dyskretny_komunikator::thought::{
    validate_thought_text, ThoughtQueue, TypedThoughtSource, ThoughtSource,
};
use dyskretny_komunikator::transport::{ControlMessage, InMemoryTransport};
use dyskretny_komunikator::voice::{
    NoSynthesizer, SenderVoiceProfile, VoiceSynthesizer,
};
use dyskretny_komunikator::voice_delivery::{
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
};

fn book() -> AddressBook {
    let mut book = AddressBook::new(User::new(
        "armani",
        "Armani",
        Relation::SelfUser,
    ));
    book.add_user(User::new("bakita", "Bakita", Relation::Friend))
        .unwrap();
    book.add_user(User::new("ewa", "Ewa", Relation::Acquaintance))
        .unwrap();
    let mut blocked = User::new("spam", "Spam", Relation::Blocked);
    blocked.enabled = true;
    book.add_user(blocked).unwrap();
    book
}

fn router() -> VoiceDeliveryRouter {
    VoiceDeliveryRouter::new(
        HeadphoneChannel::new(None),
        V2KChannel::new(None),
        "headphones",
    )
    .unwrap()
}

struct FakeSynthesizer {
    calls: Vec<String>,
}

impl VoiceSynthesizer for FakeSynthesizer {
    fn available(&self) -> bool {
        true
    }
    fn synthesize_pcm16(
        &mut self,
        text: &str,
        _profile: &SenderVoiceProfile,
    ) -> Option<Vec<u8>> {
        self.calls.push(text.to_string());
        Some(vec![0u8; 640])
    }
}

#[test]
fn stranger_cannot_connect_or_message() {
    let book = book();
    assert!(book.can_connect("bakita"));
    assert!(!book.can_connect("ewa"));
    assert!(!book.can_connect("spam"));
    assert!(!book.can_connect("nieznajomy"));
    assert!(Session::new(
        book.clone(),
        "ewa",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .is_err());
    assert!(Session::new(
        book,
        "nieznajomy",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .is_err());
}

#[test]
fn no_audio_before_acceptance_thought_queues_then_speaks() {
    let mut session = Session::new(
        book(),
        "bakita",
        InMemoryTransport::new(),
        FakeSynthesizer { calls: Vec::new() },
        router(),
    )
    .unwrap();
    session.voice_profile =
        Some(SenderVoiceProfile::new("armani", "Armani"));

    let delivery = session.send_thought("cześć, tu Armani").unwrap();
    assert_eq!(delivery.status, "queued");
    assert!(!session.audio_allowed());
    // Przed akceptacją: tylko invite, żadnej wiadomości ani audio.
    assert_eq!(session.transport.control.len(), 1);
    assert!(matches!(
        session.transport.control[0],
        ControlMessage::Invite { .. }
    ));
    assert!(session.transport.audio_frames.is_empty());
    assert!(session.synthesizer.calls.is_empty());

    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));
    assert!(session.audio_allowed());
    assert_eq!(session.synthesizer.calls, vec!["cześć, tu Armani"]);
    assert_eq!(session.transport.audio_frames.len(), 1);
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::Message { voice: true, .. }
    )));
}

#[test]
fn thought_fallback_to_text_without_voice_profile() {
    let mut session = Session::new(
        book(),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    session.send_thought("myśl bez profilu").unwrap();
    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));
    assert!(session.transport.audio_frames.is_empty());
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::Message { voice: false, text, .. }
            if text == "myśl bez profilu"
    )));
}

#[test]
fn empty_and_long_thought_rejected() {
    assert!(validate_thought_text("   ").is_err());
    assert!(validate_thought_text(&"x".repeat(1001)).is_err());
    let mut source = TypedThoughtSource::new();
    assert!(source.submit("").is_err());
    source.submit("myśl").unwrap();
    assert_eq!(source.poll().as_deref(), Some("myśl"));
}

#[test]
fn thought_queue_limit_and_timeout() {
    let mut queue = ThoughtQueue::with_limits(1, 10.0);
    let mut deliver = |_text: &str| "text";
    queue
        .submit("jedna", "bakita", true, false, 100.0, &mut deliver)
        .unwrap();
    assert!(queue
        .submit("druga", "bakita", true, false, 100.0, &mut deliver)
        .is_err());
    assert!(queue
        .submit("halo", "ewa", false, true, 100.0, &mut deliver)
        .is_err());
    let expired = queue.flush(true, 111.0, &mut deliver);
    assert_eq!(expired[0].status, "expired");
    assert_eq!(queue.pending(), 0);
}

#[test]
fn v2k_channel_mute_blocks_and_fallback_without_backend() {
    let heard = Rc::new(RefCell::new(Vec::new()));
    let heard_sink = heard.clone();
    let mut router = VoiceDeliveryRouter::new(
        HeadphoneChannel::new(Some(Box::new(move |pcm: &[u8]| {
            heard_sink.borrow_mut().push(pcm.to_vec());
        }))),
        V2KChannel::new(None),
        "v2k",
    )
    .unwrap();
    // Bez backendu V2K: fallback na słuchawki.
    let result = router.deliver_pcm(b"glos", "bakita", true, true);
    assert_eq!(result.status, "fallback");
    assert_eq!(result.channel, "headphones");
    assert_eq!(heard.borrow().len(), 1);
    // Przed akceptacją i dla obcego: blokada.
    assert_eq!(
        router.deliver_pcm(b"x", "bakita", true, false).status,
        "blocked"
    );
    assert_eq!(
        router.deliver_pcm(b"x", "ewa", false, true).status,
        "blocked"
    );
    // Odbiorca wyłącza kanał: blokada bez fallbacku.
    router.set_enabled("v2k", false).unwrap();
    let blocked = router.deliver_pcm(b"glos2", "bakita", true, true);
    assert_eq!(blocked.status, "blocked");
    assert_eq!(heard.borrow().len(), 1);
}

#[test]
fn v2k_with_fake_backend_delivers() {
    let received = Rc::new(RefCell::new(Vec::new()));
    let backend_sink = received.clone();
    let mut router = VoiceDeliveryRouter::new(
        HeadphoneChannel::new(None),
        V2KChannel::new(Some(Box::new(move |pcm: &[u8]| {
            backend_sink.borrow_mut().push(pcm.to_vec());
            Ok(())
        }))),
        "v2k",
    )
    .unwrap();
    let result = router.deliver_pcm(b"glos", "bakita", true, true);
    assert_eq!((result.status, result.channel), ("delivered", "v2k"));
    assert_eq!(received.borrow().len(), 1);
}

#[test]
fn text_message_only_to_friend_without_call() {
    let mut session = Session::new(
        book(),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    let message = session.send_text_message("cześć").unwrap();
    assert_eq!(message.to, "bakita");
    assert!(!session.audio_allowed());
    assert!(session.send_text_message("   ").is_err());
    assert!(session.send_text_message(&"x".repeat(1001)).is_err());
}

#[test]
fn commands_parse_like_python() {
    assert_eq!(parse_command("ksiazka"), Command::Book);
    assert_eq!(
        parse_command("zadzwon do bakita"),
        Command::Call {
            target_id: "bakita".to_string()
        }
    );
    assert_eq!(parse_command("rozlacz"), Command::End);
    assert_eq!(
        parse_command("mysl cześć"),
        Command::Thought {
            text: "cześć".to_string()
        }
    );
    assert_eq!(
        parse_command("wiadomosc cześć"),
        Command::Text {
            text: "cześć".to_string()
        }
    );
    assert_eq!(
        parse_command("kanal v2k"),
        Command::VoiceChannel {
            argument: "v2k".to_string()
        }
    );
}

// --- Reguła ID (2026-12-23): podstawowe ID to adres sieciowy,
// telefon to tylko opcjonalne ID alternatywne. ---

#[test]
fn network_id_normalization_and_types() {
    assert_eq!(
        normalize_network_id("aa-bb-cc-dd-ee-ff").unwrap(),
        "AA:BB:CC:DD:EE:FF"
    );
    assert_eq!(
        normalize_network_id("mac:aa:bb:cc:dd:ee:ff").unwrap(),
        "AA:BB:CC:DD:EE:FF"
    );
    assert_eq!(
        normalize_network_id("192.168.1.50").unwrap(),
        "192.168.1.50"
    );
    assert_eq!(
        normalize_network_id("ip:2001:0db8:0000:0000:0000:0000:0000:0001")
            .unwrap(),
        "2001:db8::1"
    );
    assert_eq!(
        normalize_network_id("imsi:260010123456789").unwrap(),
        "imsi:260010123456789"
    );
    assert_eq!(
        normalize_network_id("iccid:8948001234567890120").unwrap(),
        "iccid:8948001234567890120"
    );
    assert_eq!(
        normalize_network_id("imei:356938035643809").unwrap(),
        "imei:356938035643809"
    );
    // Zła cyfra kontrolna Luhn i gołe cyfry bez typu: odrzucone.
    assert!(normalize_network_id("imei:356938035643800").is_err());
    assert!(normalize_network_id("iccid:8948001234567890123").is_err());
    assert!(normalize_network_id("260010123456789").is_err());
    assert!(normalize_network_id("192.168.1.999").is_err());

    assert_eq!(network_id_type("AA:BB:CC:DD:EE:FF").unwrap(), "mac");
    assert_eq!(network_id_type("192.168.1.50").unwrap(), "ip");
    assert_eq!(network_id_type("pager:1234567").unwrap(), "pager");
    assert_eq!(
        network_id_type("phone:+48600100200").unwrap(),
        "phone"
    );
    assert_eq!(
        network_id_type("msisdn:+48600100200").unwrap(),
        "msisdn"
    );
    assert!(is_primary_network_id("AA:BB:CC:DD:EE:FF"));
    assert!(is_primary_network_id("pager:1234567"));
    assert!(!is_primary_network_id("phone:+48600100200"));
    assert!(!is_primary_network_id("msisdn:+48600100200"));
    assert!(!is_primary_network_id("+48600100200"));
    assert!(!is_primary_network_id("nie-adres"));
}

#[test]
fn phone_normalization_e164_and_polish() {
    assert_eq!(
        normalize_phone_number("600100200").unwrap(),
        "+48600100200"
    );
    assert_eq!(
        normalize_phone_number("+48 600 100 200").unwrap(),
        "+48600100200"
    );
    assert_eq!(
        normalize_phone_number("phone:+48600100200").unwrap(),
        "+48600100200"
    );
    assert_eq!(
        normalize_phone_number("msisdn:600-100-200").unwrap(),
        "+48600100200"
    );
    assert!(normalize_phone_number("12345").is_err());
    assert!(normalize_phone_number("+0123").is_err());
    assert!(normalize_phone_number("telefon").is_err());
    assert_eq!(
        normalize_network_id("+48 600 100 200").unwrap(),
        "phone:+48600100200"
    );
}

#[test]
fn entry_works_on_mac_alone_without_phone() {
    // Jak pager bez numeru telefonu: sam MAC wystarcza.
    let mut book = AddressBook::new(
        User::new("armani", "Armani", Relation::SelfUser)
            .with_network_id("02:00:00:00:00:01")
            .unwrap(),
    );
    let bakita = User::new("bakita", "Bakita", Relation::Friend)
        .with_network_id("02-00-00-00-00-02")
        .unwrap();
    assert_eq!(bakita.phone, None);
    book.add_user(bakita).unwrap();
    assert_eq!(
        book.get("bakita").unwrap().network_id.as_deref(),
        Some("02:00:00:00:00:02")
    );
    assert_eq!(
        book.find_by_network_id("02:00:00:00:00:02")
            .map(|u| u.id.as_str()),
        Some("bakita")
    );
    assert!(book.can_connect("02:00:00:00:00:02"));
    assert_eq!(
        book.resolve_selection("02:00:00:00:00:02").unwrap()[0].id,
        "bakita"
    );
    // Sesja po samym adresie sieciowym, bez telefonu w książce.
    let session = Session::new(
        book,
        "02:00:00:00:00:02",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    assert_eq!(session.peer_id, "bakita");
}

#[test]
fn contact_found_and_called_by_phone_number() {
    let mut book = book();
    book.set_network_id("bakita", "02:00:00:00:00:02").unwrap();
    // Numer wpisany przy kontakcie: opcjonalne ID alternatywne.
    let user = book.set_phone("bakita", Some("600 100 200")).unwrap();
    assert_eq!(user.phone.as_deref(), Some("+48600100200"));
    // Telefon nie zastąpił adresu sieciowego.
    assert_eq!(
        user.network_id.as_deref(),
        Some("02:00:00:00:00:02")
    );
    for selector in [
        "+48600100200",
        "600100200",
        "+48 600 100 200",
        "phone:+48600100200",
        "msisdn:+48600100200",
    ] {
        assert_eq!(
            book.find_by_phone(selector).map(|u| u.id.as_str()),
            Some("bakita"),
            "selektor {selector}"
        );
        assert!(book.can_connect(selector), "selektor {selector}");
        assert_eq!(
            book.resolve_selection(selector).unwrap()[0].id,
            "bakita",
            "selektor {selector}"
        );
    }
    // Własny numer właściciela też jest ID alternatywnym,
    // ale sam ze sobą się nie łączy.
    book.set_phone("armani", Some("500100200")).unwrap();
    assert_eq!(
        book.find_by_phone("+48500100200").map(|u| u.id.as_str()),
        Some("armani")
    );
    assert!(!book.can_connect("+48500100200"));
    // Czyszczenie numeru: wpis działa dalej na samym adresie.
    book.set_phone("bakita", None).unwrap();
    assert_eq!(book.get("bakita").unwrap().phone, None);
    assert!(book.can_connect("02:00:00:00:00:02"));
    assert!(!book.can_connect("+48600100200"));
}

#[test]
fn bad_phone_rejected_everywhere() {
    let mut book = book();
    assert!(book.set_phone("bakita", Some("12345")).is_err());
    assert!(book.set_phone("armani", Some("nie-numer")).is_err());
    assert_eq!(book.get("bakita").unwrap().phone, None);
    assert!(User::new("jan", "Jan", Relation::Friend)
        .with_phone("123")
        .is_err());
    // Zły numer ustawiony wprost odrzuca cały wpis przy dodaniu.
    let mut jan = User::new("jan", "Jan", Relation::Friend);
    jan.phone = Some("12345".to_string());
    assert!(book.add_user(jan).is_err());
    assert!(book.get("jan").is_none());
}

#[test]
fn stranger_phone_number_does_not_connect() {
    let mut book = book();
    book.set_phone("bakita", Some("600100200")).unwrap();
    // Numer spoza książki: sam numer nie daje połączenia.
    assert!(!book.can_connect("+48999888777"));
    assert!(book.resolve_selection("+48999888777").is_err());
    assert!(book.require_friend("999888777").is_err());
    // Numer kontaktu bez relacji friend też nie łączy.
    book.set_phone("ewa", Some("700100200")).unwrap();
    assert_eq!(
        book.find_by_phone("700100200").map(|u| u.id.as_str()),
        Some("ewa")
    );
    assert!(!book.can_connect("700100200"));
    assert!(book.resolve_selection("+48700100200").is_err());
    // all/noone/id działają jak dotychczas.
    assert_eq!(book.resolve_selection("all").unwrap().len(), 1);
    assert!(book.resolve_selection("noone").unwrap().is_empty());
    assert_eq!(book.resolve_selection("bakita").unwrap()[0].id, "bakita");
    assert!(book.resolve_selection("nieznajomy").is_err());
}

#[test]
fn pager_capcode_is_primary_id() {
    assert_eq!(
        normalize_network_id("pager:1234567").unwrap(),
        "pager:1234567"
    );
    assert_eq!(
        normalize_network_id("capcode:1234567").unwrap(),
        "pager:1234567"
    );
    assert_eq!(
        normalize_network_id("pager:0001234").unwrap(),
        "pager:0001234"
    );
    assert!(normalize_network_id("pager:12345678").is_err());
    assert!(normalize_network_id("pager:").is_err());
    assert!(normalize_network_id("capcode:12a45").is_err());

    let mut book = book();
    book.set_network_id("bakita", "capcode:1234567").unwrap();
    assert_eq!(
        book.get("bakita").unwrap().network_id.as_deref(),
        Some("pager:1234567")
    );
    assert!(book.can_connect("pager:1234567"));
    assert_eq!(
        book.resolve_selection("capcode:1234567").unwrap()[0].id,
        "bakita"
    );
}

#[test]
fn duplicate_phone_and_network_id_rejected() {
    let mut book = book();
    book.set_phone("bakita", Some("600100200")).unwrap();
    // Ten sam numer przy innym kontakcie i przy właścicielu.
    assert!(book.set_phone("ewa", Some("+48 600 100 200")).is_err());
    assert!(book.set_phone("armani", Some("600100200")).is_err());
    // Ponowne ustawienie tego samego numeru temu samemu: ok.
    assert!(book.set_phone("bakita", Some("600100200")).is_ok());
    // Duplikat przy dodawaniu nowego użytkownika.
    let jan = User::new("jan", "Jan", Relation::Friend)
        .with_phone("+48600100200")
        .unwrap();
    assert!(book.add_user(jan).is_err());
    // Duplikat adresu sieciowego też odrzucany.
    book.set_network_id("bakita", "02:00:00:00:00:02").unwrap();
    assert!(book
        .set_network_id("ewa", "02-00-00-00-00-02")
        .is_err());
    let zofia = User::new("zofia", "Zofia", Relation::Friend)
        .with_network_id("02:00:00:00:00:02")
        .unwrap();
    assert!(book.add_user(zofia).is_err());
}

#[test]
fn set_network_id_rejects_phone() {
    let mut book = book();
    for value in [
        "phone:+48600100200",
        "msisdn:+48600100200",
        "+48600100200",
    ] {
        assert!(
            book.set_network_id("bakita", value).is_err(),
            "wartość {value}"
        );
        assert!(
            book.set_network_id("armani", value).is_err(),
            "wartość {value}"
        );
    }
    assert_eq!(book.get("bakita").unwrap().network_id, None);
    assert!(User::new("jan", "Jan", Relation::Friend)
        .with_network_id("phone:+48600100200")
        .is_err());
}

#[test]
fn phone_in_network_id_migrates_to_phone_field() {
    // Stara książka: phone: jako network_id przechodzi do pola
    // phone, podstawowe ID zostaje puste (migracja jak Python).
    let mut book = book();
    let mut jan = User::new("jan", "Jan", Relation::Friend);
    jan.network_id = Some("msisdn:+48600100200".to_string());
    book.add_user(jan).unwrap();
    let jan = book.get("jan").unwrap();
    assert_eq!(jan.network_id, None);
    assert_eq!(jan.phone.as_deref(), Some("+48600100200"));
    assert!(book.can_connect("600100200"));
}

#[test]
fn id_commands_parse() {
    assert_eq!(
        parse_command("dodaj adres bakita 02:00:00:00:00:02"),
        Command::AddNetworkId {
            target_id: "bakita".to_string(),
            network_id: "02:00:00:00:00:02".to_string(),
        }
    );
    assert_eq!(
        parse_command("dodaj adres bakita pager:1234567"),
        Command::AddNetworkId {
            target_id: "bakita".to_string(),
            network_id: "pager:1234567".to_string(),
        }
    );
    assert_eq!(
        parse_command("dodaj telefon bakita +48 600 100 200"),
        Command::AddPhone {
            target_id: "bakita".to_string(),
            phone: "+48 600 100 200".to_string(),
        }
    );
    assert_eq!(
        parse_command("id telefon 500100200"),
        Command::SetSelfPhone {
            phone: "500100200".to_string(),
        }
    );
    // zadzwon przyjmuje adres sieciowy i numer telefonu jako cel.
    assert_eq!(
        parse_command("zadzwon do 02:00:00:00:00:02"),
        Command::Call {
            target_id: "02:00:00:00:00:02".to_string(),
        }
    );
    assert_eq!(
        parse_command("zadzwon do +48 600 100 200"),
        Command::Call {
            target_id: "+48 600 100 200".to_string(),
        }
    );
    assert_eq!(
        parse_command("zadzwon pager:1234567"),
        Command::Call {
            target_id: "pager:1234567".to_string(),
        }
    );
    assert_eq!(
        parse_command("zadzwon do bakita"),
        Command::Call {
            target_id: "bakita".to_string(),
        }
    );
}

// --- Katalog typów ID (2026-12-23): każdy typ to podstawowy
// adres sieciowy na równi z MAC, telefon tylko alternatywny. ---

#[test]
fn flex_twotone_aprs_meshtastic_normalization() {
    assert_eq!(
        normalize_network_id("flex:1234567").unwrap(),
        "flex:1234567"
    );
    assert_eq!(
        normalize_network_id("flex:0123456789").unwrap(),
        "flex:0123456789"
    );
    assert_eq!(network_id_type("flex:1234567").unwrap(), "flex");
    assert!(is_primary_network_id("flex:1234567"));

    assert_eq!(
        normalize_network_id("twotone:871.5-1153.5").unwrap(),
        "twotone:871.5-1153.5"
    );
    // Kanonicznie bez zbędnego .0, przecinek też przyjmowany.
    assert_eq!(
        normalize_network_id("twotone:871.0-1153").unwrap(),
        "twotone:871-1153"
    );
    assert_eq!(
        normalize_network_id("twotone:871,5-1153,5").unwrap(),
        "twotone:871.5-1153.5"
    );
    assert_eq!(
        normalize_network_id("twotone:250-3500").unwrap(),
        "twotone:250-3500"
    );
    assert_eq!(
        network_id_type("twotone:871.5-1153.5").unwrap(),
        "twotone"
    );

    assert_eq!(
        normalize_network_id("aprs:sp3abc-9").unwrap(),
        "aprs:SP3ABC-9"
    );
    assert_eq!(
        normalize_network_id("aprs:SP3ABC").unwrap(),
        "aprs:SP3ABC"
    );
    assert_eq!(
        normalize_network_id("aprs:N0CALL-15").unwrap(),
        "aprs:N0CALL-15"
    );
    assert_eq!(
        normalize_network_id("aprs:SP3ABC-09").unwrap(),
        "aprs:SP3ABC-9"
    );
    assert_eq!(network_id_type("aprs:SP3ABC-9").unwrap(), "aprs");

    assert_eq!(
        normalize_network_id("meshtastic:!A1B2C3D4").unwrap(),
        "meshtastic:!a1b2c3d4"
    );
    assert_eq!(
        normalize_network_id("meshtastic:a1b2c3d4").unwrap(),
        "meshtastic:!a1b2c3d4"
    );
    assert_eq!(
        normalize_network_id("!a1b2c3d4").unwrap(),
        "meshtastic:!a1b2c3d4"
    );
    assert_eq!(
        network_id_type("meshtastic:!a1b2c3d4").unwrap(),
        "meshtastic"
    );
}

#[test]
fn lora_bluetooth_zigbee_thread_nfc_rfid_normalization() {
    assert_eq!(
        normalize_network_id("lora:0011223344556677").unwrap(),
        "lora:0011223344556677"
    );
    // Separatory usuwane, alias deveui:, hex wielkimi.
    assert_eq!(
        normalize_network_id("deveui:00:11:22:33:44:55:66:77").unwrap(),
        "lora:0011223344556677"
    );
    assert_eq!(
        normalize_network_id("lora:00-11-22-33-44-55-66-7a").unwrap(),
        "lora:001122334455667A"
    );
    assert_eq!(
        network_id_type("lora:0011223344556677").unwrap(),
        "lora"
    );

    assert_eq!(
        normalize_network_id("bluetooth:aa-bb-cc-dd-ee-ff").unwrap(),
        "bluetooth:AA:BB:CC:DD:EE:FF"
    );
    assert_eq!(
        normalize_network_id("ble:aa:bb:cc:dd:ee:ff").unwrap(),
        "bluetooth:AA:BB:CC:DD:EE:FF"
    );
    assert_eq!(
        network_id_type("bluetooth:AA:BB:CC:DD:EE:FF").unwrap(),
        "bluetooth"
    );

    assert_eq!(
        normalize_network_id("zigbee:00124b0001abcdef").unwrap(),
        "zigbee:00124B0001ABCDEF"
    );
    assert_eq!(
        normalize_network_id("thread:00124b0001abcdef").unwrap(),
        "thread:00124B0001ABCDEF"
    );
    assert_eq!(
        network_id_type("zigbee:00124B0001ABCDEF").unwrap(),
        "zigbee"
    );
    assert_eq!(
        network_id_type("thread:00124B0001ABCDEF").unwrap(),
        "thread"
    );

    assert_eq!(
        normalize_network_id("nfc:04a1b2c3").unwrap(),
        "nfc:04A1B2C3"
    );
    assert_eq!(
        normalize_network_id("nfc:04a1b2c3d4e5f6").unwrap(),
        "nfc:04A1B2C3D4E5F6"
    );
    assert_eq!(
        normalize_network_id("nfc:04a1b2c3d4e5f6071829").unwrap(),
        "nfc:04A1B2C3D4E5F6071829"
    );

    assert_eq!(
        normalize_network_id("rfid:e28011606000020123456789").unwrap(),
        "rfid:E28011606000020123456789"
    );
    assert_eq!(
        normalize_network_id("rfid:e280116060000201").unwrap(),
        "rfid:E280116060000201"
    );
    assert_eq!(
        normalize_network_id("rfid:e28011606000020123456789abcdef01")
            .unwrap(),
        "rfid:E28011606000020123456789ABCDEF01"
    );
    assert_eq!(network_id_type("nfc:04A1B2C3").unwrap(), "nfc");
    assert_eq!(
        network_id_type("rfid:E28011606000020123456789").unwrap(),
        "rfid"
    );
}

#[test]
fn radio_dispatch_ids_normalization() {
    // SIP jak w mindshare_dispatch.py: domena małymi, port
    // opcjonalny, maks. 45 znaków.
    assert_eq!(
        normalize_network_id("sip:Jan.Kowalski@Example.COM:5060")
            .unwrap(),
        "sip:Jan.Kowalski@example.com:5060"
    );
    assert_eq!(
        normalize_network_id("sip:jan@example.com").unwrap(),
        "sip:jan@example.com"
    );
    assert_eq!(
        network_id_type("sip:jan@example.com").unwrap(),
        "sip"
    );

    assert_eq!(normalize_network_id("p25:12345").unwrap(), "p25:12345");
    assert_eq!(normalize_network_id("p25:0xFF").unwrap(), "p25:255");
    assert_eq!(
        normalize_network_id("p25:16777215").unwrap(),
        "p25:16777215"
    );

    assert_eq!(
        normalize_network_id("mdc1200:1a2b").unwrap(),
        "mdc1200:1A2B"
    );
    assert_eq!(
        normalize_network_id("mdc1200:0x1A2B").unwrap(),
        "mdc1200:1A2B"
    );

    assert_eq!(
        normalize_network_id("fleetsync:100-1234").unwrap(),
        "fleetsync:100-1234"
    );
    assert_eq!(
        normalize_network_id("fleetsync:100/1234").unwrap(),
        "fleetsync:100-1234"
    );
    assert_eq!(
        normalize_network_id("fleetsync:001-0002").unwrap(),
        "fleetsync:1-2"
    );

    assert_eq!(normalize_network_id("nxdn:12345").unwrap(), "nxdn:12345");
    assert_eq!(
        normalize_network_id("dmr:12345678").unwrap(),
        "dmr:12345678"
    );
    assert_eq!(normalize_network_id("dmr:0000123").unwrap(), "dmr:123");
    for kind in ["sip", "p25", "mdc1200", "fleetsync", "nxdn", "dmr"] {
        assert!(list_network_id_types().contains(&kind), "typ {kind}");
    }
}

#[test]
fn xcap_id_normalization_and_rejection() {
    // XCAP (RFC 4825): walidacja jak SIP, domena małymi
    // literami, maks. 45 znaków, podstawowe ID. Klient XCAP
    // jest w Pythonie/Node, w Rust tylko typ ID.
    assert_eq!(
        normalize_network_id("xcap:Jan.Kowalski@Example.COM").unwrap(),
        "xcap:Jan.Kowalski@example.com"
    );
    assert_eq!(network_id_type("xcap:jan@example.com").unwrap(), "xcap");
    assert!(is_primary_network_id("xcap:jan@example.com"));
    for value in [
        "xcap:jan@",
        "xcap:@example.com",
        "xcap:jan",
        "xcap:jan@example.com:8080",
        "xcap:jan kowalski@example.com",
    ] {
        assert!(normalize_network_id(value).is_err(), "wartość {value}");
    }
    let too_long = format!("xcap:{}@{}.com", "a".repeat(25), "b".repeat(20));
    assert!(normalize_network_id(&too_long).is_err());
}

#[test]
fn new_id_types_invalid_formats_rejected() {
    for value in [
        "flex:123456",       // za krótki (min. 7 cyfr)
        "flex:12345678901",  // za długi (maks. 10 cyfr)
        "flex:12345a7",
        "twotone:249.9-1153.5",  // poniżej 250 Hz
        "twotone:871.5-3500.1",  // powyżej 3500 Hz
        "twotone:871.55-1153.5", // 2 miejsca po przecinku
        "twotone:871.5-871.5",   // A == B
        "twotone:871-871.0",     // A == B po normalizacji
        "twotone:871.5",         // jedna częstotliwość
        "aprs:ABCDEF",           // znak bez cyfry
        "aprs:SP3ABC-16",        // SSID maks. 15
        "aprs:SP3ABC-",          // puste SSID
        "aprs:SP3ABCDE",         // znak za długi (maks. 7)
        "aprs:AB-9",             // znak za krótki (min. 3)
        "meshtastic:!a1b2c3",    // za krótki (8 hex)
        "meshtastic:!a1b2c3d4e", // za długi
        "meshtastic:!zzzzzzzz",
        "lora:00112233",             // DevEUI ma 16 hex
        "lora:001122334455667Z",
        "deveui:0011",
        "bluetooth:AA:BB:CC:DD:EE",  // MAC ma 6 oktetów
        "ble:AA:BB:CC:DD:EE:GG",
        "zigbee:00124B0001ABCD",     // EUI-64 ma 16 hex
        "thread:00124B0001ABCDEG",
        "nfc:04A1B2C3D4",            // UID: 8/14/20 hex, nie 10
        "rfid:E2801160600002012345", // EPC: 16/24/32 hex, nie 20
        "sip:jan@",
        "sip:@example.com",
        "sip:jan@example.com:0",
        "sip:jan@example.com:65536",
        "p25:0",
        "p25:16777216", // maks. 16777215
        "p25:0x1000000",
        "p25:abc",
        "mdc1200:123",
        "mdc1200:12345",
        "mdc1200:ZZZZ",
        "fleetsync:1000-1",   // flota maks. 3 cyfry
        "fleetsync:100-12345", // jednostka maks. 4 cyfry
        "fleetsync:100",
        "nxdn:0",
        "dmr:123456789", // maks. 8 cyfr
        "dmr:0",
    ] {
        assert!(normalize_network_id(value).is_err(), "wartość {value}");
        assert!(!is_primary_network_id(value), "wartość {value}");
    }
    // SIP dłuższy niż 45 znaków nie mieści się w nagłówku.
    let too_long = format!("sip:{}@{}.com", "a".repeat(25), "b".repeat(20));
    assert!(normalize_network_id(&too_long).is_err());
}

#[test]
fn id_type_catalog_examples_are_canonical() {
    let types = list_network_id_types();
    assert_eq!(types.len(), ID_TYPE_CATALOG.len());
    for &(kind, description, example) in ID_TYPE_CATALOG {
        assert!(!description.is_empty(), "typ {kind}");
        assert!(types.contains(&kind), "typ {kind}");
        // Przykład z katalogu jest już postacią kanoniczną.
        assert_eq!(
            normalize_network_id(example).unwrap(),
            example,
            "typ {kind}"
        );
        assert_eq!(network_id_type(example).unwrap(), kind);
        // Wszystko poza telefonem to podstawowe ID.
        assert_eq!(
            is_primary_network_id(example),
            kind != "phone" && kind != "msisdn",
            "typ {kind}"
        );
    }
    for kind in [
        "pager",
        "flex",
        "twotone",
        "aprs",
        "meshtastic",
        "lora",
        "bluetooth",
        "zigbee",
        "thread",
        "nfc",
        "rfid",
        "sip",
        "xcap",
    ] {
        assert!(types.contains(&kind), "typ {kind}");
    }
}

#[test]
fn contact_by_capcode_like_mac() {
    // Kontakt po samym capcode, bez telefonu — jak po MAC.
    let mut book = book();
    book.set_network_id("bakita", "capcode:0001234").unwrap();
    assert_eq!(
        book.get("bakita").unwrap().network_id.as_deref(),
        Some("pager:0001234")
    );
    assert_eq!(book.get("bakita").unwrap().phone, None);
    for selector in ["pager:0001234", "capcode:0001234"] {
        assert_eq!(
            book.find_by_network_id(selector).map(|u| u.id.as_str()),
            Some("bakita"),
            "selektor {selector}"
        );
        assert!(book.can_connect(selector), "selektor {selector}");
        assert_eq!(
            book.resolve_selection(selector).unwrap()[0].id,
            "bakita",
            "selektor {selector}"
        );
    }
    // Sesja po samym capcode, bez telefonu w książce.
    let session = Session::new(
        book,
        "pager:0001234",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    assert_eq!(session.peer_id, "bakita");
}

#[test]
fn find_by_aprs_meshtastic_bluetooth() {
    let mut book = book();
    book.add_user(User::new("jan", "Jan", Relation::Friend))
        .unwrap();
    book.add_user(User::new("zofia", "Zofia", Relation::Friend))
        .unwrap();
    // Nowe typy jako network_id, bez zmian reguł książki.
    book.set_network_id("bakita", "aprs:sp3abc-9").unwrap();
    book.set_network_id("jan", "meshtastic:!A1B2C3D4").unwrap();
    book.set_network_id("zofia", "ble:aa-bb-cc-dd-ee-ff")
        .unwrap();
    assert_eq!(
        book.get("bakita").unwrap().network_id.as_deref(),
        Some("aprs:SP3ABC-9")
    );
    for (selector, expected) in [
        ("aprs:SP3ABC-9", "bakita"),
        ("aprs:sp3abc-9", "bakita"),
        ("meshtastic:!a1b2c3d4", "jan"),
        ("meshtastic:a1b2c3d4", "jan"),
        ("!a1b2c3d4", "jan"),
        ("bluetooth:AA:BB:CC:DD:EE:FF", "zofia"),
        ("ble:aa-bb-cc-dd-ee-ff", "zofia"),
    ] {
        assert_eq!(
            book.find_by_network_id(selector).map(|u| u.id.as_str()),
            Some(expected),
            "selektor {selector}"
        );
        assert!(book.can_connect(selector), "selektor {selector}");
        assert_eq!(
            book.resolve_selection(selector).unwrap()[0].id,
            expected,
            "selektor {selector}"
        );
    }
    // Goły MAC to inny typ ID niż bluetooth: nie znajduje Zofii.
    assert!(book.find_by_network_id("AA:BB:CC:DD:EE:FF").is_none());
    assert!(!book.can_connect("AA:BB:CC:DD:EE:FF"));
}

#[test]
fn stranger_with_only_capcode_does_not_connect() {
    let mut book = book();
    book.set_network_id("bakita", "pager:0001234").unwrap();
    // Capcode spoza książki: sam ID nie daje połączenia.
    assert!(book.find_by_network_id("pager:9999999").is_none());
    assert!(!book.can_connect("pager:9999999"));
    assert!(book.resolve_selection("capcode:9999999").is_err());
    assert!(Session::new(
        book.clone(),
        "pager:9999999",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .is_err());
    // Capcode kontaktu bez relacji friend też nie łączy.
    book.set_network_id("ewa", "pager:0005678").unwrap();
    assert_eq!(
        book.find_by_network_id("pager:0005678")
            .map(|u| u.id.as_str()),
        Some("ewa")
    );
    assert!(!book.can_connect("pager:0005678"));
    assert!(book.resolve_selection("pager:0005678").is_err());
    // Wyłączony znajomy: capcode nie omija enabled.
    book.users.get_mut("bakita").unwrap().enabled = false;
    assert!(!book.can_connect("pager:0001234"));
    assert!(book.resolve_selection("pager:0001234").is_err());
}
