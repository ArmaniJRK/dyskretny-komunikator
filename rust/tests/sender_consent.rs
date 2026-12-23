//! Testy bramki zgody nadawcy: żadna transmisja wychodząca
//! bez zgody użytkownika. Jawna komenda (zadzwon/mysl/
//! wiadomosc) to zgoda na tę jedną transmisję; automatyczne
//! / w tle (kolejka myśli po czasie, ponowna wysyłka,
//! telemetria, XCAP, automatyczna odpowiedź kontrolna)
//! domyślnie wyłączone, włączane komendą `zgoda wlacz`,
//! a `zgoda wylacz` czyści kolejkę myśli bez cichego
//! wznowienia. Właściciel/root jest zawsze lokalny —
//! przykładowy Armani to lokalny użytkownik, nie globalny
//! administrator.

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::call::InviteAction;
use dyskretny_komunikator::commands::{parse_command, Command};
use dyskretny_komunikator::sender_consent::{
    fetch_xcap_resource_lists, send_telemetry_record,
    send_xcap_pres_rules, send_xcap_resource_lists, SenderConsentGate,
    TransmissionKind,
};
use dyskretny_komunikator::session::Session;
use dyskretny_komunikator::telemetry::Telemetry;
use dyskretny_komunikator::transport::{ControlMessage, InMemoryTransport};
use dyskretny_komunikator::voice::NoSynthesizer;
use dyskretny_komunikator::voice_delivery::{
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
};
use dyskretny_komunikator::xcap::{
    InMemoryXcapTransport, ResourceList, ResourceListEntry, XcapClient,
};

fn book() -> AddressBook {
    let mut book = AddressBook::new(User::new(
        "armani",
        "Armani",
        Relation::SelfUser,
    ));
    book.add_user(User::new("bakita", "Bakita", Relation::Friend))
        .unwrap();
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

fn session() -> Session<InMemoryTransport, NoSynthesizer> {
    Session::new(
        book(),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router(),
    )
    .unwrap()
}

fn text_count(
    session: &Session<InMemoryTransport, NoSynthesizer>,
) -> usize {
    session
        .transport
        .control
        .iter()
        .filter(|message| matches!(message, ControlMessage::Text { .. }))
        .count()
}

fn spoken_count(
    session: &Session<InMemoryTransport, NoSynthesizer>,
) -> usize {
    session
        .transport
        .control
        .iter()
        .filter(|message| {
            matches!(message, ControlMessage::Message { .. })
        })
        .count()
}

#[test]
fn gate_default_automatic_blocked_explicit_allowed() {
    let mut gate = SenderConsentGate::new();
    assert!(!gate.automatic_enabled());
    for kind in [
        TransmissionKind::ExplicitCall,
        TransmissionKind::ExplicitThought,
        TransmissionKind::ExplicitMessage,
        TransmissionKind::ExplicitControl,
    ] {
        assert!(kind.is_explicit());
        assert!(gate.allows(kind));
        assert!(gate.authorize(kind).is_ok());
    }
    for kind in [
        TransmissionKind::QueuedThought,
        TransmissionKind::Retry,
        TransmissionKind::Telemetry,
        TransmissionKind::Xcap,
        TransmissionKind::AutomaticControl,
    ] {
        assert!(kind.is_automatic());
        assert!(!gate.allows(kind));
        let error = gate.authorize(kind).unwrap_err();
        assert_eq!(error.kind, kind);
        assert!(error.to_string().contains("zgoda wlacz"));
    }
    gate.enable_automatic();
    assert!(gate.automatic_enabled());
    assert!(gate.authorize(TransmissionKind::Retry).is_ok());
    gate.disable_automatic();
    assert!(!gate.automatic_enabled());
    assert!(gate.authorize(TransmissionKind::Retry).is_err());
    // Jawna komenda przechodzi także po wyłączeniu automatyki.
    assert!(gate
        .authorize(TransmissionKind::ExplicitMessage)
        .is_ok());
}

#[test]
fn explicit_commands_pass_with_automatic_off() {
    let mut session = session();
    assert!(!session.automatic_transmissions_enabled());

    // wiadomosc: jawna komenda, zgoda na tę jedną transmisję.
    session.send_text_message("cześć").unwrap();
    assert_eq!(text_count(&session), 1);

    // mysl: jawna komenda dzwoni i kolejkuje myśl z
    // jednorazową zgodą; po akceptacji odbiorcy myśl jest
    // wypowiadana mimo wyłączonej automatyki.
    let delivery = session.send_thought("myśl jawna").unwrap();
    assert_eq!(delivery.status, "queued");
    assert_eq!(spoken_count(&session), 0);
    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));
    assert_eq!(spoken_count(&session), 1);
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::Message { text, voice: false, .. }
            if text == "myśl jawna"
    )));

    // rozlacz i ponowne zadzwon to też jawne komendy.
    assert!(session.end_call().is_some());
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::End { .. }
    )));
    session.initiate_call().unwrap();
    assert!(!session.automatic_transmissions_enabled());
}

#[test]
fn automatic_queue_flush_and_retry_blocked_until_enabled() {
    let mut session = session();
    session.send_text_message("cześć").unwrap();
    session.initiate_call().unwrap();
    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));

    // Myśl zgłoszona bez jawnej komendy (źródło w tle) czeka
    // w kolejce bez jednorazowej zgody nadawcy.
    let queued = session
        .thoughts
        .submit(
            "myśl z tła",
            "bakita",
            true,
            false,
            0.0,
            &mut |_| "system_tts",
        )
        .unwrap();
    assert_eq!(queued.status, "queued");
    assert_eq!(session.thoughts.pending(), 1);

    // Automatyczne opróżnianie kolejki i ponowna wysyłka bez
    // zgody: zablokowane, nic nie wychodzi, kolejka zostaje.
    let error = session
        .flush_queued_thoughts_automatically()
        .unwrap_err();
    assert!(error.contains("Brak zgody nadawcy"));
    assert_eq!(session.thoughts.pending(), 1);
    assert_eq!(spoken_count(&session), 0);
    assert!(session.resend_last_text_automatically().is_err());
    assert_eq!(text_count(&session), 1);

    // Samo zgoda wlacz nic nie wysyła.
    let before = session.transport.control.len();
    session.enable_automatic_transmissions();
    assert_eq!(session.transport.control.len(), before);

    // Po świadomym włączeniu automatyka przechodzi.
    let deliveries =
        session.flush_queued_thoughts_automatically().unwrap();
    assert_eq!(deliveries.len(), 1);
    assert_eq!(deliveries[0].status, "sent");
    assert_eq!(spoken_count(&session), 1);
    assert_eq!(session.thoughts.pending(), 0);
    session.resend_last_text_automatically().unwrap();
    assert_eq!(text_count(&session), 2);
}

#[test]
fn background_thought_not_delivered_on_accept_without_consent() {
    let mut session = session();
    // Myśl z tła w kolejce przed akceptacją, bez jawnej zgody.
    session
        .thoughts
        .submit(
            "myśl z tła",
            "bakita",
            true,
            false,
            0.0,
            &mut |_| "system_tts",
        )
        .unwrap();
    session.initiate_call().unwrap();
    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));
    // Akceptacja odbiorcy nie zastępuje zgody nadawcy na
    // transmisję automatyczną.
    assert_eq!(spoken_count(&session), 0);
    assert_eq!(session.thoughts.pending(), 1);
}

#[test]
fn disabling_clears_thought_queue_no_silent_resume() {
    let mut session = session();
    session.send_text_message("cześć").unwrap();
    let delivery = session.send_thought("myśl w kolejce").unwrap();
    assert_eq!(delivery.status, "queued");
    assert_eq!(session.thoughts.pending(), 1);

    // zgoda wylacz czyści kolejkę myśli (też gdy automatyka
    // była domyślnie wyłączona) i zapamiętaną ponowną wysyłkę.
    let cleared = session.disable_automatic_transmissions();
    assert_eq!(cleared.len(), 1);
    assert_eq!(cleared[0].status, "cleared");
    assert_eq!(cleared[0].text, "myśl w kolejce");
    assert_eq!(session.thoughts.pending(), 0);
    assert!(!session.automatic_transmissions_enabled());

    // Ponowne włączenie nic nie wysyła i nic nie wraca po
    // cichu: ani myśl z kolejki, ani ponowna wysyłka.
    let before = session.transport.control.len();
    session.enable_automatic_transmissions();
    assert_eq!(session.transport.control.len(), before);
    assert!(session.resend_last_text_automatically().is_err());
    assert_eq!(text_count(&session), 1);
    let call_id = session.call.call_id.clone().unwrap();
    assert!(session.on_accept(&call_id));
    assert_eq!(spoken_count(&session), 0);
    let deliveries =
        session.flush_queued_thoughts_automatically().unwrap();
    assert!(deliveries.is_empty());
    assert_eq!(spoken_count(&session), 0);
}

#[test]
fn automatic_control_reply_blocked_until_enabled() {
    let mut session = session();
    // Automatyczna odpowiedź dzwonienia bez zgody: bramka
    // nie wysyła, lokalny stan dzwonienia zostaje.
    assert_eq!(session.on_invite("call-x-1"), InviteAction::Ring);
    assert!(session.transport.control.is_empty());
    // Jawne odbierz właściciela przechodzi zawsze.
    session.accept_call().unwrap();
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::Accept { .. }
    )));
    session.end_call();

    // Po zgoda wlacz automatyczna odpowiedź przechodzi.
    session.enable_automatic_transmissions();
    assert_eq!(session.on_invite("call-x-2"), InviteAction::Ring);
    assert!(session.transport.control.iter().any(|message| matches!(
        message,
        ControlMessage::Ringing { .. }
    )));
}

#[test]
fn telemetry_without_sender_consent_sends_nothing() {
    let mut gate = SenderConsentGate::new();
    // Sama telemetria włączona świadomie, ale bez zgody
    // nadawcy na transmisje automatyczne: nic nie wychodzi.
    let mut telemetry = Telemetry::new(true);
    assert!(!send_telemetry_record(
        &gate,
        &mut telemetry,
        "call.initiate",
        "ok",
        &[],
    ));
    assert!(telemetry.records().is_empty());

    gate.enable_automatic();
    assert!(send_telemetry_record(
        &gate,
        &mut telemetry,
        "call.initiate",
        "ok",
        &[],
    ));
    assert_eq!(telemetry.records().len(), 1);

    // Wyłączona telemetria też nic nie wysyła, nawet ze
    // zgodą nadawcy (podwójne świadome włączenie).
    let mut disabled = Telemetry::disabled();
    assert!(!send_telemetry_record(
        &gate,
        &mut disabled,
        "call.initiate",
        "ok",
        &[],
    ));
    assert!(disabled.records().is_empty());

    gate.disable_automatic();
    assert!(!send_telemetry_record(
        &gate,
        &mut telemetry,
        "call.end",
        "ok",
        &[],
    ));
    assert_eq!(telemetry.records().len(), 1);
}

#[test]
fn xcap_without_sender_consent_sends_nothing() {
    let mut gate = SenderConsentGate::new();
    let mut client = XcapClient::new(
        Some("https://xcap.example.org/xcap-root"),
        Some("armani@example.org"),
        InMemoryXcapTransport::new(),
    )
    .unwrap();
    assert!(client.enabled());
    let lists = vec![ResourceList::new(
        "friends",
        vec![ResourceListEntry::new(
            "sip:bakita@example.org",
            "Bakita",
        )],
    )];

    // Klient skonfigurowany, ale bez zgody nadawcy na
    // transmisje automatyczne: transport nie jest wołany.
    assert!(send_xcap_resource_lists(&gate, &mut client, &lists)
        .is_err());
    assert!(fetch_xcap_resource_lists(&gate, &mut client).is_err());
    assert!(send_xcap_pres_rules(
        &gate,
        &mut client,
        &["sip:bakita@example.org".to_string()],
        &[],
    )
    .is_err());
    assert!(client.transport().calls.is_empty());

    gate.enable_automatic();
    send_xcap_resource_lists(&gate, &mut client, &lists).unwrap();
    assert_eq!(client.transport().calls.len(), 1);
    assert_eq!(client.transport().calls[0].method.as_str(), "PUT");
    send_xcap_pres_rules(
        &gate,
        &mut client,
        &["sip:bakita@example.org".to_string()],
        &[],
    )
    .unwrap();
    assert_eq!(client.transport().calls.len(), 2);

    // Nieskonfigurowany (wyłączony) XCAP też nic nie wysyła,
    // nawet ze zgodą nadawcy (podwójne świadome włączenie).
    let mut disabled =
        XcapClient::disabled(InMemoryXcapTransport::new());
    assert!(send_xcap_resource_lists(&gate, &mut disabled, &lists)
        .is_err());
    assert!(disabled.transport().calls.is_empty());
}

#[test]
fn zgoda_command_parses() {
    assert_eq!(
        parse_command("zgoda wlacz"),
        Command::SenderConsent {
            argument: "wlacz".to_string()
        }
    );
    assert_eq!(
        parse_command("zgoda wylacz"),
        Command::SenderConsent {
            argument: "wylacz".to_string()
        }
    );
    assert_eq!(
        parse_command("zgoda status"),
        Command::SenderConsent {
            argument: "status".to_string()
        }
    );
    assert_eq!(
        parse_command("zgoda"),
        Command::SenderConsent {
            argument: "status".to_string()
        }
    );
    // Polskie znaki normalizowane jak w innych komendach.
    assert_eq!(
        parse_command("zgoda włącz"),
        Command::SenderConsent {
            argument: "wlacz".to_string()
        }
    );
    assert_eq!(
        parse_command("zgoda wyłącz"),
        Command::SenderConsent {
            argument: "wylacz".to_string()
        }
    );
}
