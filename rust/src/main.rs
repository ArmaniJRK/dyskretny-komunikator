//! CLI demo portu Rust: przykładowa książka (Armani/Bakita),
//! komendy z stdin. Bez sieci i audio sprzętowego — transport
//! w pamięci pokazuje, co poszłoby do znajomego.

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
                for user in session.book.users.values() {
                    println!(
                        "  {:<10} {:<10} {} połączenie: {}",
                        user.id,
                        user.display_name,
                        user.relation.label_pl(),
                        if user.can_connect() { "TAK" } else { "NIE" }
                    );
                }
            }
            Command::ExitBook => println!("Wyszedłeś z książki."),
            Command::Call { target_id } => {
                if target_id != session.peer_id {
                    match session.book.require_friend(&target_id) {
                        Ok(_) => println!(
                            "Demo CLI ma sesję tylko z bakita; \
                             {target_id} jest znajomym w książce."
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
