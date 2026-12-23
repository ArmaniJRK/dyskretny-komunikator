//! CLI demo portu Rust: przykładowa książka (Armani/Bakita),
//! komendy z stdin. Bez sieci i audio sprzętowego — transport
//! w pamięci pokazuje, co poszłoby do znajomego.
//!
//! Podstawowe ID to adres sieciowy (MAC) — przykładowa książka
//! działa bez numerów telefonu; telefon to opcjonalne ID
//! alternatywne (`dodaj telefon`, `id telefon`), a `zadzwon`
//! przyjmuje id, adres sieciowy i numer telefonu.

use std::io::{BufRead, Write};

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::commands::{help_text, parse_command, Command};
use dyskretny_komunikator::session::Session;
use dyskretny_komunikator::transport::InMemoryTransport;
use dyskretny_komunikator::voice::NoSynthesizer;
use dyskretny_komunikator::voice_delivery::{
    HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
};

fn example_book() -> AddressBook {
    let mut me = User::new("armani", "Armani", Relation::SelfUser);
    me.network_id = Some("02:00:00:00:00:01".to_string());
    let mut book = AddressBook::new(me);
    let mut bakita = User::new("bakita", "Bakita", Relation::Friend);
    bakita.network_id = Some("02:00:00:00:00:02".to_string());
    book.add_user(bakita).expect("przykładowa książka");
    let mut ewa = User::new("ewa", "Ewa", Relation::Acquaintance);
    ewa.network_id = Some("02:00:00:00:00:04".to_string());
    book.add_user(ewa).expect("przykładowa książka");
    book
}

fn main() {
    let router = VoiceDeliveryRouter::new(
        HeadphoneChannel::new(None),
        V2KChannel::new(None),
        "headphones",
    )
    .expect("domyślny kanał słuchawek");
    let mut session = Session::new(
        example_book(),
        "bakita",
        InMemoryTransport::new(),
        NoSynthesizer,
        router,
    )
    .expect("bakita jest znajomym w przykładowej książce");

    println!("Dyskretny komunikator (port Rust, rdzeń bez sieci).");
    println!("Rozmówca (znajomy): bakita. Stan: disabled.");
    println!("{}", help_text());

    let stdin = std::io::stdin();
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        match parse_command(&line) {
            Command::Quit => break,
            Command::Book => {
                let me = &session.book.self_user;
                println!(
                    "  {:<10} {:<10} {} adres: {} telefon: {}",
                    me.id,
                    me.display_name,
                    me.relation.label_pl(),
                    me.network_id.as_deref().unwrap_or("-"),
                    me.phone.as_deref().unwrap_or("-")
                );
                for user in session.book.users.values() {
                    println!(
                        "  {:<10} {:<10} {} połączenie: {} adres: {} \
                         telefon: {}",
                        user.id,
                        user.display_name,
                        user.relation.label_pl(),
                        if user.can_connect() { "TAK" } else { "NIE" },
                        user.network_id.as_deref().unwrap_or("-"),
                        user.phone.as_deref().unwrap_or("-")
                    );
                }
            }
            Command::ExitBook => println!("Wyszedłeś z książki."),
            Command::Call { target_id } => {
                // Cel to id, adres sieciowy albo numer telefonu;
                // sam numer obcego nie łączy (friend+enabled).
                let resolved = session
                    .book
                    .require_friend(&target_id)
                    .map(|user| user.id.clone());
                if resolved.as_deref() != Ok(session.peer_id.as_str()) {
                    match resolved {
                        Ok(id) => println!(
                            "Demo CLI ma sesję tylko z bakita; \
                             {id} jest znajomym w książce."
                        ),
                        Err(error) => println!("{error}"),
                    }
                } else {
                    match session.initiate_call() {
                        Ok(_) => println!(
                            "Dzwonię do bakita… czekam na akceptację \
                             (odbierz w demo: komenda odbierz)."
                        ),
                        Err(error) => println!("{error}"),
                    }
                }
            }
            Command::Accept => {
                // Demo: akceptacja drugiej strony.
                let call_id =
                    session.call.call_id.clone().unwrap_or_default();
                if session.on_accept(&call_id) {
                    println!("Połączenie zaakceptowane.");
                } else {
                    match session.accept_call() {
                        Ok(_) => println!("Połączenie zaakceptowane."),
                        Err(error) => println!("{error}"),
                    }
                }
            }
            Command::Reject => match session.reject_call() {
                Ok(_) => println!("Odrzucono. Stan: disabled."),
                Err(error) => println!("{error}"),
            },
            Command::End => {
                session.end_call();
                println!("Rozłączono. Stan: disabled.");
            }
            Command::Dnd => {
                let dnd = session.call.toggle_dnd();
                println!("DND: {}", if dnd { "włączone" } else { "wyłączone" });
            }
            Command::Thought { text } => {
                match session.send_thought(&text) {
                    Ok(delivery) if delivery.status == "queued" => {
                        println!(
                            "Myśl czeka w kolejce na akceptację: {}",
                            delivery.text
                        );
                    }
                    Ok(delivery) => {
                        println!("Myśl wypowiedziana: {}", delivery.text)
                    }
                    Err(error) => println!("{error}"),
                }
            }
            Command::Say { text } => {
                if !session.audio_allowed() {
                    println!(
                        "Brak zaakceptowanego połączenia. Najpierw \
                         zadzwon do bakita i poczekaj na akceptację."
                    );
                } else {
                    match session.send_thought(&text) {
                        Ok(_) => println!("Ty (tekst/TTS): {text}"),
                        Err(error) => println!("{error}"),
                    }
                }
            }
            Command::Text { text } => {
                match session.send_text_message(&text) {
                    Ok(_) => println!("Wysłano wiadomość do bakita: {text}"),
                    Err(error) => println!("{error}"),
                }
            }
            Command::VoiceChannel { argument } => {
                let result = match argument.as_str() {
                    "wycisz" | "mute" | "off" | "wylacz" => {
                        session
                            .voice_router
                            .set_enabled(
                                session.voice_router.preferred,
                                false,
                            )
                            .map(|_| "Kanał głosu wyłączony/wyciszony.")
                    }
                    "wlacz" | "unmute" | "on" => session
                        .voice_router
                        .set_enabled(session.voice_router.preferred, true)
                        .map(|_| "Kanał głosu włączony."),
                    name => session.voice_router.select(name).map(|_| {
                        "Kanał głosu odbiorcy zmieniony."
                    }),
                };
                match result {
                    Ok(message) => println!(
                        "{message} (kanał: {})",
                        session.voice_router.preferred
                    ),
                    Err(error) => println!("{error}"),
                }
            }
            Command::AddNetworkId {
                target_id,
                network_id,
            } => match session.book.set_network_id(&target_id, &network_id)
            {
                Ok(user) => println!(
                    "Adres sieciowy {} ({}): {}",
                    user.display_name,
                    user.id,
                    user.network_id.as_deref().unwrap_or("-")
                ),
                Err(error) => println!("{error}"),
            },
            Command::AddPhone { target_id, phone } => {
                match session.book.set_phone(&target_id, Some(&phone)) {
                    Ok(user) => println!(
                        "Telefon (ID alternatywne) {} ({}): {}",
                        user.display_name,
                        user.id,
                        user.phone.as_deref().unwrap_or("-")
                    ),
                    Err(error) => println!("{error}"),
                }
            }
            Command::SetSelfPhone { phone } => {
                let me = session.book.self_user.id.clone();
                match session.book.set_phone(&me, Some(&phone)) {
                    Ok(user) => println!(
                        "Twój telefon (ID alternatywne): {}",
                        user.phone.as_deref().unwrap_or("-")
                    ),
                    Err(error) => println!("{error}"),
                }
            }
            Command::Unknown(text) => {
                if !text.is_empty() {
                    println!("Nieznana komenda: {text:?}");
                    println!("{}", help_text());
                }
            }
        }
        print!("> ");
        let _ = std::io::stdout().flush();
    }
}
