#!/usr/bin/env node
// CLI demo portu Node: przykładowa książka (Armani/Bakita/Ewa/Jan),
// komendy z argumentów albo REPL ze stdin. Bez sieci i audio
// sprzętowego — transport w pamięci pokazuje, co poszłoby do
// znajomego; syntezator to atrapa (FakeSynthesizer), nie klon głosu.
//
//   node src/main.js ksiazka
//   node src/main.js zadzwon do bakita
//   node src/main.js "mysl czesc; odbierz; rozlacz"
//   node src/main.js            (REPL, komenda koniec kończy)
//
// Przykładowa książka pokazuje regułę ID: przykładowy użytkownik
// Armani (lokalny właściciel, owner/root u siebie — każdy
// użytkownik u siebie jest takim „Armanim”, brak globalnego
// administratora i nikt z zewnątrz nie ma ROOT_PERMISSION
// w cudzym systemie) ma tylko adres sieciowy MAC (bez telefonu),
// Bakita ma MAC i opcjonalny numer, Jan ma pager i jest domyślnie
// disabled, Ewa to kontakt bez prawa połączenia.
//
// Bramka zgody nadawcy: jawne komendy zadzwon/mysl/wiadomosc to
// zgoda na tę jedną transmisję; automatyczne/w tle (kolejka
// myśli, ponowna wysyłka, telemetria, XCAP) są domyślnie
// wyłączone i włącza je komenda zgoda wlacz [rodzaj], a zgoda
// wylacz gasi je i czyści kolejkę myśli (sender-consent.js).
//
// Chatbot (chatbot.js): oznaczony bot, nie człowiek i nie
// znajomy, domyślnie wyłączony (chatbot wlacz|wylacz|status,
// chatbot <tekst>, wiadomosc do chatbota <tekst>). Backend ze
// środowiska: CHATBOT_BACKEND=deepseek|ollama|fake, klucz tylko
// z DEEPSEEK_API_KEY, model/endpoint DeepSeek i Ollamy
// konfigurowalne zmiennymi (patrz README). Pytanie dostaje token
// zgody na dokładnie tę treść do "chatbot"; bot nigdy nie pisze
// pierwszy, odpowiedź jest oznaczona i głosem systemowym.
//
// RTT (rtt.js): tekst na żywo znak po znaku, tylko w
// zaakceptowanym połączeniu ze znajomym, domyślnie wyłączony
// u obu stron (rtt wlacz|wylacz|status, rtt <tekst> = na żywo
// + newline). W demo włączenie symuluje też włączenie u
// rozmówcy (jak odbierz symuluje akceptację) i jest tak
// oznaczone w logu; prawdziwy rozmówca włącza RTT u siebie.

import { createInterface } from 'node:readline';

import {
  AddressBook, Relation, User, relationLabelPl,
} from './address-book.js';
import { Chatbot, createChatbotBackendFromEnv } from './chatbot.js';
import { helpText, parseCommand } from './commands.js';
import { SenderConsent } from './sender-consent.js';
import { Session } from './session.js';
import { Telemetry } from './telemetry.js';
import { InMemoryTransport } from './transport.js';
import { FakeSynthesizer, SenderVoiceProfile } from './voice.js';
import {
  HeadphoneChannel, V2KChannel, VoiceDeliveryRouter,
} from './voice-delivery.js';

function exampleBook() {
  const me = new User({
    id: 'armani',
    displayName: 'Armani',
    relation: Relation.SELF,
    enabled: true,
    networkId: '02:00:00:00:00:01',
    // bez telefonu: podstawowe ID to adres sieciowy
  });
  const book = new AddressBook(me);
  book.addUser(new User({
    id: 'bakita',
    displayName: 'Bakita',
    relation: Relation.FRIEND,
    enabled: true,
    networkId: '02:00:00:00:00:02',
    phone: '+48600100200', // przykładowy opcjonalny numer alternatywny
  }));
  book.addUser(new User({
    id: 'ewa',
    displayName: 'Ewa',
    relation: Relation.ACQUAINTANCE,
    enabled: true,
    networkId: '02:00:00:00:00:04',
  }));
  book.addUser(new User({
    id: 'jan',
    displayName: 'Jan',
    relation: Relation.FRIEND,
    // enabled domyślnie false: znajomy, ale wyłączony
    networkId: 'pager:1234567',
  }));
  return book;
}

class Demo {
  constructor() {
    this.book = exampleBook();
    this.router = new VoiceDeliveryRouter({
      headphones: new HeadphoneChannel((pcm) => {
        console.log(`  [słuchawki] ramka audio ${pcm.length} B`);
      }),
      v2k: new V2KChannel(null), // brak backendu: fallback na słuchawki
      preferred: 'headphones',
    });
    this.transport = new InMemoryTransport();
    this.synthesizer = new FakeSynthesizer();
    // Bramka zgody i telemetria współdzielone między sesjami:
    // przełączenie rozmówcy nie resetuje zgody ani jej nie włącza.
    // Telemetria startuje wyłączona; zgoda wlacz telemetria
    // włącza ją świadomie (rekordy lokalnie, do konsoli).
    this.consent = new SenderConsent();
    this.telemetry = new Telemetry({ enabled: false });
    // Chatbot: domyślnie wyłączony, włącza go lokalny właściciel
    // książki; backend ze środowiska (bez klucza niedostępny).
    this.chatbot = new Chatbot({
      backend: createChatbotBackendFromEnv(),
      consent: this.consent,
      ownerId: this.book.selfUser.id,
    });
    this.session = this.#newSession('bakita');
  }

  #newSession(peerSelector) {
    const session = new Session({
      book: this.book,
      peerSelector,
      transport: this.transport,
      synthesizer: this.synthesizer,
      voiceProfile: new SenderVoiceProfile(
        this.book.selfUser.id, this.book.selfUser.displayName,
      ),
      voiceRouter: this.router,
      telemetry: this.telemetry,
      consent: this.consent,
    });
    // Zegar sesji demo to czas rzeczywisty (timeouty i limit
    // tempa RTT 100 znaków/s); testy ustawiają setNow ręcznie.
    session.setNow(Date.now() / 1000);
    return session;
  }

  printRttStatus() {
    const status = this.session.rttStatus();
    console.log(
      `RTT: u Ciebie ${status.localEnabled ? 'WŁĄCZONY' : 'wyłączony'}`
      + `, u rozmówcy ${status.peerEnabled ? 'WŁĄCZONY' : 'wyłączony'}`
      + `, wysyłka ${status.canSend ? 'TAK' : 'NIE'}`
      + `, twoja linia: ${JSON.stringify(status.ownCurrent)}`
      + `, linia rozmówcy: ${JSON.stringify(status.current)}`
      + `, historia sesji: ${status.history.length} linii.`,
    );
  }

  printConsent() {
    const labels = {
      'queued-thought': 'kolejka myśli',
      retry: 'ponowna wysyłka',
      telemetry: 'telemetria',
      xcap: 'XCAP',
    };
    const { automatic } = this.consent.status();
    console.log(
      'Zgoda na transmisje automatyczne/w tle (jawne komendy '
      + 'zadzwon/mysl/wiadomosc zawsze są zgodą na tę jedną):',
    );
    for (const [kind, enabled] of Object.entries(automatic)) {
      console.log(`  ${labels[kind]}: ${enabled ? 'WŁĄCZONA' : 'wyłączona'}`);
    }
  }

  printBook() {
    const format = (user) => {
      const phone = user.phone ? ` telefon: ${user.phone}` : ' telefon: -';
      const network = ` adres sieciowy: ${user.networkId ?? '-'}`;
      return `  ${user.id.padEnd(10)} ${user.displayName.padEnd(10)} `
        + `${relationLabelPl(user.relation)}${network}${phone} `
        + `połączenie: ${user.canConnect ? 'TAK' : 'NIE'}`;
    };
    console.log(format(this.book.selfUser));
    for (const user of this.book.users.values()) console.log(format(user));
  }

  printChatbotStatus() {
    const status = this.chatbot.status();
    const { backend } = status;
    console.log(
      `${status.label}: ${status.enabled ? 'WŁĄCZONY' : 'wyłączony'}`
      + `, backend ${backend.name}`
      + `${backend.model ? ` (${backend.model})` : ''}`
      + `, ${backend.external ? 'zewnętrzny' : 'lokalny'}`
      + `, dostępny: ${backend.available ? 'TAK' : 'NIE'}`
      + `${backend.reason ? ` (${backend.reason})` : ''}`
      + `, historia sesji: ${status.historyLength}`
      + ', głos odpowiedzi: systemowy (nie sklonowany).',
    );
  }

  /** Wykonuje jedną komendę; zwraca false, gdy demo ma się skończyć. */
  async run(line) {
    this.session.setNow(Date.now() / 1000);
    const parsed = parseCommand(line);
    switch (parsed.command) {
      case 'quit':
        return false;
      case 'book':
        this.printBook();
        break;
      case 'exit_book':
        console.log('Wyszedłeś z książki.');
        break;
      case 'call': {
        const [friend] = this.book.resolveSelection(parsed.targetId);
        if (friend.id !== this.session.peerId) {
          this.session = this.#newSession(friend.id);
          console.log(`Rozmówca przełączony na: ${friend.id}.`);
        }
        this.session.initiateCall();
        console.log(
          `Dzwonię do ${friend.id}… czekam na akceptację `
          + '(w demo: komenda odbierz).',
        );
        break;
      }
      case 'accept': {
        // Demo: akceptacja drugiej strony (albo nasza, gdy przychodzące).
        const { callId } = this.session.call;
        if (callId && this.session.onAccept(callId)) {
          console.log('Połączenie zaakceptowane. Audio dozwolone.');
        } else {
          this.session.acceptCall();
          console.log('Połączenie zaakceptowane. Audio dozwolone.');
        }
        break;
      }
      case 'reject': {
        const { callId } = this.session.call;
        if (callId && this.session.onReject(callId)) {
          console.log('Rozmówca odrzucił. Stan: disabled.');
        } else {
          this.session.rejectCall();
          console.log('Odrzucono. Stan: disabled.');
        }
        break;
      }
      case 'end':
        this.session.endCall();
        console.log('Rozłączono. Stan: disabled.');
        break;
      case 'dnd':
        console.log(
          `DND: ${this.session.call.toggleDnd() ? 'włączone' : 'wyłączone'}`,
        );
        break;
      case 'thought': {
        const delivery = this.session.sendThought(parsed.text);
        if (delivery.status === 'queued') {
          console.log(`Myśl czeka w kolejce na akceptację: ${delivery.text}`);
        } else {
          console.log(`Myśl wypowiedziana (${delivery.mode}): ${delivery.text}`);
        }
        break;
      }
      case 'say':
        if (!this.session.audioAllowed) {
          console.log(
            'Brak zaakceptowanego połączenia. Najpierw zadzwon do '
            + `${this.session.peerId} i poczekaj na akceptację.`,
          );
        } else {
          const delivery = this.session.sendThought(parsed.text);
          console.log(`Ty (${delivery.mode}): ${parsed.text}`);
        }
        break;
      case 'text': {
        if (parsed.targetId
            && this.book.resolveUser(parsed.targetId)?.id
              !== this.session.peerId) {
          const friend = this.book.requireFriend(parsed.targetId);
          console.log(
            `Wysłano wiadomość do ${friend.id} (demo, transport `
            + `w pamięci): ${parsed.text}`,
          );
        } else {
          this.session.sendTextMessage(parsed.text);
          console.log(
            `Wysłano wiadomość do ${this.session.peerId}: ${parsed.text}`,
          );
        }
        break;
      }
      case 'add_network_id': {
        const user = this.book.setNetworkId(parsed.targetId, parsed.text);
        console.log(`Adres sieciowy ${user.id}: ${user.networkId}`);
        break;
      }
      case 'add_phone': {
        const user = this.book.setPhone(parsed.targetId, parsed.text);
        console.log(`Telefon (alternatywne ID) ${user.id}: ${user.phone}`);
        break;
      }
      case 'set_own_phone': {
        const user = this.book.setPhone(this.book.selfUser.id, parsed.text);
        console.log(`Twój telefon (alternatywne ID): ${user.phone}`);
        break;
      }
      case 'set_own_network_id': {
        const user = this.book.setNetworkId(
          this.book.selfUser.id, parsed.text,
        );
        console.log(`Twój adres sieciowy: ${user.networkId}`);
        break;
      }
      case 'add_user': {
        const user = this.book.addUser(new User({
          id: parsed.targetId,
          displayName: parsed.text,
          relation: parsed.argument,
          // enabled domyślnie false, także dla znajomego
        }));
        console.log(
          `Dodano ${user.id} (${relationLabelPl(user.relation)}, disabled).`,
        );
        break;
      }
      case 'remove_user': {
        const user = this.book.removeUser(parsed.targetId);
        console.log(`Usunięto ${user.id} z książki.`);
        break;
      }
      case 'set_dog_flag': {
        const distance = parsed.argument ? Number(parsed.argument) : null;
        const user = this.book.setDogFlag(parsed.targetId, true, distance);
        console.log(
          `Oznaczono ${user.id} flagą psów Przypała `
          + `(${user.alertDistanceM} m).`,
        );
        break;
      }
      case 'clear_dog_flag': {
        const user = this.book.setDogFlag(parsed.targetId, false);
        console.log(`Zdjęto flagę psów z ${user.id}.`);
        break;
      }
      case 'consent': {
        if (parsed.argument === 'enable') {
          const enabled = this.consent.enable(parsed.text ?? 'all');
          if (enabled.includes('telemetry')) this.telemetry.enabled = true;
          console.log(
            `Zgoda włączona: ${enabled.join(', ')}. `
            + 'Transmisje automatyczne tego rodzaju mogą wychodzić.',
          );
        } else if (parsed.argument === 'disable') {
          const queuedBefore = this.session.thoughts.pending;
          const rttWasEnabled = this.session.rttStatus().localEnabled;
          const { disabled } = this.consent.disable(parsed.text ?? 'all');
          if (rttWasEnabled && !parsed.text) {
            console.log('RTT wyłączony i wyczyszczony (zgoda wylacz).');
          }
          if (disabled.includes('telemetry')) {
            this.telemetry.enabled = false;
          }
          const cleared = queuedBefore - this.session.thoughts.pending;
          console.log(
            `Zgoda wyłączona: ${disabled.join(', ')}. `
            + (cleared > 0
              ? `Kolejka myśli wyczyszczona (${cleared}). `
              : '')
            + 'Nic nie wznowi się po cichu.',
          );
        }
        this.printConsent();
        break;
      }
      case 'chatbot': {
        if (parsed.argument === 'enable') {
          const { warning } = this.chatbot.enable(this.book.selfUser.id);
          console.log(warning);
        } else if (parsed.argument === 'disable') {
          const { cleared } = this.chatbot.disable(this.book.selfUser.id);
          console.log(
            'Chatbot wyłączony; historia sesji wyczyszczona'
            + `${cleared > 0 ? ` (${cleared})` : ''}.`,
          );
        }
        this.printChatbotStatus();
        break;
      }
      case 'rtt': {
        if (parsed.argument === 'enable') {
          this.session.setRttEnabled(true);
          // Demo: druga strona też włącza RTT u siebie (jak
          // odbierz symuluje akceptację); w prawdziwej sesji
          // rozmówca robi to własną komendą rtt wlacz.
          this.session.onRttState(true);
          console.log(
            'RTT włączony (demo: rozmówca też włączył u siebie). '
            + 'Pisz: rtt <tekst>.',
          );
        } else if (parsed.argument === 'disable') {
          this.session.setRttEnabled(false);
          console.log(
            'RTT wyłączony; bieżący tekst i historia wyczyszczone.',
          );
        }
        this.printRttStatus();
        break;
      }
      case 'rtt_send': {
        const frames = this.session.sendRttText(parsed.text);
        this.session.sendRttNewline();
        console.log(
          `RTT na żywo do ${this.session.peerId}: ${parsed.text} `
          + `(ramek insert: ${frames.length} + newline)`,
        );
        break;
      }
      case 'chatbot_ask': {
        // Jawna komenda użytkownika = token zgody na dokładnie
        // tę treść do odbiorcy "chatbot"; bez włączenia/dostępnego
        // backendu ask blokuje i nic nie wychodzi.
        const token = this.consent.grantExplicit('text', {
          recipientId: 'chatbot',
          text: parsed.text,
        });
        try {
          const reply = await this.chatbot.ask(parsed.text, { token });
          console.log(`[${reply.label}] ${reply.text}`);
        } catch (error) {
          this.consent.revoke(token); // zużyty token: revoke to no-op
          throw error;
        }
        break;
      }
      case 'voice_channel': {
        if (parsed.argument === 'mute') {
          this.router.setEnabled(this.router.preferred, false);
          console.log('Kanał głosu wyłączony/wyciszony przez odbiorcę.');
        } else if (parsed.argument === 'unmute') {
          this.router.setEnabled(this.router.preferred, true);
          console.log('Kanał głosu włączony.');
        } else {
          this.router.select(parsed.argument);
          console.log('Kanał głosu odbiorcy zmieniony.');
          if (this.router.preferred === 'v2k'
              && !this.router.preferredAvailable) {
            console.log(
              'Uwaga: brak backendu V2K (prototyp nie zawiera nadajnika); '
              + 'dostarczenie wróci na słuchawki.',
            );
          }
        }
        console.log(
          `Kanał: ${this.router.preferred}, `
          + `${this.router.preferredEnabled ? 'włączony' : 'wyciszony'}.`,
        );
        break;
      }
      default:
        if (parsed.text) {
          console.log(`Nieznana komenda: ${JSON.stringify(parsed.text)}`);
          console.log(helpText());
        }
    }
    return true;
  }
}

async function main() {
  const demo = new Demo();
  const args = process.argv.slice(2);
  console.log('Dyskretny komunikator (port Node; sieć tylko chatbot po włączeniu i pytaniu).');
  console.log('Rozmówca (znajomy): bakita. Stan: disabled.');

  if (args.length > 0) {
    if (args[0] === '--help' || args[0] === '-h') {
      console.log(helpText());
      return;
    }
    // Jedna komenda z argumentów; kilka komend rozdziel średnikiem:
    // node src/main.js "mysl czesc; odbierz; rozlacz"
    const commands = args.join(' ').split(';').map((part) => part.trim())
      .filter(Boolean);
    for (const command of commands) {
      try {
        if (!await demo.run(command)) break;
      } catch (error) {
        console.error(`Błąd: ${error.message}`);
        process.exitCode = 1;
        break;
      }
    }
    return;
  }

  console.log(helpText());
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  rl.setPrompt('> ');
  rl.prompt();
  rl.on('line', async (line) => {
    rl.pause(); // komendy po kolei, także async chatbot
    let keepGoing = true;
    try {
      keepGoing = await demo.run(line);
    } catch (error) {
      console.log(`Błąd: ${error.message}`);
    }
    if (!keepGoing) {
      rl.close();
      return;
    }
    rl.resume();
    rl.prompt();
  });
}

main();
