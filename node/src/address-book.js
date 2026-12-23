// Książka adresowa: połączenie tylko ze znajomym (friend+enabled),
// domyślnie każdy jest wyłączony (disabled). Odpowiednik reguł
// z communicator.py (UserProfile/AddressBook) i rust/src/address_book.rs,
// z regułą ID z 2026-12-23:
//
//   - podstawowe ID (networkId) to adres sieciowy (MAC/IP/pager/...),
//     konto działa bez telefonu, jak pager bez numeru;
//   - phone to opcjonalne alternatywne ID (E.164): rozpoznawanie
//     i łączenie po numerze działa tak samo jak po adresie sieciowym,
//     ale numer nigdy nie zastępuje adresu i sam nie daje prawa
//     połączenia obcemu (friend+enabled bez zmian).
//
// Obcy nie ingeruje w cudzą książkę: protokół nie ma zdalnych komend
// administracyjnych, a wpis w cudzej książce nie daje żadnej władzy.
// Właściciel książki (selfUser) to lokalny owner/root własnego
// systemu: każdy użytkownik u siebie jest takim „Armanim”, brak
// globalnego administratora i nikt z zewnątrz nie ma
// ROOT_PERMISSION w cudzym systemie.

import {
  detectSatelliteNetwork,
  isPrimaryNetworkId,
  normalizeNetworkId,
  normalizePhoneNumber,
} from './network-id.js';

export const Relation = Object.freeze({
  FRIEND: 'friend',
  ACQUAINTANCE: 'acquaintance',
  BLOCKED: 'blocked',
  SELF: 'self',
});

export function relationLabelPl(relation) {
  switch (relation) {
    case Relation.FRIEND: return 'znajomy';
    case Relation.BLOCKED: return 'zablokowany';
    case Relation.SELF: return 'ja';
    default: return 'kontakt (bez połączenia)';
  }
}

export const USER_ALL = 'all'; // wszyscy aktywni znajomi
export const USER_NOONE = 'noone'; // nikt
// Chatbot (chatbot.js) to oznaczony bot, nie człowiek i nie
// znajomy: id jest zarezerwowane, żeby nie dało się dodać bota
// do książki ani podszyć się pod niego jako kontakt.
export const USER_CHATBOT = 'chatbot';
export const RESERVED_USER_IDS = Object.freeze([
  USER_ALL, USER_NOONE, USER_CHATBOT,
]);

const USER_ID_RE = /^[a-z0-9][a-z0-9_-]{0,15}$/;

export class User {
  /**
   * @param {object} options
   * @param {string} options.id małe litery, cyfry, '-' i '_', maks. 16 znaków
   * @param {string} [options.displayName]
   * @param {string} [options.relation] friend/acquaintance/blocked/self
   * @param {boolean} [options.enabled] domyślnie false (każdy disabled)
   * @param {string|null} [options.networkId] podstawowy adres sieciowy;
   *   zapis phone:/msisdn: jest migrowany do pola phone (jak w Pythonie
   *   po regule ID), bo telefon nie jest podstawowym ID
   * @param {string|null} [options.phone] opcjonalny numer alternatywny
   * @param {boolean} [options.dogFlag] flaga psów Przypała
   * @param {number} [options.alertDistanceM] dystans alertu Przypała
   */
  constructor({
    id,
    displayName,
    relation = Relation.ACQUAINTANCE,
    enabled = false,
    networkId = null,
    phone = null,
    dogFlag = false,
    alertDistanceM = 250,
  } = {}) {
    const normalizedId = String(id ?? '').toLowerCase();
    if (!USER_ID_RE.test(normalizedId)) {
      throw new Error(
        `Nieprawidłowe id użytkownika: ${JSON.stringify(id)}. Dozwolone są `
        + "małe litery, cyfry, '-' i '_', maks. 16 znaków.",
      );
    }
    if (!Object.values(Relation).includes(relation)) {
      throw new Error(`Nieznana relacja użytkownika ${normalizedId}: ${relation}.`);
    }
    if (!(alertDistanceM > 0)) {
      throw new Error(
        `Dystans powiadomienia użytkownika ${normalizedId} musi być `
        + `dodatni: ${alertDistanceM}.`,
      );
    }
    this.id = normalizedId;
    this.displayName = displayName ? String(displayName) : normalizedId;
    this.relation = relation;
    this.enabled = Boolean(enabled);
    this.dogFlag = Boolean(dogFlag);
    this.alertDistanceM = alertDistanceM;

    this.phone = phone ? normalizePhoneNumber(phone) : null;
    this.networkId = null;
    if (networkId) {
      const canonical = normalizeNetworkId(networkId);
      if (!isPrimaryNetworkId(canonical)) {
        // Migracja: stary zapis networkId=phone:+48... trafia do phone,
        // a podstawowe ID zostaje puste, dopóki nie podasz adresu sieciowego.
        const migrated = normalizePhoneNumber(canonical);
        if (this.phone && this.phone !== migrated) {
          throw new Error(
            `Użytkownik ${normalizedId} ma dwa różne numery telefonu: `
            + `${this.phone} i ${migrated} (z networkId).`,
          );
        }
        this.phone = migrated;
      } else {
        this.networkId = canonical;
      }
    }
  }

  /** Reguła nadrzędna: łączyć się może tylko friend+enabled. */
  get canConnect() {
    return this.relation === Relation.FRIEND && this.enabled;
  }

  toJSON() {
    const data = { id: this.id, displayName: this.displayName };
    if (this.relation !== Relation.SELF) data.relation = this.relation;
    data.enabled = this.enabled;
    if (this.networkId) data.networkId = this.networkId;
    if (this.phone) data.phone = this.phone;
    if (this.dogFlag) {
      data.dogFlag = true;
      data.alertDistanceM = this.alertDistanceM;
    }
    return data;
  }

  static fromJSON(data, { isSelf = false } = {}) {
    if (!data || typeof data !== 'object' || !data.id) {
      throw new Error("Każdy użytkownik musi mieć pole 'id'.");
    }
    const relation = isSelf
      ? Relation.SELF
      : String(data.relation ?? Relation.ACQUAINTANCE).toLowerCase();
    if (!isSelf && relation === Relation.SELF) {
      throw new Error(
        "relation='self' jest zarezerwowane dla właściciela książki adresowej.",
      );
    }
    return new User({
      id: data.id,
      displayName: data.displayName ?? data.display_name,
      relation,
      enabled: data.enabled ?? false,
      networkId: data.networkId ?? data.network_id ?? null,
      phone: data.phone ?? null,
      dogFlag: data.dogFlag ?? data.dog_flag ?? false,
      alertDistanceM: data.alertDistanceM ?? data.alert_distance_m ?? 250,
    });
  }
}

export class AddressBook {
  /**
   * @param {User} selfUser właściciel książki (relation wymuszone na self)
   * @param {User[]} [users] kontakty; unikalność networkId i telefonu
   *   jest sprawdzana od razu, także względem właściciela
   */
  constructor(selfUser, users = []) {
    if (!(selfUser instanceof User)) {
      throw new Error('Książka adresowa wymaga właściciela (selfUser).');
    }
    selfUser.relation = Relation.SELF;
    this.selfUser = selfUser;
    this.users = new Map();
    for (const user of users) this.addUser(user);
  }

  static fromJSON(data) {
    if (!data || typeof data !== 'object' || !data.self) {
      throw new Error("Książka adresowa musi mieć pole 'self'.");
    }
    const selfUser = User.fromJSON(data.self, { isSelf: true });
    const book = new AddressBook(selfUser);
    for (const entry of data.users ?? []) {
      book.addUser(User.fromJSON(entry));
    }
    return book;
  }

  toJSON() {
    return {
      self: this.selfUser.toJSON(),
      users: [...this.users.values()].map((user) => user.toJSON()),
    };
  }

  get(id) {
    return this.users.get(String(id).toLowerCase()) ?? null;
  }

  /** Właściciel albo kontakt o danym id; null, gdy brak. */
  getAny(id) {
    const key = String(id).toLowerCase();
    if (key === this.selfUser.id) return this.selfUser;
    return this.get(key);
  }

  canConnect(id) {
    const user = this.get(id);
    return Boolean(user && user.canConnect);
  }

  friends() {
    return [...this.users.values()].filter((user) => user.canConnect);
  }

  addUser(user, { replace = false } = {}) {
    if (!(user instanceof User)) {
      throw new Error('addUser oczekuje obiektu User.');
    }
    if (RESERVED_USER_IDS.includes(user.id)) {
      throw new Error(
        `Id '${user.id}' jest zarezerwowane: all = wszyscy, `
        + 'noone = nikt, chatbot = bot (nie człowiek i nie znajomy). '
        + 'Wybierz inne id użytkownika.',
      );
    }
    if (user.id === this.selfUser.id) {
      throw new Error(
        'Nie można dodać właściciela książki adresowej jako kontaktu.',
      );
    }
    if (user.relation === Relation.SELF) {
      throw new Error("Kontakt nie może mieć relation='self'.");
    }
    if (this.users.has(user.id) && !replace) {
      throw new Error(
        `Użytkownik '${user.id}' już istnieje w książce adresowej.`,
      );
    }
    this.#validateUnique(user, replace ? user.id : null);
    this.users.set(user.id, user);
    return user;
  }

  removeUser(id) {
    const key = String(id).toLowerCase();
    if (key === this.selfUser.id) {
      throw new Error('Nie można usunąć właściciela książki adresowej.');
    }
    const user = this.users.get(key);
    if (!user) {
      throw new Error(`Użytkownik '${key}' nie istnieje w książce adresowej.`);
    }
    this.users.delete(key);
    return user;
  }

  /**
   * Ustawia podstawowy adres sieciowy właściciela albo kontaktu
   * (null czyści). phone:/msisdn: jest odrzucane — numer telefonu
   * to alternatywne ID i ustawia się go przez setPhone.
   */
  setNetworkId(userId, networkId) {
    const user = this.#requireAny(userId);
    let canonical = null;
    if (networkId) {
      canonical = normalizeNetworkId(networkId);
      if (!isPrimaryNetworkId(canonical)) {
        throw new Error(
          `Numer telefonu (${canonical}) nie jest podstawowym adresem `
          + 'sieciowym. Ustaw go jako alternatywne ID: '
          + `dodaj telefon ${user.id} <numer>.`,
        );
      }
    }
    const previous = user.networkId;
    user.networkId = canonical;
    try {
      this.#validateUnique(user, user.id);
    } catch (error) {
      user.networkId = previous;
      throw error;
    }
    return user;
  }

  /**
   * Ustawia opcjonalny numer telefonu (alternatywne ID) właściciela
   * albo kontaktu; null czyści. Numer nie zastępuje adresu sieciowego.
   */
  setPhone(userId, phone) {
    const user = this.#requireAny(userId);
    const normalized = phone ? normalizePhoneNumber(phone) : null;
    const previous = user.phone;
    user.phone = normalized;
    try {
      this.#validateUnique(user, user.id);
    } catch (error) {
      user.phone = previous;
      throw error;
    }
    return user;
  }

  setRelation(userId, relation) {
    const user = this.get(userId);
    if (!user) {
      throw new Error(
        `Użytkownik '${String(userId).toLowerCase()}' nie istnieje `
        + 'w książce adresowej.',
      );
    }
    if (relation === Relation.SELF) {
      throw new Error("Kontakt nie może mieć relation='self'.");
    }
    if (!Object.values(Relation).includes(relation)) {
      throw new Error(`Nieznana relacja: ${relation}.`);
    }
    user.relation = relation;
    return user;
  }

  setEnabled(userId, enabled) {
    const user = this.#requireAny(userId);
    user.enabled = Boolean(enabled);
    return user;
  }

  /** Flaga psów Przypała; właściciel oznacza dowolny kontakt u siebie. */
  setDogFlag(userId, flagged = true, alertDistanceM = null) {
    const user = this.get(userId);
    if (!user) {
      throw new Error(
        `Użytkownik '${String(userId).toLowerCase()}' nie istnieje `
        + 'w książce adresowej.',
      );
    }
    if (alertDistanceM !== null && !(alertDistanceM > 0)) {
      throw new Error(`Dystans alertu musi być dodatni: ${alertDistanceM}.`);
    }
    user.dogFlag = Boolean(flagged);
    if (alertDistanceM !== null) user.alertDistanceM = alertDistanceM;
    return user;
  }

  /**
   * Rozpoznaje użytkownika (właściciela albo kontakt) po adresie
   * sieciowym. Zapis phone:/msisdn: rozpoznaje po numerze telefonu,
   * tak samo jak findByPhone. Zwraca null, gdy adresu nie ma w książce.
   */
  findByNetworkId(value) {
    const canonical = normalizeNetworkId(value);
    if (!isPrimaryNetworkId(canonical)) {
      return this.findByPhone(canonical);
    }
    for (const user of [this.selfUser, ...this.users.values()]) {
      if (user.networkId === canonical) return user;
    }
    return null;
  }

  /** Rozpoznaje użytkownika po numerze telefonu (E.164, 9 cyfr, phone:). */
  findByPhone(value) {
    const phone = normalizePhoneNumber(value);
    for (const user of [this.selfUser, ...this.users.values()]) {
      if (user.phone === phone) return user;
    }
    return null;
  }

  /**
   * Rozwiązuje selektor na jednego użytkownika książki: id, adres
   * sieciowy (MAC/IP/pager:/imsi:/...) albo numer telefonu
   * (+48..., 9 cyfr, phone:/msisdn:). Zwraca null dla all/noone
   * i nieznanego selektora; nieprawidłowy adres/numer zgłasza Error.
   */
  resolveUser(selector) {
    const raw = String(selector ?? '').trim();
    if (!raw) return null;
    const lowered = raw.toLowerCase();
    if (lowered === USER_ALL || lowered === USER_NOONE) return null;
    const byId = this.getAny(lowered);
    if (byId) return byId;
    // Goły numer satelitarny (+8816...) to podstawowe ID satphone:,
    // nie alternatywny telefon — szukamy po adresie sieciowym,
    // jak w Pythonie (_find_by_selector najpierw network_id).
    if (raw.startsWith('+') && detectSatelliteNetwork(raw)) {
      return this.findByNetworkId(raw);
    }
    if (/^(?:phone|msisdn)[:=]/i.test(raw) || raw.startsWith('+')
        || /^\d{9}$/.test(raw.replace(/[\s\-()]/g, ''))) {
      return this.findByPhone(raw);
    }
    // Gołe słowo to id użytkownika: nieznane id zwraca null,
    // a nie błąd formatu adresu sieciowego.
    if (/^[a-z0-9][a-z0-9_-]*$/i.test(raw)) return null;
    return this.findByNetworkId(raw);
  }

  /**
   * Zwraca znajomego albo odmawia — obcy nie może się połączyć.
   * Selektor: id, adres sieciowy albo numer telefonu. Sam numer
   * nie daje prawa połączenia: liczy się friend+enabled w książce.
   */
  requireFriend(selector) {
    const user = this.resolveUser(selector);
    if (!user) {
      throw new Error(
        `Brak połączenia: '${selector}' nie jest zdefiniowany `
        + 'w książce adresowej.',
      );
    }
    if (user.id === this.selfUser.id) {
      throw new Error('Brak połączenia: nie możesz połączyć się sam ze sobą.');
    }
    if (user.relation !== Relation.FRIEND) {
      throw new Error(
        `Brak połączenia: użytkownik '${user.id}' nie jest oznaczony `
        + `jako znajomy (relation=${user.relation}).`,
      );
    }
    if (!user.enabled) {
      throw new Error(
        `Brak połączenia: znajomy '${user.id}' jest wyłączony (enabled=false).`,
      );
    }
    return user;
  }

  /**
   * Rozwija selektor na listę znajomych:
   *   "all"   -> wszyscy aktywni znajomi,
   *   "noone" -> pusta lista,
   *   id / adres sieciowy / numer telefonu -> jeden znajomy
   *   (reguła książki adresowej, requireFriend).
   */
  resolveSelection(selector) {
    const lowered = String(selector ?? '').trim().toLowerCase();
    if (lowered === USER_ALL) return this.friends();
    if (lowered === USER_NOONE) return [];
    return [this.requireFriend(selector)];
  }

  #requireAny(userId) {
    const user = this.getAny(userId);
    if (!user) {
      throw new Error(
        `Użytkownik '${String(userId).toLowerCase()}' nie istnieje `
        + 'w książce adresowej.',
      );
    }
    return user;
  }

  // Unikalność podstawowego adresu i numeru telefonu w całej książce
  // (właściciel + kontakty). ignoreId pomija samego użytkownika
  // przy zmianie jego własnego adresu/numeru.
  #validateUnique(candidate, ignoreId) {
    for (const user of [this.selfUser, ...this.users.values()]) {
      if (user.id === ignoreId || user === candidate) continue;
      if (candidate.networkId && user.networkId === candidate.networkId) {
        throw new Error(
          `Adres sieciowy ${candidate.networkId} jest przypisany do dwóch `
          + `użytkowników: ${user.id} i ${candidate.id}. `
          + 'Adres musi być unikalny.',
        );
      }
      if (candidate.phone && user.phone === candidate.phone) {
        throw new Error(
          `Numer telefonu ${candidate.phone} jest przypisany do dwóch `
          + `użytkowników: ${user.id} i ${candidate.id}. `
          + 'Numer musi być unikalny w książce.',
        );
      }
    }
  }
}
