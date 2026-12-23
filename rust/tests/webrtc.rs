//! Testy interfejsu WebRTC rdzenia Rust — uczciwie bez
//! prawdziwego stosu (bez crates.io nie istnieje): pusta
//! domyślna lista ICE (żaden obcy serwer), sygnalizacja
//! SDP/ICE tylko do znajomego po akceptacji i po jawnym
//! uruchomieniu przez użytkownika (zgoda nadawcy), kanał
//! odbiorcy, zamknięcie przy `zgoda wylacz`, fałszywy
//! backend do testów.

use dyskretny_komunikator::address_book::{
    AddressBook, Relation, User,
};
use dyskretny_komunikator::sender_consent::{
    SenderConsentGate, TransmissionKind,
};
use dyskretny_komunikator::session::Session;
use dyskretny_komunikator::transport::{
    ControlMessage, InMemoryTransport,
};
use dyskretny_komunikator::voice::NoSynthesizer;
use dyskretny_komunikator::voice_delivery::{
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
};
use dyskretny_komunikator::webrtc::{
    IceServer, WebRtcConfig, WebRtcSignal, WebRtcState,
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
    book.add_user(User::new("ewa", "Ewa", Relation::Friend))
        .unwrap();
    book
}

fn session(me: &str, peer: &str) -> TestSession {
    Session::new(
        book(me, peer),
        peer,
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap()
}

/// Dwie sesje w zaakceptowanym połączeniu armani <-> bakita.
fn connected_pair() -> (TestSession, TestSession, String) {
    let mut a = session("armani", "bakita");
    let mut b = session("bakita", "armani");
    let call_id = a.initiate_call().unwrap();
    b.on_invite(&call_id);
    b.accept_call().unwrap();
    assert!(a.on_accept(&call_id));
    (a, b, call_id)
}

fn sent_signals(session: &TestSession) -> Vec<WebRtcSignal> {
    session
        .transport
        .control
        .iter()
        .filter_map(|m| match m {
            ControlMessage::WebRtcSignal { signal, .. } => {
                Some(signal.clone())
            }
            _ => None,
        })
        .collect()
}

#[test]
fn webrtc_no_default_ice_servers() {
    // Domyślnie pusta lista ICE: żaden obcy STUN/TURN.
    let config = WebRtcConfig::new();
    assert!(config.ice_servers.is_empty());
    assert_eq!(WebRtcConfig::default().ice_servers.len(), 0);
    let (a, _b, _call_id) = connected_pair();
    assert!(a.webrtc_config().ice_servers.is_empty());
    assert_eq!(a.webrtc_status().ice_server_count, 0);
    assert_eq!(a.webrtc_status().state, WebRtcState::Idle);
    assert!(!a.webrtc_status().real_stack_available);
    // Serwery tylko od użytkownika, z walidacją schematu.
    let user_config = WebRtcConfig::from_user_ice_servers(vec![
        IceServer::new(vec!["stun:stun.example.com:3478".to_string()])
            .unwrap(),
        IceServer::with_credentials(
            vec!["turn:turn.example.com:3478".to_string()],
            "uzytkownik",
            "sekretne-haslo",
        )
        .unwrap(),
    ])
    .unwrap();
    assert_eq!(user_config.ice_servers.len(), 2);
    // Poświadczenie TURN nie trafia do Debug.
    let rendered = format!("{:?}", user_config);
    assert!(!rendered.contains("sekretne-haslo"));
    assert!(rendered.contains("***"));
    // Obcy/nieprawidłowy adres odrzucony.
    assert!(IceServer::new(vec![
        "https://example.com".to_string()
    ])
    .is_err());
    assert!(IceServer::new(vec!["stun:".to_string()]).is_err());
    assert!(IceServer::new(vec![]).is_err());
}

#[test]
fn webrtc_blocked_before_acceptance_and_without_consent() {
    // Przed akceptacją: uruchomienie i sygnalizacja błąd,
    // nic nie wychodzi.
    let mut a = session("armani", "bakita");
    assert!(a.start_webrtc().is_err());
    assert!(a.send_webrtc_offer().is_err());
    assert!(a.transport.control.is_empty());
    a.initiate_call().unwrap(); // dzwoni, bez akceptacji
    assert!(a.start_webrtc().is_err());
    assert!(sent_signals(&a).is_empty());

    // Po akceptacji, ale bez jawnego uruchomienia (zgody na
    // strumień): sygnalizacja zablokowana, nic nie wychodzi.
    let (mut a, mut b, call_id) = connected_pair();
    assert!(a.send_webrtc_offer().is_err());
    assert!(a
        .send_webrtc_ice_candidate("candidate:1 1 udp 1 192.0.2.1 9 typ host")
        .is_err());
    assert!(sent_signals(&a).is_empty());
    // Offer od znajomego bez lokalnego uruchomienia też
    // odrzucony i żaden answer nie wychodzi.
    let offer = WebRtcSignal::Offer {
        sdp: "v=0\r\ns=-\r\n".to_string(),
    };
    assert!(b
        .receive_webrtc_signal("armani", &call_id, offer)
        .is_err());
    assert!(sent_signals(&b).is_empty());
    // Jawne uruchomienie to zgoda: bramka przepuszcza także
    // przy wyłączonej automatyce.
    let gate = SenderConsentGate::new();
    assert!(TransmissionKind::ExplicitWebRtc.is_explicit());
    assert!(gate.allows(TransmissionKind::ExplicitWebRtc));
    a.start_webrtc().unwrap();
    assert_eq!(a.webrtc_status().state, WebRtcState::Connecting);
    assert_eq!(a.webrtc_status().backend, Some("fake"));
}

#[test]
fn webrtc_stranger_signal_rejected() {
    let (mut a, mut b, call_id) = connected_pair();
    a.start_webrtc().unwrap();
    b.start_webrtc().unwrap();
    a.send_webrtc_offer().unwrap();
    let offer = sent_signals(&a)[0].clone();
    // Obcy spoza książki i znajoma niebędąca peerem sesji.
    assert!(b
        .receive_webrtc_signal("nieznajomy", &call_id, offer.clone())
        .is_err());
    assert!(b
        .receive_webrtc_signal("ewa", &call_id, offer.clone())
        .is_err());
    // Zły call_id i śmieciowe SDP też odrzucone, bez answer.
    assert!(b
        .receive_webrtc_signal("armani", "call-inny-1", offer)
        .is_err());
    assert!(b
        .receive_webrtc_signal(
            "armani",
            &call_id,
            WebRtcSignal::Offer {
                sdp: "to nie jest sdp".to_string()
            },
        )
        .is_err());
    assert!(sent_signals(&b).is_empty());
    assert_eq!(b.webrtc_status().state, WebRtcState::Connecting);
}

#[test]
fn webrtc_offer_answer_ice_through_fake_transport() {
    let (mut a, mut b, call_id) = connected_pair();
    // Konfiguracja ICE tylko od użytkownika; fake backend
    // niczego nie wysyła do sieci.
    a.set_webrtc_config(
        WebRtcConfig::from_user_ice_servers(vec![IceServer::new(
            vec!["stun:stun.example.com:3478".to_string()],
        )
        .unwrap()])
        .unwrap(),
    )
    .unwrap();
    a.start_webrtc().unwrap();
    b.start_webrtc().unwrap();
    // Offer A -> B przez fałszywy transport (w pamięci).
    let sdp = a.send_webrtc_offer().unwrap();
    assert!(sdp.contains("x-fake-webrtc-backend:offer"));
    let offer = sent_signals(&a)[0].clone();
    assert_eq!(offer.kind(), "offer");
    // B przyjmuje offer i odsyła answer.
    let answer = b
        .receive_webrtc_signal("armani", &call_id, offer)
        .unwrap()
        .expect("answer do odesłania");
    assert_eq!(answer.kind(), "answer");
    assert_eq!(b.webrtc_status().state, WebRtcState::Connected);
    assert_eq!(sent_signals(&b), vec![answer.clone()]);
    // A przyjmuje answer: obie strony połączone.
    assert!(a
        .receive_webrtc_signal("bakita", &call_id, answer)
        .unwrap()
        .is_none());
    assert_eq!(a.webrtc_status().state, WebRtcState::Connected);
    assert!(a.webrtc_status().local_sdp_present);
    assert!(a.webrtc_status().remote_sdp_present);
    // Kandydaci ICE w obie strony.
    a.send_webrtc_ice_candidate(
        "candidate:1 1 udp 2122260223 192.0.2.1 54321 typ host",
    )
    .unwrap();
    let ice = sent_signals(&a).last().unwrap().clone();
    assert_eq!(ice.kind(), "ice");
    b.receive_webrtc_signal("armani", &call_id, ice).unwrap();
    assert_eq!(b.webrtc_status().ice_candidates_received, 1);
    b.send_webrtc_ice_candidate(
        "candidate:2 1 udp 2122260223 192.0.2.2 54322 typ host",
    )
    .unwrap();
    let ice = sent_signals(&b).last().unwrap().clone();
    a.receive_webrtc_signal("bakita", &call_id, ice).unwrap();
    assert_eq!(a.webrtc_status().ice_candidates_received, 1);
    // Nieprawidłowy kandydat nie wychodzi.
    assert!(a.send_webrtc_ice_candidate("smieci").is_err());
}

#[test]
fn webrtc_closed_on_consent_off_and_disconnect_no_silent_resume() {
    let (mut a, mut b, call_id) = connected_pair();
    a.start_webrtc().unwrap();
    b.start_webrtc().unwrap();
    a.send_webrtc_offer().unwrap();
    let offer = sent_signals(&a)[0].clone();
    let answer = b
        .receive_webrtc_signal("armani", &call_id, offer)
        .unwrap()
        .unwrap();
    a.receive_webrtc_signal("bakita", &call_id, answer)
        .unwrap();
    assert_eq!(a.webrtc_status().state, WebRtcState::Connected);
    // zgoda wylacz zamyka WebRTC; zgoda wlacz nie wznawia.
    a.disable_automatic_transmissions();
    assert_eq!(a.webrtc_status().state, WebRtcState::Closed);
    assert!(!a.webrtc_status().local_sdp_present);
    assert!(a.send_webrtc_offer().is_err());
    a.enable_automatic_transmissions();
    assert_eq!(a.webrtc_status().state, WebRtcState::Closed);
    assert!(a.send_webrtc_offer().is_err());
    // Ponowne uruchomienie tylko jawną komendą użytkownika.
    a.start_webrtc().unwrap();
    assert_eq!(a.webrtc_status().state, WebRtcState::Connecting);
    // Rozłączenie zamyka peer; poza połączeniem start błąd.
    a.end_call();
    assert_eq!(a.webrtc_status().state, WebRtcState::Closed);
    assert!(a.start_webrtc().is_err());
    let _ = b;
}

#[test]
fn webrtc_audio_through_receiver_channel() {
    let (mut a, mut b, call_id) = connected_pair();
    a.start_webrtc().unwrap();
    b.start_webrtc().unwrap();
    // Przed wymianą answer audio z WebRTC zablokowane.
    let pcm = [0u8; 640];
    assert_eq!(
        b.receive_webrtc_audio("armani", &pcm).status,
        "blocked"
    );
    a.send_webrtc_offer().unwrap();
    let offer = sent_signals(&a)[0].clone();
    let answer = b
        .receive_webrtc_signal("armani", &call_id, offer)
        .unwrap()
        .unwrap();
    a.receive_webrtc_signal("bakita", &call_id, answer)
        .unwrap();
    // Połączony: audio kanałem odbiorcy (słuchawki).
    let result = b.receive_webrtc_audio("armani", &pcm);
    assert_eq!(result.status, "delivered");
    // Obcy nadawca zablokowany mimo połączonego WebRTC.
    assert_eq!(
        b.receive_webrtc_audio("nieznajomy", &pcm).status,
        "blocked"
    );
    // Odbiorca wycisza kanał: audio zablokowane w każdej chwili.
    let preferred = b.voice_router.preferred;
    b.voice_router.set_enabled(preferred, false).unwrap();
    assert_eq!(
        b.receive_webrtc_audio("armani", &pcm).status,
        "blocked"
    );
}
