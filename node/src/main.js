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
// Przykładowa książka pokazuje regułę ID: Armani ma tylko adres
// sieciowy MAC (bez telefonu), Bakita ma MAC i opcjonalny numer,
// Jan ma pager i jest domyślnie disabled, Ewa to kontakt bez
// prawa połączenia.

import { createInterface } from 'node:readline';

import {
  AddressBook, Relation, User, relationLabelPl,
} from './address-book.js';
import { helpText, parseCommand } from './commands.js';
import { Session } from './session.js';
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
    this.session = this.#newSession('bakita');
  }

  #newSession(peerSelector) {
    return new Session({
      book: this.book,
      peerSelector,
      transport: this.transport,
      synthesizer: this.synthesizer,
      voiceProfile: new SenderVoiceProfile(
        this.book.selfUser.id, this.book.selfUser.displayName,
      ),
      voiceRouter: this.router,
    });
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

  /** Wykonuje jedną komendę; zwraca false, gdy demo ma się skończyć. */
  run(line) {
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

function main() {
  const demo = new Demo();
  const args = process.argv.slice(2);
  console.log('Dyskretny komunikator (port Node, rdzeń bez sieci).');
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
        if (!demo.run(command)) break;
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
  rl.on('line', (line) => {
    let keepGoing = true;
    try {
      keepGoing = demo.run(line);
    } catch (error) {
      console.log(`Błąd: ${error.message}`);
    }
    if (!keepGoing) {
      rl.close();
      return;
    }
    rl.prompt();
  });
}

main();
