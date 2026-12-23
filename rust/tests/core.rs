//! Kluczowe testy portu Rust: odpowiedniki testów Pythona
//! (obcy odrzucony, brak audio przed akceptacją, myśl po
//! akceptacji, kanał V2K wyłączony przez odbiorcę, pusty tekst).

use std::cell::RefCell;
use std::rc::Rc;

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::commands::{parse_command, Command};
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
