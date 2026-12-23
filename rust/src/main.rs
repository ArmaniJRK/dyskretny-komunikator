//! CLI demo portu Rust: przykładowa książka (Armani/Bakita;
//! Armani to tylko przykładowy lokalny właściciel — każdy
//! użytkownik u siebie jest „Armanim” swojego systemu, nie
//! ma globalnego administratora ani zewnętrznego
//! ROOT_PERMISSION), komendy z stdin. Bez sieci i audio
//! sprzętowego — transport w pamięci pokazuje, co poszłoby
//! do znajomego. Transmisje automatyczne są domyślnie
//! wyłączone (bramka zgody nadawcy): `zgoda wlacz/wylacz/
//! status`; jawne komendy działają zawsze.
//!
//! Podstawowe ID to adres sieciowy (MAC) — przykładowa książka
//! działa bez numerów telefonu; telefon to opcjonalne ID
//! alternatywne (`dodaj telefon`, `id telefon`), a `zadzwon`
//! przyjmuje id, adres sieciowy i numer telefonu.
//!
//! RTT (`rtt wlacz|wylacz|status`, `rtt <tekst>`): tekst
//! na żywo znak po znaku tylko w zaakceptowanym połączeniu,
//! domyślnie wyłączony u obu stron. Demo ma jedną sesję,
//! więc jak przy `odbierz` (symulowana akceptacja drugiej
//! strony) włączenie RTT symuluje też włączenie u rozmówcy
//! i mówi o tym wprost; w prawdziwej sesji oba końce
//! włączają RTT osobno.
//!
//! Chatbot (`chatbot wlacz|wylacz|status`, `chatbot <tekst>`,
//! `wiadomosc do chatbota <tekst>`) to wyraźnie oznaczony
//! bot, nie człowiek ani znajomy, domyślnie wyłączony;
//! odpowiada tylko na jawne pytanie użytkownika (komenda
//! tworzy token zgody na dokładnie tę treść), nigdy nie
//! pisze pierwszy. W Ruście jest interfejs i fake backend
//! (`COMMUNICATOR_CHATBOT_BACKEND=fake`); prawdziwe API
//! DeepSeek/OpenAI/Ollama jest w Pythonie, więc bez fake
//! status pokazuje powód niedostępności (bez klucza).

use std::io::{BufRead, Write};

use dyskretny_komunikator::address_book::{AddressBook, Relation, User};
use dyskretny_komunikator::chatbot::{Chatbot, ChatbotConsentToken};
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
    // Chatbot: bot, nie znajomy; domyślnie wyłączony, backend
    // z env (fake albo niedostępny z powodem, bez klucza).
    let mut chatbot = Chatbot::from_env();

    println!("Dyskretny komunikator (port Rust, rdzeń bez sieci).");
    println!("Rozmówca (znajomy): bakita. Stan: disabled.");
    println!(
        "Transmisje automatyczne: wyłączone (zgoda wlacz/wylacz/status)."
    );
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
            Command::SenderConsent { argument } => {
                match argument.as_str() {
                    "wlacz" | "on" | "enable" => {
                        session.enable_automatic_transmissions();
                        println!(
                            "Zgoda na transmisje automatyczne: \
                             WŁĄCZONA. Samo włączenie nic nie wysyła."
                        );
                    }
                    "wylacz" | "off" | "disable" => {
                        let cleared =
                            session.disable_automatic_transmissions();
                        println!(
                            "Zgoda na transmisje automatyczne: \
                             WYŁĄCZONA. Wyczyszczono kolejkę myśli: \
                             {}. Bez cichego wznowienia.",
                            cleared.len()
                        );
                    }
                    "status" => println!(
                        "Zgoda na transmisje automatyczne: {}. \
                         Myśli w kolejce: {}. Jawne komendy \
                         (zadzwon/mysl/wiadomosc) działają zawsze.",
                        if session.automatic_transmissions_enabled() {
                            "WŁĄCZONA"
                        } else {
                            "WYŁĄCZONA (domyślnie)"
                        },
                        session.thoughts.pending()
                    ),
                    _ => println!(
                        "Użycie: zgoda wlacz | zgoda wylacz | \
                         zgoda status"
                    ),
                }
            }
            Command::RttControl { argument } => {
                match argument.as_str() {
                    "wlacz" | "on" | "enable" => {
                        match session.set_rtt_enabled(true) {
                            Ok(_) => {
                                // Demo: jedna sesja, więc jak przy
                                // odbierz symulujemy drugą stronę
                                // — rozmówca też włącza RTT.
                                session.on_rtt_state(true);
                                println!(
                                    "RTT włączony (tekst na żywo).                                      Demo: rozmówca też włączył                                      RTT; w prawdziwej sesji oba                                      końce włączają osobno."
                                );
                            }
                            Err(error) => println!("{error}"),
                        }
                    }
                    "wylacz" | "off" | "disable" => {
                        match session.set_rtt_enabled(false) {
                            Ok(_) => println!(
                                "RTT wyłączony, historia sesji                                  wyczyszczona."
                            ),
                            Err(error) => println!("{error}"),
                        }
                    }
                    _ => {
                        let status = session.rtt_status();
                        println!(
                            "RTT: u Ciebie {}, u rozmówcy {},                              aktywny: {}. Bieżąca linia                              rozmówcy: {:?}, historia: {} linii.",
                            if status.local_enabled {
                                "WŁĄCZONY"
                            } else {
                                "WYŁĄCZONY (domyślnie)"
                            },
                            if status.peer_enabled {
                                "WŁĄCZONY"
                            } else {
                                "WYŁĄCZONY (domyślnie)"
                            },
                            if status.active { "TAK" } else { "NIE" },
                            status.current,
                            status.history.len()
                        );
                    }
                }
            }
            Command::RttText { text } => {
                match session.send_rtt_text(&text) {
                    Ok(sent) => {
                        match session.send_rtt_newline() {
                            Ok(_) => println!(
                                "RTT na żywo do bakita ({sent}                                  znaków + newline): {text}"
                            ),
                            Err(error) => println!("{error}"),
                        }
                    }
                    Err(error) => println!("{error}"),
                }
            }
            Command::ChatbotControl { argument } => {
                match argument.as_str() {
                    "wlacz" | "on" | "enable" => {
                        chatbot.enable();
                        println!(
                            "Chatbot (bot, nie człowiek) włączony. \
                             Samo włączenie nic nie wysyła; bot \
                             nie pisze pierwszy."
                        );
                        println!("{}", chatbot.status());
                    }
                    "wylacz" | "off" | "disable" => {
                        chatbot.disable();
                        println!(
                            "Chatbot (bot, nie człowiek) wyłączony, \
                             historia sesji wyczyszczona."
                        );
                    }
                    _ => println!("{}", chatbot.status()),
                }
            }
            Command::ChatbotAsk { text } => {
                // Jawna komenda użytkownika to token zgody na
                // dokładnie tę treść do odbiorcy "chatbot";
                // bramka zgody nadawcy sesji sprawdza resztę.
                let token = ChatbotConsentToken::grant(&text);
                match chatbot.ask(
                    session.sender_consent(),
                    &text,
                    Some(token),
                ) {
                    Ok(reply) => println!(
                        "{} [głos: {}]: {}",
                        reply.from_label, reply.voice, reply.text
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
