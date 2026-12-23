//! Testy RTT (tekst na żywo znak po znaku): tylko znajomy
//! w zaakceptowanym połączeniu, domyślnie wyłączony u obu
//! stron, jawne `rtt wlacz` to zgoda na strumień, odbiorca
//! i nadawca wyłączają w każdej chwili, historia tylko
//! w sesji. Własna implementacja wzorowana na RFC 4103,
//! nie zgodność z operatorem komórkowym; chatbot RTT nie
//! dotyczy.

use dyskretny_komunikator::address_book::{
    AddressBook, Relation, User,
};
use dyskretny_komunikator::commands::{parse_command, Command};
use dyskretny_komunikator::rtt::{
    RttFrame, RttOp, RTT_MAX_CHUNK_CHARS, RTT_MAX_LINE_CHARS,
};
use dyskretny_komunikator::sender_consent::{
    SenderConsentGate, TransmissionKind,
};
use dyskretny_komunikator::session::Session;
use dyskretny_komunikator::telemetry::Telemetry;
use dyskretny_komunikator::transport::{
    ControlMessage, InMemoryTransport,
};
use dyskretny_komunikator::voice::NoSynthesizer;
use dyskretny_komunikator::voice_delivery::{
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
};

type TestSession = Session<InMemoryTransport, NoSynthesizer>;

fn router() -> VoiceDeliveryRouter {
    VoiceDeliveryRouter::new(
        HeadphoneChannel::new(None),
        V2KChannel::new(None),
        "headphones",
    )
    .unwrap()
}

fn book(me: &str, peer: &str) -> AddressBook {
    let mut book =
        AddressBook::new(User::new(me, me, Relation::SelfUser));
    book.add_user(User::new(peer, peer, Relation::Friend))
        .unwrap();
    // Ewa: znajoma w książce, ale nie peer tej sesji.
    book.add_user(User::new("ewa", "Ewa", Relation::Friend))
        .unwrap();
    book
}

/// Dwie sesje w zaakceptowanym połączeniu armani <-> bakita.
fn connected_pair() -> (TestSession, TestSession, String) {
    let mut a = Session::new(
        book("armani", "bakita"),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    let mut b = Session::new(
        book("bakita", "armani"),
        "armani",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    let call_id = a.initiate_call().unwrap();
    b.on_invite(&call_id);
    b.accept_call().unwrap();
    assert!(a.on_accept(&call_id));
    assert!(a.audio_allowed() && b.audio_allowed());
    (a, b, call_id)
}

/// Obie strony jawnie włączają RTT (`rtt wlacz`).
fn enable_rtt_both(a: &mut TestSession, b: &mut TestSession) {
    a.set_rtt_enabled(true).unwrap();
    b.set_rtt_enabled(true).unwrap();
    assert!(a.on_rtt_state(true));
    assert!(b.on_rtt_state(true));
    assert!(a.rtt_status().active && b.rtt_status().active);
}

/// Ramki RTT wysłane przez sesję, wyjęte z transportu.
fn sent_rtt_frames(session: &TestSession) -> Vec<RttFrame> {
    session
        .transport
        .control
        .iter()
        .filter(|m| matches!(m, ControlMessage::Rtt { .. }))
        .cloned()
        .map(|m| RttFrame::try_from(m).unwrap())
        .collect()
}

#[test]
fn rtt_live_chars_visible_before_message_end() {
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    // Znaki na żywo: snapshot po części tekstu, bez newline.
    assert_eq!(a.send_rtt_text("cze").unwrap(), 3);
    let frames = sent_rtt_frames(&a);
    assert_eq!(frames.len(), 1);
    assert_eq!(frames[0].seq, 0);
    assert_eq!(frames[0].op, RttOp::Insert);
    let snapshot =
        b.receive_rtt_frame("armani", frames[0].clone()).unwrap();
    assert_eq!(snapshot.current, "cze");
    assert!(snapshot.history.is_empty());
    // Dalsze znaki + newline zamyka linię do historii sesji.
    a.send_rtt_text("sc").unwrap();
    a.send_rtt_newline().unwrap();
    let frames = sent_rtt_frames(&a);
    let mut snapshot = None;
    for frame in &frames[1..] {
        snapshot = b.receive_rtt_frame("armani", frame.clone());
    }
    let snapshot = snapshot.unwrap();
    assert_eq!(snapshot.current, "");
    assert_eq!(snapshot.history, vec!["czesc".to_string()]);
    // Backspace i clear na żywo.
    a.send_rtt_text("abc").unwrap();
    assert_eq!(a.send_rtt_backspace(1).unwrap(), 1);
    let frames = sent_rtt_frames(&a);
    let mut snapshot = None;
    for frame in &frames[3..] {
        snapshot = b.receive_rtt_frame("armani", frame.clone());
    }
    assert_eq!(snapshot.unwrap().current, "ab");
    a.send_rtt_clear().unwrap();
    let frames = sent_rtt_frames(&a);
    let snapshot = b
        .receive_rtt_frame("armani", frames.last().unwrap().clone())
        .unwrap();
    assert_eq!(snapshot.current, "");
    assert_eq!(snapshot.history, vec!["czesc".to_string()]);
}

#[test]
fn rtt_blocked_before_acceptance_and_until_both_enable() {
    let (mut a, mut b, _call_id) = connected_pair();
    // Domyślnie wyłączony u obu stron.
    assert!(!a.rtt_status().local_enabled);
    assert!(!a.rtt_status().peer_enabled);
    // Wysyłka bez włączenia: błąd, nic nie wychodzi.
    let before = a.transport.control.len();
    assert!(a.send_rtt_text("hej").is_err());
    assert_eq!(a.transport.control.len(), before);
    // Tylko jedna strona włączyła: wysyłka nadal zablokowana.
    a.set_rtt_enabled(true).unwrap();
    assert!(a.transport.control.iter().any(|m| matches!(
        m,
        ControlMessage::RttState { enabled: true, .. }
    )));
    assert!(a.send_rtt_text("hej").is_err());
    assert!(sent_rtt_frames(&a).is_empty());
    // Odbiór bez lokalnego włączenia: None, nic się nie zmienia.
    let frame = RttFrame::insert(
        a.call.call_id.as_deref().unwrap(),
        0,
        "hej",
    );
    assert!(b.receive_rtt_frame("armani", frame).is_none());
    assert_eq!(b.rtt_snapshot().current, "");

    // Przed akceptacją: włączenie to błąd, nic nie wychodzi.
    let mut c = Session::new(
        book("armani", "bakita"),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap();
    assert!(c.set_rtt_enabled(true).is_err());
    assert!(!c.rtt_status().local_enabled);
    assert!(c.transport.control.is_empty());
    c.initiate_call().unwrap(); // dzwoni, jeszcze bez akceptacji
    assert!(c.set_rtt_enabled(true).is_err());
    assert!(!c.on_rtt_state(true));
    assert!(c.send_rtt_text("hej").is_err());
    assert!(sent_rtt_frames(&c).is_empty());
}

#[test]
fn rtt_stranger_sender_rejected() {
    let (mut a, mut b, call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("hej").unwrap();
    let frame = sent_rtt_frames(&a)[0].clone();
    // Obcy spoza książki i znajoma, która nie jest peerem sesji.
    assert!(b.receive_rtt_frame("nieznajomy", frame.clone()).is_none());
    assert!(b.receive_rtt_frame("ewa", frame.clone()).is_none());
    // Zły call_id też odrzucany.
    let wrong = RttFrame::insert("call-inny-1", 0, "hej");
    assert!(b.receive_rtt_frame("armani", wrong).is_none());
    assert_eq!(b.rtt_snapshot().current, "");
    // Prawdziwy peer przechodzi.
    let snapshot = b.receive_rtt_frame("armani", frame).unwrap();
    assert_eq!(snapshot.current, "hej");
    assert_eq!(call_id, a.call.call_id.clone().unwrap());
}

#[test]
fn rtt_disable_by_receiver_and_sender_stops_stream() {
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("hej").unwrap();
    // Odbiorca wyłącza u siebie: rtt_state off wychodzi,
    // nadawca przestaje wysyłać po on_rtt_state(false).
    b.set_rtt_enabled(false).unwrap();
    assert!(b.transport.control.iter().any(|m| matches!(
        m,
        ControlMessage::RttState { enabled: false, .. }
    )));
    assert!(!b.rtt_status().local_enabled);
    assert!(a.on_rtt_state(false));
    let frames_before = sent_rtt_frames(&a).len();
    assert!(a.send_rtt_text("stop").is_err());
    assert_eq!(sent_rtt_frames(&a).len(), frames_before);
    // Nadawca wyłącza u siebie: bieżący tekst/historia czyste.
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("linia").unwrap();
    a.send_rtt_newline().unwrap();
    assert_eq!(a.rtt_status().own_history.len(), 1);
    a.set_rtt_enabled(false).unwrap();
    let status = a.rtt_status();
    assert!(!status.local_enabled);
    assert_eq!(status.own_current, "");
    assert!(status.own_history.is_empty());
    assert!(status.history.is_empty());
    assert!(a.send_rtt_text("stop").is_err());
    // I odbiorca po rtt_state off nie przyjmuje ramek
    // (lokalnie wyłączony po własnym wyłączeniu też).
    b.set_rtt_enabled(false).unwrap();
    let frame = RttFrame::insert(
        b.call.call_id.as_deref().unwrap(),
        99,
        "x",
    );
    assert!(b.receive_rtt_frame("armani", frame).is_none());
}

#[test]
fn rtt_duplicates_and_reordering() {
    let (mut a, mut b, call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("ab").unwrap();
    a.send_rtt_text("cd").unwrap();
    let frames = sent_rtt_frames(&a);
    assert_eq!(frames.len(), 2);
    // Ramka z przyszłości czeka na brakującą: None.
    assert!(b
        .receive_rtt_frame("armani", frames[1].clone())
        .is_none());
    assert_eq!(b.rtt_snapshot().current, "");
    // Brakująca domyka kolejność: obie zastosowane naraz.
    let snapshot =
        b.receive_rtt_frame("armani", frames[0].clone()).unwrap();
    assert_eq!(snapshot.current, "abcd");
    // Duplikaty odrzucane, nic się nie zmienia.
    assert!(b
        .receive_rtt_frame("armani", frames[0].clone())
        .is_none());
    assert!(b
        .receive_rtt_frame("armani", frames[1].clone())
        .is_none());
    assert_eq!(b.rtt_snapshot().current, "abcd");
    // Duża luka: bufor > 32 ramek przeskakuje do najstarszej.
    let (mut a, mut b, call_id2) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    let mut snapshot = None;
    for seq in 1..=33u64 {
        snapshot = b.receive_rtt_frame(
            "armani",
            RttFrame::insert(&call_id2, seq, "x"),
        );
        if seq < 33 {
            assert!(snapshot.is_none(), "seq {seq} czeka w buforze");
        }
    }
    let snapshot = snapshot.unwrap();
    assert_eq!(snapshot.current, "x".repeat(33));
    let _ = call_id;
}

#[test]
fn rtt_history_cleared_on_disconnect_and_consent_off() {
    let (mut a, mut b, call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("sekret").unwrap();
    a.send_rtt_newline().unwrap();
    for frame in sent_rtt_frames(&a) {
        b.receive_rtt_frame("armani", frame);
    }
    assert_eq!(b.rtt_snapshot().history.len(), 1);
    // Rozłączenie przez rozmówcę czyści historię i wyłącza RTT.
    assert!(b.on_remote_end(&call_id));
    let status = b.rtt_status();
    assert!(!status.local_enabled && !status.peer_enabled);
    assert!(status.history.is_empty());
    assert_eq!(status.current, "");
    // Bez cichego wznowienia: poza połączeniem włączenie błąd.
    assert!(b.set_rtt_enabled(true).is_err());

    // zgoda wylacz: reset RTT, historia znika, rtt_state off
    // do rozmówcy; zgoda wlacz niczego nie wznawia po cichu.
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.send_rtt_text("linia").unwrap();
    a.send_rtt_newline().unwrap();
    a.disable_automatic_transmissions();
    let status = a.rtt_status();
    assert!(!status.local_enabled && !status.peer_enabled);
    assert!(status.own_history.is_empty());
    assert!(a.transport.control.iter().any(|m| matches!(
        m,
        ControlMessage::RttState { enabled: false, .. }
    )));
    assert!(a.send_rtt_text("stop").is_err());
    a.enable_automatic_transmissions();
    assert!(!a.rtt_status().local_enabled);
    assert!(a.send_rtt_text("stop").is_err());
    let _ = b;
}

#[test]
fn rtt_rate_and_length_limits() {
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.set_now(10.0);
    // 100 znaków w sekundzie przechodzi, w chunkach maks. 32.
    let text = "x".repeat(100);
    assert_eq!(a.send_rtt_text(&text).unwrap(), 100);
    let frames = sent_rtt_frames(&a);
    assert!(frames
        .iter()
        .all(|f| f.text.chars().count() <= RTT_MAX_CHUNK_CHARS));
    assert_eq!(frames.len(), 4); // 32+32+32+4
    // Kolejny znak w tej samej sekundzie: błąd, nic nie wychodzi.
    assert!(a.send_rtt_text("y").is_err());
    assert_eq!(sent_rtt_frames(&a).len(), 4);
    // Po sekundzie zegara sesji znowu można.
    a.set_now(11.0);
    assert_eq!(a.send_rtt_text("y").unwrap(), 1);
    // Limit bieżącej linii: całe wywołanie odrzucane.
    a.set_now(12.0);
    let too_long = "z".repeat(RTT_MAX_LINE_CHARS);
    assert!(a.send_rtt_text(&too_long).is_err());
    assert_eq!(a.rtt_status().own_current.chars().count(), 101);
    // Newline zwalnia linię; historia maks. 100 linii.
    a.send_rtt_newline().unwrap();
    assert_eq!(a.rtt_status().own_current, "");
    let _ = b;
}

#[test]
fn rtt_commands_consent_kind_and_telemetry_without_content() {
    assert_eq!(
        parse_command("rtt"),
        Command::RttControl {
            argument: "status".to_string()
        }
    );
    assert_eq!(
        parse_command("rtt wlacz"),
        Command::RttControl {
            argument: "wlacz".to_string()
        }
    );
    assert_eq!(
        parse_command("rtt wylacz"),
        Command::RttControl {
            argument: "wylacz".to_string()
        }
    );
    assert_eq!(
        parse_command("rtt status"),
        Command::RttControl {
            argument: "status".to_string()
        }
    );
    assert_eq!(
        parse_command("rtt czesc jak leci"),
        Command::RttText {
            text: "czesc jak leci".to_string()
        }
    );
    // Jawne włączenie to zgoda na strumień: bramka przepuszcza
    // także przy wyłączonej automatyce.
    let gate = SenderConsentGate::new();
    assert!(TransmissionKind::ExplicitRtt.is_explicit());
    assert!(gate.allows(TransmissionKind::ExplicitRtt));

    // Telemetria rtt.frame: tylko direction i length_bucket.
    let (mut a, mut b, _call_id) = connected_pair();
    enable_rtt_both(&mut a, &mut b);
    a.telemetry = Telemetry::new(true);
    b.telemetry = Telemetry::new(true);
    a.send_rtt_text("tajny tekst").unwrap();
    let frame = sent_rtt_frames(&a)[0].clone();
    b.receive_rtt_frame("armani", frame).unwrap();
    for (session, direction) in [(&a, "out"), (&b, "in")] {
        let records = session.telemetry.records();
        assert_eq!(records.len(), 1);
        assert_eq!(records[0].name, "rtt.frame");
        let keys: Vec<&str> = records[0]
            .attributes
            .keys()
            .map(|k| k.as_str())
            .collect();
        assert_eq!(keys, vec!["direction", "length_bucket"]);
        let rendered = format!("{:?}", records[0].attributes);
        assert!(rendered.contains(direction));
        assert!(!rendered.contains("tajny"));
    }
}
