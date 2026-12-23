// Komendy tekstowe, odpowiedniki Pythona (parse_thought_command)
// i rust/src/commands.rs, z regułą ID z 2026-12-23: cel połączenia
// to id, adres sieciowy albo numer telefonu.
//
//   ksiazka                          książka adresowa
//   zadzwon do <id|adres|numer>      połączenie ze znajomym
//   odbierz / odrzuc / rozlacz       akceptacja / odrzucenie / koniec
//   mysl <tekst>                     myśl jako tekst, głos nadawcy
//   powiedz <tekst>                  tekst mówiony po akceptacji
//   wiadomosc [do <cel>] <tekst>     wiadomość tekstowa do znajomego
//   dodaj adres <id> <adres>         podstawowy adres sieciowy kontaktu
//   dodaj telefon <id> <numer>       opcjonalny numer kontaktu
//   id telefon <numer>               własny opcjonalny numer
//   id adres <adres>                 własny podstawowy adres sieciowy
//   dodaj <id> [nazwa] [znajomy]     nowy kontakt (domyślnie disabled)
//   usun <id> / oznacz <id> [m] / odznacz <id>
//   kanal sluchawki|v2k              kanał głosu odbiorcy
//   kanal wycisz|wlacz               wyłącz/włącz kanał głosu
//   zgoda                            stan zgody na transmisje w tle
//   zgoda wlacz [rodzaj]             włącz automatyczne (kolejka/
//                                    ponowna/telemetria/xcap)
//   zgoda wylacz [rodzaj]            wyłącz; bez rodzaju wszystko
//                                    i czyści kolejkę myśli
//   chatbot wlacz|wylacz|status      oznaczony bot (nie człowiek,
//                                    nie znajomy), domyślnie off
//   chatbot <tekst>                  pytanie do bota (tylko z
//                                    inicjatywy użytkownika)
//   wiadomosc do chatbota <tekst>    to samo co chatbot <tekst>
//   rtt wlacz|wylacz|status          RTT (tekst na żywo), tylko
//                                    w zaakceptowanym połączeniu,
//                                    domyślnie wyłączony u obu stron
//   rtt <tekst>                      tekst na żywo + newline
//   rtt                              status RTT
//   koniec                           wyjście
//
// Jawne komendy zadzwon/mysl/wiadomosc są zgodą na tę jedną
// transmisję; zgoda wlacz dotyczy tylko automatycznych/w tle,
// domyślnie wyłączonych (sender-consent.js). Pytanie do chatbota
// dostaje token zgody na dokładnie tę treść do odbiorcy
// "chatbot" (chatbot.js); bot nigdy nie pisze pierwszy.
//
// parseCommand zwraca { command, targetId?, text?, argument? };
// nieznana/pusta komenda to { command: 'unknown', text }.

/** Normalizuje słowo komendy: małe litery, bez ogonków i znaków. */
export function normalizeCommandWord(token) {
  return String(token ?? '')
    .trim()
    .toLowerCase()
    .replace(/ł/g, 'l')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]/g, '');
}

// Cel połączenia/adres zachowujemy w oryginale (MAC, IP, pager:,
// +48..., sip:...) — normalizacja należy do książki adresowej.
// Gołe id sprowadzamy do małych liter.
function normalizeTarget(token) {
  return /[:@+.]/.test(token) ? token : token.toLowerCase();
}

// Numer telefonu może być wpisany ze spacjami: +48 600 100 200.
// Łączymy kolejne tokeny, dopóki wyglądają na części numeru.
function joinPhoneTokens(tokens) {
  const parts = [];
  for (const token of tokens) {
    if (/^\+?\d+$/.test(token) || /^\(?\d+\)?$/.test(token)) {
      parts.push(token);
    } else {
      break;
    }
  }
  return parts.length > 0 ? parts.join(' ') : tokens.join(' ');
}

export function parseCommand(text) {
  const tokens = String(text ?? '').trim().split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return { command: 'unknown', text: '' };
  const normalized = tokens.map(normalizeCommandWord);
  const rest = tokens.slice(1).join(' ');
  const verb = normalized[0];

  if (verb === 'ksiazka') return { command: 'book' };
  if (verb === 'wyjdz') return { command: 'exit_book' };
  if (['odbierz', 'akceptuj', 'przyjmij', 'a'].includes(verb)) {
    return { command: 'accept' };
  }
  if (['odrzuc', 'r'].includes(verb)) return { command: 'reject' };
  if (['rozlacz', 'e'].includes(verb)) return { command: 'end' };
  if (['dnd', 'd', 'nieprzeszkadzac'].includes(verb)) {
    return { command: 'dnd' };
  }
  if (['koniec', 'zamknij', 'q'].includes(verb)) return { command: 'quit' };
  if (verb === 'powiedz' && rest) return { command: 'say', text: rest };
  if (['mysl', 'thought'].includes(verb) && rest) {
    return { command: 'thought', text: rest };
  }

  if (['wiadomosc', 'napisz', 'sms'].includes(verb) && rest) {
    // "wiadomosc do bakita cześć" — cel opcjonalny; bez niego
    // wiadomość idzie do aktualnie wybranego znajomego.
    // "wiadomosc do chatbota <tekst>" to pytanie do oznaczonego
    // bota, nie do znajomego z książki (chatbot.js).
    if (normalized[1] === 'do' && tokens.length >= 4) {
      if (['chatbot', 'chatbota'].includes(normalized[2])) {
        return {
          command: 'chatbot_ask',
          targetId: 'chatbot',
          text: tokens.slice(3).join(' '),
        };
      }
      return {
        command: 'text',
        targetId: normalizeTarget(tokens[2]),
        text: tokens.slice(3).join(' '),
      };
    }
    return { command: 'text', text: rest };
  }

  if (verb === 'chatbot') {
    // chatbot | chatbot wlacz|wylacz|status — sterowanie botem
    // (tylko dokładna komenda); chatbot <tekst> — pytanie do bota
    // wyłącznie z inicjatywy użytkownika.
    const action = normalized[1];
    if (!action || (['status', 'stan'].includes(action)
        && tokens.length === 2)) {
      return { command: 'chatbot', argument: 'status', text: null };
    }
    if (['wlacz', 'on', 'enable'].includes(action) && tokens.length === 2) {
      return { command: 'chatbot', argument: 'enable', text: null };
    }
    if (['wylacz', 'off', 'disable'].includes(action)
        && tokens.length === 2) {
      return { command: 'chatbot', argument: 'disable', text: null };
    }
    return { command: 'chatbot_ask', targetId: 'chatbot', text: rest };
  }

  if (verb === 'rtt') {
    // rtt | rtt status — status; rtt wlacz|wylacz — jawne
    // włączenie/wyłączenie u siebie (tylko dokładna komenda);
    // rtt <tekst> — tekst na żywo znak po znaku + newline,
    // treść zachowana w oryginale (też słowo wlacz w zdaniu).
    const action = normalized[1];
    if (!action || (['status', 'stan'].includes(action)
        && tokens.length === 2)) {
      return { command: 'rtt', argument: 'status', text: null };
    }
    if (['wlacz', 'on', 'enable'].includes(action) && tokens.length === 2) {
      return { command: 'rtt', argument: 'enable', text: null };
    }
    if (['wylacz', 'off', 'disable'].includes(action)
        && tokens.length === 2) {
      return { command: 'rtt', argument: 'disable', text: null };
    }
    const raw = String(text ?? '').trim();
    return { command: 'rtt_send', text: raw.replace(/^\S+\s+/, '') };
  }

  if (['zgoda', 'consent'].includes(verb)) {
    // zgoda | zgoda wlacz [kolejka|ponowna|telemetria|xcap]
    // zgoda wylacz [rodzaj] — bez rodzaju: wszystkie automatyczne,
    // wyłączenie czyści kolejkę myśli (sender-consent.js).
    const action = normalized[1];
    if (!action || ['status', 'stan'].includes(action)) {
      return { command: 'consent', argument: 'status', text: null };
    }
    if (['wlacz', 'on', 'enable'].includes(action)) {
      return {
        command: 'consent',
        argument: 'enable',
        text: normalized[2] ?? null,
      };
    }
    if (['wylacz', 'off', 'disable'].includes(action)) {
      return {
        command: 'consent',
        argument: 'disable',
        text: normalized[2] ?? null,
      };
    }
    return { command: 'unknown', text: String(text).trim() };
  }

  if (['kanal', 'channel'].includes(verb) && normalized.length >= 2) {
    const choice = normalized[1];
    if (['wycisz', 'mute', 'off', 'wylacz'].includes(choice)) {
      return { command: 'voice_channel', argument: 'mute' };
    }
    if (['wlacz', 'unmute', 'on'].includes(choice)) {
      return { command: 'voice_channel', argument: 'unmute' };
    }
    return { command: 'voice_channel', argument: choice };
  }

  // dodaj adres <id> <adres> / dodaj telefon <id> <numer>
  if (verb === 'dodaj' && normalized[1] === 'adres' && tokens.length >= 4) {
    return {
      command: 'add_network_id',
      targetId: tokens[2].toLowerCase(),
      text: tokens[3],
    };
  }
  if (verb === 'dodaj' && normalized[1] === 'telefon' && tokens.length >= 4) {
    return {
      command: 'add_phone',
      targetId: tokens[2].toLowerCase(),
      text: joinPhoneTokens(tokens.slice(3)),
    };
  }
  // id telefon <numer> / id adres <adres> — własne ID lokalnego właściciela (owner/root u siebie)
  if (verb === 'id' && normalized[1] === 'telefon' && tokens.length >= 3) {
    return {
      command: 'set_own_phone',
      text: joinPhoneTokens(tokens.slice(2)),
    };
  }
  if (verb === 'id' && normalized[1] === 'adres' && tokens.length >= 3) {
    return { command: 'set_own_network_id', text: tokens[2] };
  }
  // dodaj <id> [nazwa] [znajomy|kontakt|zablokowany]
  if (verb === 'dodaj' && tokens.length >= 2) {
    const relationWords = {
      znajomy: 'friend',
      friend: 'friend',
      kontakt: 'acquaintance',
      acquaintance: 'acquaintance',
      zablokowany: 'blocked',
      blocked: 'blocked',
    };
    let nameTokens = tokens.slice(2);
    let relation = 'acquaintance';
    const last = normalizeCommandWord(nameTokens[nameTokens.length - 1]);
    if (nameTokens.length > 0 && relationWords[last]) {
      relation = relationWords[last];
      nameTokens = nameTokens.slice(0, -1);
    }
    return {
      command: 'add_user',
      targetId: tokens[1].toLowerCase(),
      text: nameTokens.join(' ') || tokens[1],
      argument: relation,
    };
  }
  if (verb === 'usun' && tokens.length >= 2) {
    return { command: 'remove_user', targetId: tokens[1].toLowerCase() };
  }
  if (verb === 'oznacz' && tokens.length >= 2) {
    return {
      command: 'set_dog_flag',
      targetId: tokens[1].toLowerCase(),
      argument: tokens[2] ?? null,
    };
  }
  if (verb === 'odznacz' && tokens.length >= 2) {
    return { command: 'clear_dog_flag', targetId: tokens[1].toLowerCase() };
  }

  if (['zadzwon', 'polacz', 'polacz2user', 'dzwon', 'c'].includes(verb)) {
    // "zadzwon do bakita", "zadzwon do +48 600 100 200",
    // "polacz 02:00:00:00:00:02", "polacz all/noone"
    const targetTokens = normalized[1] === 'do'
      ? tokens.slice(2)
      : tokens.slice(1);
    if (targetTokens.length === 0) {
      return { command: 'unknown', text: String(text).trim() };
    }
    const target = targetTokens[0].startsWith('+')
      ? joinPhoneTokens(targetTokens)
      : normalizeTarget(targetTokens[0]);
    return { command: 'call', targetId: target };
  }

  return { command: 'unknown', text: String(text).trim() };
}

export function helpText() {
  return [
    'Komendy:',
    '  ksiazka                       książka adresowa',
    '  zadzwon do <id|adres|numer>   połączenie ze znajomym',
    '  odbierz / odrzuc              akceptacja / odrzucenie',
    '  rozlacz                       zakończenie połączenia',
    '  mysl <tekst>                  myśl jako tekst, głos nadawcy',
    '  powiedz <tekst>               tekst mówiony po akceptacji',
    '  wiadomosc [do <cel>] <tekst>  wiadomość tekstowa do znajomego',
    '  dodaj adres <id> <adres>      podstawowy adres sieciowy',
    '  dodaj telefon <id> <numer>    opcjonalny numer telefonu',
    '  id telefon <numer>            własny opcjonalny numer',
    '  id adres <adres>              własny adres sieciowy',
    '  dodaj <id> [nazwa] [znajomy]  nowy kontakt (domyślnie disabled)',
    '  usun <id>                     usuń kontakt',
    '  kanal sluchawki|v2k           kanał głosu odbiorcy',
    '  kanal wycisz|wlacz            wyłącz/włącz kanał głosu',
    '  zgoda                         stan zgody na transmisje w tle',
    '  zgoda wlacz [rodzaj]          włącz automatyczne: kolejka/',
    '                                ponowna/telemetria/xcap',
    '  zgoda wylacz [rodzaj]         wyłącz (bez rodzaju: wszystko,',
    '                                czyści kolejkę myśli)',
    '  chatbot wlacz|wylacz|status   bot (nie człowiek), domyślnie off',
    '  chatbot <tekst>               pytanie do chatbota (bot)',
    '  wiadomosc do chatbota <tekst> to samo co chatbot <tekst>',
    '  rtt wlacz|wylacz|status       RTT: tekst na żywo, tylko po',
    '                                akceptacji, domyślnie off u obu',
    '  rtt <tekst>                   tekst RTT na żywo + newline',
    '  koniec                        wyjście',
  ].join('\n');
}
