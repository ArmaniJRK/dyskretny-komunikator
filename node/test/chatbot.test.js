// Chatbot (chatbot.js): oznaczony bot, nie człowiek i nie
// znajomy; domyślnie wyłączony, włącza tylko lokalny właściciel,
// rozmowa tylko z inicjatywy użytkownika (ask z tokenem zgody
// na dokładnie tę treść do "chatbot"), bot nigdy nie pisze
// pierwszy, brak dostępu do książki/lokalizacji/innych rozmów,
// historia tylko w sesji i czyszczona przy wyłączeniu, odpowiedź
// oznaczona, głos systemowy. Backend fałszywy i atrapy fetch —
// zero sieci w testach. Uruchomienie: cd node && node --test

import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  AddressBook,
  CHATBOT_ID,
  CHATBOT_LABEL,
  Chatbot,
  DeepSeekChatbotBackend,
  FakeChatbotBackend,
  MAX_CHATBOT_CHARS,
  OllamaChatbotBackend,
  Relation,
  SenderConsent,
  User,
  createChatbotBackendFromEnv,
  helpText,
  parseCommand,
} from '../src/index.js';

const OWNER = 'armani';

function setup({ backend = new FakeChatbotBackend(), consent } = {}) {
  const gate = consent ?? new SenderConsent();
  const chatbot = new Chatbot({ backend, consent: gate, ownerId: OWNER });
  const tokenFor = (text) => gate.grantExplicit('text', {
    recipientId: CHATBOT_ID, text,
  });
  return { chatbot, backend, consent: gate, tokenFor };
}

test('chatbot: domyślnie wyłączony, oznaczony bot, nie pisze pierwszy', async () => {
  const { chatbot, backend, tokenFor } = setup();
  assert.equal(chatbot.id, 'chatbot');
  assert.equal(chatbot.label, 'Chatbot (bot, nie człowiek)');
  assert.equal(chatbot.enabled, false);
  assert.deepEqual(chatbot.identity, {
    id: 'chatbot',
    label: CHATBOT_LABEL,
    isBot: true,
    isHuman: false,
    relation: 'bot',
    voice: 'system_tts',
  });
  // Brak API inicjowania: bot nie ma jak napisać/ zadzwonić pierwszy.
  for (const method of ['send', 'sendMessage', 'call', 'initiate',
    'initiateCall', 'onMessage', 'notify', 'start']) {
    assert.equal(chatbot[method], undefined, method);
  }
  // Status i włączenie nic nie wysyłają do backendu.
  chatbot.status();
  assert.deepEqual(backend.calls, []);
  await assert.rejects(
    () => chatbot.ask('cześć', { token: tokenFor('cześć') }),
    /Chatbot jest wyłączony/,
  );
  assert.deepEqual(backend.calls, []);

  const { warning } = chatbot.enable(OWNER);
  assert.match(warning, /bot, nie człowiek/);
  assert.match(warning, /zostaje na urządzeniu/); // fake = lokalny
  assert.match(warning, /nigdy nie pisze ani nie dzwoni pierwszy/);
  assert.deepEqual(backend.calls, []); // włączenie nie pisze pierwsze
});

test('chatbot: włącza/wyłącza tylko lokalny właściciel', () => {
  const { chatbot } = setup();
  assert.throws(() => chatbot.enable('bakita'), /tylko lokalny właściciel/);
  assert.throws(() => chatbot.enable(), /tylko lokalny właściciel/);
  assert.equal(chatbot.enabled, false);
  chatbot.enable(OWNER);
  assert.equal(chatbot.enabled, true);
  assert.throws(() => chatbot.disable('bakita'), /tylko lokalny właściciel/);
  assert.equal(chatbot.enabled, true);
  chatbot.disable(OWNER);
  assert.equal(chatbot.enabled, false);
});

test('chatbot: odpowiedź oznaczona jako bot, głos systemowy, historia sesji', async () => {
  const backend = new FakeChatbotBackend({ reply: 'Odpowiedź bota.' });
  const { chatbot, tokenFor } = setup({ backend });
  chatbot.enable(OWNER);

  const reply = await chatbot.ask('pytanie użytkownika', {
    token: tokenFor('pytanie użytkownika'),
  });
  assert.equal(reply.from, 'chatbot');
  assert.equal(reply.senderId, 'chatbot');
  assert.equal(reply.label, CHATBOT_LABEL);
  assert.equal(reply.isBot, true);
  assert.equal(reply.isHuman, false);
  assert.equal(reply.text, 'Odpowiedź bota.');
  assert.equal(reply.voice, 'system_tts'); // nie sklonowany głos
  assert.equal(reply.backend.kind, 'fake');

  // Do backendu idzie tylko prompt systemowy + historia tej sesji
  // + bieżący tekst: bez książki, lokalizacji, innych rozmów, ID.
  assert.equal(backend.calls.length, 1);
  const [messages] = backend.calls;
  assert.deepEqual(messages.map((m) => m.role), ['system', 'user']);
  assert.match(messages[0].content, /botem, nie człowiekiem/);
  assert.match(messages[0].content, /Nie masz dostępu do książki/);
  assert.equal(messages[1].content, 'pytanie użytkownika');
  assert.equal(JSON.stringify(messages).includes(OWNER), false);

  await chatbot.ask('drugie pytanie', { token: tokenFor('drugie pytanie') });
  assert.deepEqual(
    backend.calls[1].map((m) => m.role),
    ['system', 'user', 'assistant', 'user'],
  );
  assert.equal(chatbot.history().length, 4);
  assert.equal(chatbot.status().historyLength, 4);
});

test('chatbot: zgoda blokuje bez tokenu i przy innej treści/odbiorcy', async () => {
  const { chatbot, backend, consent, tokenFor } = setup();
  chatbot.enable(OWNER);

  await assert.rejects(() => chatbot.ask('cześć'), /Brak zgody nadawcy/);
  await assert.rejects(
    () => chatbot.ask('cześć', { token: null }),
    /dokładnie tę treść/,
  );
  // Token na inną treść, innego odbiorcę i token niezwiązany:
  await assert.rejects(
    () => chatbot.ask('cześć', { token: tokenFor('inna treść') }),
    /Brak zgody nadawcy/,
  );
  const friendToken = consent.grantExplicit('text', {
    recipientId: 'bakita', text: 'cześć',
  });
  await assert.rejects(
    () => chatbot.ask('cześć', { token: friendToken }),
    /Brak zgody nadawcy/,
  );
  const unbound = consent.grantExplicit('text');
  await assert.rejects(
    () => chatbot.ask('cześć', { token: unbound }),
    /Brak zgody nadawcy/,
  );
  assert.deepEqual(backend.calls, []); // nic nie wyszło do backendu

  // Właściwy token przechodzi raz; drugi raz już nie.
  const token = tokenFor('cześć');
  await chatbot.ask('cześć', { token });
  assert.equal(backend.calls.length, 1);
  await assert.rejects(
    () => chatbot.ask('cześć', { token }),
    /Brak zgody nadawcy/,
  );
  assert.equal(backend.calls.length, 1);
});

test('chatbot: historia czyszczona przy wyłączeniu, bez wznowienia', async () => {
  const { chatbot, backend, tokenFor } = setup();
  chatbot.enable(OWNER);
  await chatbot.ask('pierwsze', { token: tokenFor('pierwsze') });
  assert.equal(chatbot.history().length, 2);

  const { cleared } = chatbot.disable(OWNER);
  assert.equal(cleared, 2);
  assert.deepEqual(chatbot.history(), []);
  assert.equal(chatbot.status().historyLength, 0);

  chatbot.enable(OWNER);
  await chatbot.ask('po ponownym włączeniu', {
    token: tokenFor('po ponownym włączeniu'),
  });
  // Nowa sesja: backend widzi tylko nowe pytanie, bez starej historii.
  const last = backend.calls.at(-1);
  assert.deepEqual(last.map((m) => m.role), ['system', 'user']);
  assert.equal(last[1].content, 'po ponownym włączeniu');
});

test('chatbot: limit 1000 znaków i pusty tekst', async () => {
  const { chatbot, backend, tokenFor } = setup();
  chatbot.enable(OWNER);
  const tooLong = 'a'.repeat(MAX_CHATBOT_CHARS + 1);
  await assert.rejects(
    () => chatbot.ask(tooLong, { token: tokenFor(tooLong) }),
    /za długa \(maks\. 1000 znaków\)/,
  );
  await assert.rejects(
    () => chatbot.ask('   ', { token: tokenFor('') }),
    /Pusta wiadomość/,
  );
  assert.deepEqual(backend.calls, []);
  const exactly = 'b'.repeat(MAX_CHATBOT_CHARS);
  const reply = await chatbot.ask(exactly, { token: tokenFor(exactly) });
  assert.equal(reply.isBot, true);
});

test('chatbot: bez klucza DeepSeek niedostępny z jasnym powodem', async () => {
  let fetchCalls = 0;
  const backend = new DeepSeekChatbotBackend({
    environ: {},
    fetchImpl: async () => { fetchCalls += 1; throw new Error('sieć!'); },
  });
  assert.equal(backend.available, false);
  assert.match(backend.reason, /DEEPSEEK_API_KEY/);
  assert.equal(backend.model, 'deepseek-chat');
  assert.equal(
    backend.status().endpoint,
    'https://api.deepseek.com/chat/completions',
  );

  const { chatbot, tokenFor } = setup({ backend });
  const { warning } = chatbot.enable(OWNER);
  assert.match(warning, /zewnętrznego dostawcy API/);
  assert.match(warning, /Backend niedostępny: brak klucza API/);
  await assert.rejects(
    () => chatbot.ask('cześć', { token: tokenFor('cześć') }),
    /Chatbot niedostępny: brak klucza API.*DEEPSEEK_API_KEY/,
  );
  assert.equal(fetchCalls, 0); // bez klucza zero wywołań sieci
  assert.equal(chatbot.status().available, false);
});

test('DeepSeek: klucz tylko z env, kształt żądania, klucz poza statusem', async () => {
  const secret = 'sk-testowy-sekret-nie-logowac';
  const seen = [];
  const backend = new DeepSeekChatbotBackend({
    environ: { DEEPSEEK_API_KEY: secret },
    endpoint: 'https://api.deepseek.com',
    fetchImpl: async (url, options) => {
      seen.push({ url, options });
      return {
        status: 200,
        json: async () => ({
          choices: [{ message: { content: 'Cześć, tu bot.' } }],
        }),
      };
    },
  });
  assert.equal(backend.available, true);
  assert.equal(JSON.stringify(backend.status()).includes(secret), false);
  assert.equal(JSON.stringify(backend).includes(secret), false);
  assert.throws(
    () => new DeepSeekChatbotBackend({ apiKey: secret, environ: {} }),
    /tylko ze zmiennej środowiskowej/,
  );

  const { chatbot, tokenFor } = setup({ backend });
  const { warning } = chatbot.enable(OWNER);
  assert.match(warning, /zewnętrznego dostawcy API/);
  assert.equal(warning.includes(secret), false);
  const reply = await chatbot.ask('hej', { token: tokenFor('hej') });
  assert.equal(reply.text, 'Cześć, tu bot.');
  assert.equal(reply.backend.kind, 'deepseek');
  assert.equal(reply.backend.external, true);

  assert.equal(seen.length, 1);
  assert.equal(seen[0].url, 'https://api.deepseek.com/chat/completions');
  assert.equal(seen[0].options.method, 'POST');
  assert.equal(
    seen[0].options.headers.Authorization, `Bearer ${secret}`,
  );
  const body = JSON.parse(seen[0].options.body);
  assert.equal(body.model, 'deepseek-chat');
  assert.equal(body.stream, false);
  assert.deepEqual(body.messages.map((m) => m.role), ['system', 'user']);
  assert.equal(body.tools, undefined); // bot bez narzędzi/dostępu
});

test('Ollama: lokalny endpoint, bez klucza, treść na urządzeniu', async () => {
  const seen = [];
  const backend = new OllamaChatbotBackend({
    environ: { OLLAMA_MODEL: 'llama3.2:3b' },
    fetchImpl: async (url, options) => {
      seen.push({ url, options });
      return {
        status: 200,
        json: async () => ({ message: { content: 'Lokalna odpowiedź.' } }),
      };
    },
  });
  assert.equal(backend.available, true);
  assert.equal(backend.external, false);
  assert.equal(backend.endpoint, 'http://127.0.0.1:11434/api/chat');
  assert.equal(backend.model, 'llama3.2:3b');

  const { chatbot, tokenFor } = setup({ backend });
  const { warning } = chatbot.enable(OWNER);
  assert.match(warning, /zostaje na urządzeniu/);
  const reply = await chatbot.ask('hej lokalnie', {
    token: tokenFor('hej lokalnie'),
  });
  assert.equal(reply.text, 'Lokalna odpowiedź.');
  assert.equal(reply.voice, 'system_tts');
  assert.equal(seen[0].url, 'http://127.0.0.1:11434/api/chat');
  assert.equal(seen[0].options.headers.Authorization, undefined);
  const body = JSON.parse(seen[0].options.body);
  assert.equal(body.model, 'llama3.2:3b');
  assert.equal(body.stream, false);
});

test('chatbot: wybór backendu ze środowiska i zły endpoint', () => {
  assert.equal(createChatbotBackendFromEnv({}).kind, 'deepseek');
  assert.equal(createChatbotBackendFromEnv({}).available, false);
  assert.equal(
    createChatbotBackendFromEnv({ DEEPSEEK_API_KEY: 'x' }).available,
    true,
  );
  assert.equal(
    createChatbotBackendFromEnv({ OLLAMA_MODEL: 'm' }).kind, 'ollama',
  );
  assert.equal(
    createChatbotBackendFromEnv({ CHATBOT_BACKEND: 'fake' }).kind, 'fake',
  );
  const unknown = createChatbotBackendFromEnv({ CHATBOT_BACKEND: 'cos' });
  assert.equal(unknown.available, false);
  assert.match(unknown.reason, /nieznany CHATBOT_BACKEND/);

  const badEndpoint = new DeepSeekChatbotBackend({
    environ: { DEEPSEEK_API_KEY: 'x' },
    endpoint: 'https://user:haslo@example.com/?key=sekret',
  });
  assert.equal(badEndpoint.available, false);
  assert.match(badEndpoint.reason, /danych logowania/);
  assert.equal(
    JSON.stringify(badEndpoint.status()).includes('sekret'), false,
  );
});

test('chatbot: id zarezerwowane w książce, bot nie jest znajomym', () => {
  const me = new User({
    id: OWNER, relation: Relation.SELF, enabled: true,
    networkId: '02:00:00:00:00:01',
  });
  const book = new AddressBook(me);
  assert.throws(
    () => book.addUser(new User({
      id: 'chatbot', relation: Relation.FRIEND, enabled: true,
    })),
    /zarezerwowane.*chatbot = bot/,
  );
  assert.equal(book.canConnect('chatbot'), false);
  assert.throws(() => book.requireFriend('chatbot'), /nie jest zdefiniowany/);
});

test('CLI: parser komend chatbota i help', () => {
  assert.deepEqual(parseCommand('chatbot'), {
    command: 'chatbot', argument: 'status', text: null,
  });
  assert.deepEqual(parseCommand('chatbot wlacz'), {
    command: 'chatbot', argument: 'enable', text: null,
  });
  assert.deepEqual(parseCommand('chatbot włącz'), {
    command: 'chatbot', argument: 'enable', text: null,
  });
  assert.deepEqual(parseCommand('chatbot wylacz'), {
    command: 'chatbot', argument: 'disable', text: null,
  });
  assert.deepEqual(parseCommand('chatbot status'), {
    command: 'chatbot', argument: 'status', text: null,
  });
  assert.deepEqual(parseCommand('chatbot jak się masz?'), {
    command: 'chatbot_ask', targetId: 'chatbot', text: 'jak się masz?',
  });
  // Pytanie zaczynające się od słowa sterującego to dalej pytanie:
  assert.equal(
    parseCommand('chatbot status pogody').command, 'chatbot_ask',
  );
  assert.deepEqual(parseCommand('wiadomosc do chatbota cześć bot'), {
    command: 'chatbot_ask', targetId: 'chatbot', text: 'cześć bot',
  });
  assert.deepEqual(parseCommand('wiadomosc do chatbot cześć'), {
    command: 'chatbot_ask', targetId: 'chatbot', text: 'cześć',
  });
  assert.deepEqual(parseCommand('wiadomosc do bakita cześć'), {
    command: 'text', targetId: 'bakita', text: 'cześć',
  });
  assert.match(helpText(), /chatbot wlacz\|wylacz\|status/);
  assert.match(helpText(), /wiadomosc do chatbota/);
});

test('CLI demo: chatbot fake tylko po włączeniu, odpowiedź oznaczona', () => {
  const mainPath = fileURLToPath(new URL('../src/main.js', import.meta.url));
  const result = spawnSync(
    process.execPath,
    [mainPath, 'chatbot status; chatbot wlacz; chatbot cześć; '
      + 'wiadomosc do chatbota hej; chatbot wylacz; chatbot status'],
    {
      encoding: 'utf8',
      env: { ...process.env, CHATBOT_BACKEND: 'fake' },
    },
  );
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /Chatbot \(bot, nie człowiek\): wyłączony/);
  assert.match(result.stdout, /zostaje na urządzeniu/);
  assert.match(
    result.stdout,
    /\[Chatbot \(bot, nie człowiek\)\] Fake odpowiedź na: cześć/,
  );
  assert.match(
    result.stdout,
    /\[Chatbot \(bot, nie człowiek\)\] Fake odpowiedź na: hej/,
  );
  assert.match(result.stdout, /Chatbot wyłączony; historia sesji wyczyszczona/);
});
