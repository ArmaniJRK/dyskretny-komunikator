package pl.armani.komunikator
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.widget.ImageView
import android.app.AlertDialog
import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.media.MediaPlayer
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.Switch
import android.widget.TextView
import android.app.Activity
import org.json.JSONObject
import pl.armani.komunikator.core.BackgroundChannel
import pl.armani.komunikator.core.CallState
import pl.armani.komunikator.core.Chatbot
import pl.armani.komunikator.core.HeadphoneChannel
import pl.armani.komunikator.core.Relation
import pl.armani.komunikator.core.SenderConsent
import pl.armani.komunikator.core.Session
import pl.armani.komunikator.core.TransmissionOrigin
import pl.armani.komunikator.core.User
import pl.armani.komunikator.core.V2KChannel
import pl.armani.komunikator.core.VoiceDeliveryRouter
import pl.armani.komunikator.core.relationLabelPl
import java.io.File
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.util.Locale
import java.util.concurrent.Executors

/**
 * Dyskretny komunikator PTT na Androida.
 *
 * Reguły jak w rdzeniu (kotlin/) i wersji Python, egzekwowane
 * w kodzie, nie tylko w UI:
 * - połączenie tylko ze znajomym z książki (friend+enabled,
 *   AddressBook.requireFriend); obcy/kontakt/disabled jest
 *   odrzucany przed odszyfrowaniem i przed dzwonkiem,
 * - domyślnie disabled: audio dopiero po akceptacji odbiorcy
 *   (Session/CallManager), rozłączenie w każdej chwili,
 * - nadawanie PTT tylko po akceptacji i w ramach jawnej zgody
 *   właściciela (zadzwon/odbierz + przytrzymanie PTT),
 * - kanał odbiorcy (słuchawki/V2K) może wyciszyć właściciel
 *   w każdej chwili; wyciszenie to cisza, bez cichego fallbacku,
 * - zgoda nadawcy na tło (zgoda wlacz/wylacz) domyślnie
 *   wyłączona; jawna komenda to zgoda na tę jedną transmisję,
 * - chatbot to oznaczony bot, nie człowiek i nie znajomy,
 *   domyślnie wyłączony, pisze tylko po pytaniu właściciela.
 *
 * Transport: UDP, nagłówek V2K1 v4, AES-256-GCM (PacketCrypto,
 * zgodny z communicator.py), Opus przez MediaCodec z fallbackiem
 * PCM (OpusCodecAndroid). Książka i konfiguracja zapisują się
 * tylko lokalnie w plikach aplikacji (AddressBookStore).
 *
 * Nieprzetestowane na urządzeniu (brak fizycznego telefonu
 * w środowisku budowy): audio Bluetooth SCO, fizyczny PTT,
 * MediaCodec Opus, dzwonek w tle. Aplikacja działa w pierwszym
 * planie — nie ma usługi pierwszoplanowej ani powiadomień,
 * więc połączenie przychodzące zadzwoni tylko przy uruchomionej
 * aplikacji. Szczegóły: android/README.md.
 */
class MainActivity : Activity() {

    private lateinit var store: AddressBookStore
    private lateinit var audio: AudioEngine
    private lateinit var opus: OpusCodecAndroid

    // Jedna bramka zgody nadawcy dla sesji i chatbota właściciela.
    private val consent = SenderConsent()
    private var chatbot: Chatbot? = null
    private val chatbotExecutor = Executors.newSingleThreadExecutor()
    private val chatbotTranscript = StringBuilder()

    private val callLock = Any()
    private val sessions = mutableMapOf<String, Session>()
    private val transports = mutableMapOf<String, UdpTransport>()
    private val replayGuards = mutableMapOf<String, ReplayGuard>()

    @Volatile
    private var socket: DatagramSocket? = null

    @Volatile
    private var running = true

    @Volatile
    private var transmitting = false
    private var selectedPeerId: String? = null
    private var lastInviteRetransmitMs = 0L

    private val controlExecutor = Executors.newSingleThreadExecutor()
    private val handler = Handler(Looper.getMainLooper())
    private var mediaSession: MediaSession? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private val fishAudio = FishAudioTts()
    private var fishPlayer: MediaPlayer? = null

    // Widoki (budowane programowo, bez layoutów XML).
    private lateinit var statusView: TextView
    private lateinit var incomingView: TextView
    private lateinit var bookListView: LinearLayout
    private lateinit var logView: TextView
    private lateinit var callButton: Button
    private lateinit var acceptButton: Button
    private lateinit var rejectButton: Button
    private lateinit var endButton: Button
    private lateinit var pttButton: Button
    private lateinit var rttPeerView: TextView
    private lateinit var rttInput: EditText
    private lateinit var chatbotAnswerView: TextView

    private var suppressRttWatcher = false
    private var lastRttText = ""

    private val book get() = store.book
    private val settings get() = store.settings

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = AddressBookStore(this)
        audio = AudioEngine(this)
        opus = OpusCodecAndroid { settings.preferOpus }
        rebuildChatbot()
        setContentView(buildUi())
        applySettingsToUi()
        refreshBookList()
        refreshStatus()
        store.lastLoadError?.let {
            log("Nie wczytano książki ($it) — start od pustej, wszyscy disabled.")
        }
        requestNeededPermissions()
        setupMediaSession()
        setupTts()
        Thread({ receiveLoop() }, "komunikator-odbior").apply {
            isDaemon = true
            start()
        }
        handler.post(tickRunnable)
    }

    override fun onDestroy() {
        running = false
        handler.removeCallbacks(tickRunnable)
        synchronized(callLock) {
            sessions.values.forEach { session ->
                try {
                    session.endCall()
                } catch (ignored: Exception) {
                }
            }
        }
        stopTransmitting()
        audio.release()
        opus.release()
        socket?.close()
        mediaSession?.isActive = false
        mediaSession?.release()
        tts?.shutdown()
        fishAudio.clear()
        fishPlayer?.release()
        fishPlayer = null
        controlExecutor.shutdownNow()
        chatbotExecutor.shutdownNow()
        super.onDestroy()
    }

    // -----------------------------------------------------------------
    // UI
    // -----------------------------------------------------------------

    private fun buildUi(): ScrollView {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(uiDp(20), uiDp(18), uiDp(20), uiDp(28))
            setBackgroundColor(Color.rgb(8, 24, 20))
        }
        fun label(text: String): TextView = TextView(this).apply {
            this.text = text
            tag = "section"
            textSize = 15f
            setTextColor(Color.rgb(115, 224, 169))
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            setPadding(0, uiDp(26), 0, uiDp(10))
        }
        fun field(hint: String, password: Boolean = false): EditText =
            EditText(this).apply {
                this.hint = hint
                textSize = 15f
                setTextColor(Color.rgb(238, 248, 242))
                setHintTextColor(Color.rgb(129, 157, 143))
                setPadding(uiDp(14), uiDp(12), uiDp(14), uiDp(12))
                background = uiShape(Color.rgb(19, 43, 35), Color.rgb(48, 91, 69))
                if (password) {
                    inputType = InputType.TYPE_CLASS_TEXT or
                        InputType.TYPE_TEXT_VARIATION_PASSWORD
                }
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                )
            }
        fun button(text: String, action: () -> Unit): Button =
            Button(this).apply {
                this.text = text
                isAllCaps = false
                textSize = 14f
                typeface = android.graphics.Typeface.DEFAULT_BOLD
                setTextColor(Color.rgb(5, 35, 24))
                background = uiShape(Color.rgb(91, 220, 145))
                minHeight = uiDp(48)
                setPadding(uiDp(16), uiDp(10), uiDp(16), uiDp(10))
                layoutParams = LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                ).apply { setMargins(0, uiDp(4), 0, uiDp(4)) }
                setOnClickListener { action() }
            }
        fun transportInfo(spinner: Spinner): TextView {
            val info = TextView(this).apply {
                textSize = 12f
                setTextColor(0xFF78917F.toInt())
                setPadding(0, 0, 0, 14)
            }
            fun refresh() {
                val type = IdTypes.ALL.getOrElse(spinner.selectedItemPosition) {
                    IdTypes.ALL.first()
                }
                info.text = IdTransportCatalog.describe(type)
            }
            spinner.onItemSelectedListener =
                object : android.widget.AdapterView.OnItemSelectedListener {
                    override fun onItemSelected(
                        parent: android.widget.AdapterView<*>?,
                        view: View?,
                        position: Int,
                        id: Long,
                    ) {
                        refresh()
                    }

                    override fun onNothingSelected(
                        parent: android.widget.AdapterView<*>?,
                    ) {
                        info.text = ""
                    }
                }
            refresh()
            return info
        }
        fun switch(text: String, action: (Boolean) -> Unit): Switch =
            Switch(this).apply {
                this.text = text
                setOnCheckedChangeListener { _, checked -> action(checked) }
            }

        root.addView(TextView(this).apply {
            text = "DYSKRETNY"
            tag = "brand"
            textSize = 27f
            letterSpacing = 0.06f
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            setTextColor(Color.rgb(229, 250, 237))
            setPadding(0, uiDp(8), 0, uiDp(2))
        })
        root.addView(TextView(this).apply {
            text = "KOMUNIKATOR  •  PRYWATNE POŁĄCZENIA"
            textSize = 10f
            letterSpacing = 0.12f
            setTextColor(Color.rgb(111, 190, 145))
            setPadding(0, 0, 0, uiDp(18))
        })
        statusView = TextView(this).apply {
            textSize = 13f
            setTextColor(Color.rgb(221, 241, 228))
            setPadding(uiDp(16), uiDp(14), uiDp(16), uiDp(14))
            background = uiShape(Color.rgb(19, 48, 37), Color.rgb(54, 105, 75))
        }
        root.addView(statusView)
        incomingView = TextView(this).apply {
            textSize = 18f
            typeface = android.graphics.Typeface.DEFAULT_BOLD
            setTextColor(Color.rgb(169, 255, 197))
            setPadding(uiDp(14), uiDp(12), uiDp(14), uiDp(12))
            background = uiShape(Color.rgb(35, 75, 48), Color.rgb(91, 220, 145))
        }
        root.addView(incomingView)

        root.addView(label("Połączenie (tylko znajomy, audio po akceptacji)"))
        callButton = button("Zadzwon do wybranego znajomego") { callSelected() }
        acceptButton = button("Odbierz") { acceptIncoming() }
        rejectButton = button("Odrzuć") { rejectIncoming() }
        endButton = button("Rozłącz") { endCurrentCall() }
        root.addView(callButton)
        root.addView(acceptButton)
        root.addView(rejectButton)
        root.addView(endButton)
        pttButton = Button(this).apply {
            text = "NADAJ (PTT) — przytrzymaj"
            setOnTouchListener { _, event ->
                when (event.actionMasked) {
                    MotionEvent.ACTION_DOWN -> startTransmitting("przycisk ekranowy")
                    MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL ->
                        stopTransmitting()
                }
                true
            }
        }
        root.addView(pttButton)
        root.addView(TextView(this).apply {
            text = "Fizyczny PTT: klawisze głośności (po włączeniu niżej) " +
                "albo przycisk zestawu Bluetooth (headset hook / media). " +
                "Nadawanie tylko w zaakceptowanym połączeniu."
        })

        root.addView(label("Książka adresowa (zapis tylko na telefonie)"))
        bookListView = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        root.addView(bookListView)

        val friendId = field("id kontaktu (np. bakita)")
        val friendName = field("nazwa wyświetlana")
        val friendNetworkId = field("adres sieciowy / networkId (opcjonalnie)")
        val friendIdTypeSpinner = IdTypes.makeSpinner(this)
        val friendPhone = field("telefon E.164 (opcjonalnie, alternatywne ID)")
        val relationSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@MainActivity,
                android.R.layout.simple_spinner_item,
                listOf("friend", "acquaintance", "blocked"),
            )
        }
        val friendHost = field("adres UDP znajomego (IP/host)")
        val friendPort = field("port UDP znajomego (domyślnie 5005)").apply {
            inputType = InputType.TYPE_CLASS_NUMBER
        }
        val friendPassphrase = field(
            "sekret pary (min. 12 znaków, z parowania)", password = true,
	)
        root.addView(friendId)
        root.addView(friendName)
        root.addView(relationSpinner)
        root.addView(friendNetworkId)
        root.addView(friendIdTypeSpinner)
        root.addView(transportInfo(friendIdTypeSpinner))
        root.addView(friendPhone)
        root.addView(friendHost)
        root.addView(friendPort)
        root.addView(friendPassphrase)
        root.addView(button("GENERUJ SEKRET (kontakt)") { friendPassphrase.setText(generatePairSecret()) })
        root.addView(button("POKAZ MOJ QR") { showMyQr() })
        root.addView(button("SKANUJ QR ZNAJOMEGO") { startActivityForResult(android.content.Intent(this, ScannerActivity::class.java), 1001) })
        root.addView(button("Dodaj / zapisz kontakt (domyślnie disabled)") {
            saveContact(
                id = friendId.text.toString(),
                displayName = friendName.text.toString(),
                relationWire = relationSpinner.selectedItem.toString(),
                networkId = IdTypes.toStored(IdTypes.selected(friendIdTypeSpinner), friendNetworkId.text.toString()).ifEmpty { "" },
                phone = friendPhone.text.toString(),
                host = friendHost.text.toString(),
                port = friendPort.text.toString(),
                passphrase = friendPassphrase.text.toString(),
            )
        })
        root.addView(button("Wczytaj wybranego do formularza") {
            val peerId = selectedPeerId ?: run {
                log("Najpierw wybierz kontakt z listy.")
                return@button
            }
            val user = book.get(peerId) ?: return@button
            val endpoint = store.endpointFor(peerId)
            friendId.setText(user.id)
            friendName.setText(user.displayName)
            friendNetworkId.setText(IdTypes.stripPrefix(user.networkId))
            IdTypes.select(friendIdTypeSpinner, IdTypes.fromStored(user.networkId))
            friendPhone.setText(user.phone ?: "")
            friendHost.setText(endpoint.host)
            friendPort.setText(endpoint.port.toString())
            // Sekretu nie pokazujemy z powrotem w UI.
            friendPassphrase.setText("")
            friendPassphrase.hint =
                "sekret pary (puste = bez zmiany zapisanego)"
        })

	root.addView(button("SKANUJ SIEĆ (NMAP)") {
	    log("Skanowanie LAN...")
	    Thread {
	        NetworkScanner.scanLan(
	            onFound = { d ->
	                runOnUiThread {
	                    log("Znaleziono: ${d.ip} MAC=${d.mac ?: "?"} host=${d.hostname ?: "?"} porty=${d.openPorts}")
	                    // auto-zapis: jak ma port 5005, to pewnie nasz komunikator
	                    if (d.openPorts.contains(5005)) {
	                        saveContact(id = d.ip, displayName = d.hostname ?: d.ip, relationWire = "friend", networkId = d.mac?.let { "mac:" + it } ?: d.ip, phone = "", host = d.ip, port = "5005", passphrase = "")
	                        log("Auto-dodano kontakt z IP ${d.ip} MAC=${d.mac}")
	                    }
	                }
	            },
	            onDone = { runOnUiThread { log("Skan sieci zakończony.") } }
	        )
	    }.start()
	})
        
        
        
        root.addView(label("MAC CHANGER — prywatność Wi‑Fi"))
        val macCandidateView = TextView(this).apply {
            text = "Wygenerowany adres: —\nStatus: brak zmiany interfejsu"
            textSize = 15f
            setTextColor(Color.rgb(169, 255, 197))
            setPadding(uiDp(14), uiDp(12), uiDp(14), uiDp(12))
            background = uiShape(Color.rgb(19, 48, 37), Color.rgb(54, 105, 75))
        }
        root.addView(macCandidateView)
        root.addView(button("⟳ LOSUJ NOWY MAC") {
            val candidate = MacChanger.generateCandidate()
            macCandidateView.text = "Nowy kandydat: $candidate\nStatus: wygenerowany lokalnie — NIE zastosowany"
            log("MAC candidate: $candidate (lokalny, nieustawiony)")
        })
        root.addView(button("KLONUJ MAC — WYBIERZ URZĄDZENIE") {
            val message = "Wybierz urządzenie w ustawieniach Bluetooth, aby sprawdzić jego identyfikator. Uwaga: adres Bluetooth nie jest adresem MAC Wi‑Fi i nie można go bezpiecznie przenieść na interfejs Wi‑Fi. Android zarządza własnym losowym MAC per sieć; ta aplikacja nie podszywa się pod inne urządzenia."
            android.app.AlertDialog.Builder(this)
                .setTitle("Profil MAC — urządzenie źródłowe")
                .setMessage(message)
                .setPositiveButton("OTWÓRZ BLUETOOTH") { _, _ ->
                    try {
                        startActivity(android.content.Intent(android.provider.Settings.ACTION_BLUETOOTH_SETTINGS))
                    } catch (e: Exception) {
                        log("Nie można otworzyć ustawień Bluetooth: ${e.message}")
                    }
                }
                .setNegativeButton("ANULUJ", null)
                .show()
        })
        root.addView(TextView(this).apply {
            text = "Android 10+ zarządza losowym MAC per sieć Wi‑Fi. Zwykła aplikacja nie może wymusić zmiany MAC interfejsu. W ustawieniach sieci wybierz Prywatność → Użyj losowego MAC. Wynik generatora powyżej jest tylko kandydatem."
            textSize = 12f
            setTextColor(Color.LTGRAY)
            setPadding(uiDp(8), uiDp(6), uiDp(8), uiDp(10))
        })
root.addView(button("STRAZNIK - POKAZ BEZ HASLA") { Thread { GuardianAgent.scanOwnNetwork { m -> runOnUiThread { log(m) } } }.start() })
root.addView(button("WYLICZ CO SIE DA") {
            val src = friendNetworkId.text.toString()
            val idIn = if (src.isNotBlank()) src else friendHost.text.toString()
            Thread {
                val res = IdResolver.resolveAll(idIn)
                runOnUiThread {
                    for ((k, v) in res) log("ID: " + k + " = " + v)
                    log("Wyliczono z: " + idIn)
                }
            }.start()
        })
root.addView(label("Ja i sieć"))
        val selfIdField = field("moje id")
        val selfNameField = field("moja nazwa")
        val selfNetworkField = field("mój adres sieciowy / networkId")
        val selfIdTypeSpinner = IdTypes.makeSpinner(this)
        val listenPortField = field("port nasłuchu UDP").apply {
            inputType = InputType.TYPE_CLASS_NUMBER
        }
        selfIdField.setText(book.selfUser.id)
        selfNameField.setText(book.selfUser.displayName)
        selfNetworkField.setText(IdTypes.stripPrefix(book.selfUser.networkId))
        IdTypes.select(selfIdTypeSpinner, IdTypes.fromStored(book.selfUser.networkId))
        listenPortField.setText(settings.listenPort.toString())
        root.addView(selfIdField)
        root.addView(selfNameField)
        root.addView(selfNetworkField)
        root.addView(selfIdTypeSpinner)
        root.addView(transportInfo(selfIdTypeSpinner))
        val selfPassphrase = field("moj sekret pary (generuj, pokaz w QR)", password = true)
        root.addView(listenPortField)
        root.addView(selfPassphrase)
        root.addView(button("GENERUJ MOJ SEKRET") { selfPassphrase.setText(generatePairSecret()); selfPassphraseField = selfPassphrase })
        root.addView(button("POKAZ MOJ QR 2") { showMyQr() })
        root.addView(button("Zapisz moje dane (port działa po restarcie)") {
            saveSelf(
                selfIdField.text.toString(),
                selfNameField.text.toString(),
                selfNetworkField.text.toString(),
                listenPortField.text.toString(),
            )
        })

        root.addView(label("Wiadomość tekstowa do wybranego znajomego"))
        val messageField = field("wiadomosc <tekst>")
        root.addView(messageField)
        root.addView(button("Wyślij wiadomość") {
            sendTextMessage(messageField.text.toString())
            messageField.setText("")
        })

        root.addView(label("RTT — tekst na żywo (rtt wlacz/wylacz)"))
        root.addView(switch("rtt wlacz (tylko w zaakceptowanym połączeniu)") {
            checked -> setRttEnabled(checked)
        }.also { rttSwitch = it })
        rttPeerView = TextView(this).apply {
            text = "Rozmówca pisze: —"
            textSize = 18f
        }
        root.addView(rttPeerView)
        rttInput = field("pisz tutaj — znaki lecą na żywo")
        rttInput.addTextChangedListener(rttWatcher)
        root.addView(rttInput)
        root.addView(button("RTT: nowa linia") { rttNewline() })

        root.addView(label("Zgoda nadawcy i chatbot"))
        root.addView(switch(
            "zgoda wlacz (transmisje w tle: sygnalizacja, ponowna, " +
                "kolejka, telemetria, XCAP)",
        ) { checked -> setBackgroundConsent(checked) }
            .also { consentSwitch = it })
        root.addView(TextView(this).apply {
            text = "Jawna komenda (zadzwon/odbierz/wiadomosc) to zgoda " +
                "na tę jedną transmisję także przy zgoda wylacz. " +
                "Chatbot to bot, nie człowiek i nie znajomy."
        })
        root.addView(switch("chatbot wlacz (bot, nie człowiek)") { checked ->
            setChatbotEnabled(checked)
        }.also { chatbotSwitch = it })
        val chatbotLocalCheck = CheckBox(this).apply {
            text = "chatbot lokalnie (Ollama), bez klucza API"
            isChecked = settings.chatbotLocal
        }
        val chatbotEndpoint = field("endpoint chatbota (puste = domyślny)")
            .apply { setText(settings.chatbotEndpoint) }
        val chatbotModel = field("model chatbota (puste = domyślny)")
            .apply { setText(settings.chatbotModel) }
        val chatbotKey = field("klucz API chatbota", password = true)
        root.addView(chatbotLocalCheck)
        root.addView(chatbotEndpoint)
        root.addView(chatbotModel)
        root.addView(chatbotKey)
        root.addView(button("Zapisz ustawienia chatbota") {
            settings.chatbotLocal = chatbotLocalCheck.isChecked
            settings.chatbotEndpoint = chatbotEndpoint.text.toString().trim()
            settings.chatbotModel = chatbotModel.text.toString().trim()
            val key = chatbotKey.text.toString()
            if (key.isNotEmpty()) settings.chatbotApiKey = key
            store.save()
            rebuildChatbot()
            log(chatbot?.statusText() ?: "Chatbot: brak backendu.")
            refreshStatus()
        })
        val chatbotQuestion = field("wiadomosc do chatbota <tekst>")
        root.addView(chatbotQuestion)
        root.addView(button("Zapytaj chatbota (bot)") {
            askChatbot(chatbotQuestion.text.toString())
            chatbotQuestion.setText("")
        })
        chatbotAnswerView = TextView(this)
        root.addView(chatbotAnswerView)

        root.addView(label("Fish Audio — głos Jarvisa (próbka tylko w sesji)"))
        root.addView(TextView(this).apply {
            text = "Przeczytaj na głos ten tekst podczas nagrania (maks. 120 s):\n\n" +
                fishAudio.promptFor(book.selfUser.displayName ?: book.selfUser.id) +
                "\n\nPróbka pozostaje w RAM i jest kasowana po restarcie aplikacji lub zmianie profilu."
        })
        val fishKeyField = field("klucz API Fish Audio", password = true)
        val fishConsent = CheckBox(this).apply {
            text = "Zgadzam się wysłać próbkę głosu do Fish Audio w celu syntezy mowy"
            setTextColor(Color.rgb(220, 239, 226))
        }
        root.addView(fishKeyField)
        root.addView(fishConsent)
        root.addView(button("Zapisz ustawienia Fish Audio (tylko w pamięci)") {
            fishAudio.configure(fishKeyField.text.toString(), fishConsent.isChecked)
            log(if (fishConsent.isChecked) "Fish Audio: zgoda aktywna. Próbka nie została jeszcze wysłana." else "Fish Audio: brak zgody; próbka/ustawienia sesji wyczyszczone.")
        })
        root.addView(button("NAGRAJ GŁOS (maks. 120 s)") {
            if (!fishConsent.isChecked) {
                AlertDialog.Builder(this).setTitle("Wymagana zgoda")
                    .setMessage("Zaznacz zgodę na wysłanie próbki do Fish Audio. Nagranie pozostanie lokalnie w RAM do syntezy.")
                    .setPositiveButton("OK", null).show()
            } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestNeededPermissions()
                log("Przyznaj dostęp do mikrofonu i ponów nagranie.")
            } else {
                fishAudio.configure(fishKeyField.text.toString(), true)
                log("Czytaj wyświetlony tekst. Nagrywanie zakończy się po 120 sekundach lub po naciśnięciu STOP.")
                fishAudio.startRecording(book.selfUser.displayName ?: book.selfUser.id) { ok, message ->
                    runOnUiThread { log("Fish Audio: $message") }
                }
            }
        })
        root.addView(button("STOP — zakończ nagrywanie") { fishAudio.stopRecording() })

        root.addView(label("Audio, PTT i kanał odbiorcy"))
        root.addView(switch(
            "klawisze głośności jako PTT (wyłączone = normalna głośność)",
        ) { checked ->
            settings.volumePtt = checked
            store.save()
            log(
                if (checked) {
                    "PTT na klawiszach głośności włączony."
                } else {
                    "PTT na klawiszach głośności wyłączony."
                },
            )
        }.also { volumePttSwitch = it })
        root.addView(switch("Opus (MediaCodec, API 29+; inaczej PCM)") {
            checked ->
            settings.preferOpus = checked
            store.save()
            refreshStatus()
        }.also { opusSwitch = it })
        val routeSpinner = Spinner(this).apply {
            adapter = ArrayAdapter(
                this@MainActivity,
                android.R.layout.simple_spinner_item,
                AudioRoute.entries.map { it.labelPl },
            )
            setSelection(
                AudioRoute.entries.indexOf(
                    AudioRoute.fromWire(settings.audioRoute),
                ),
            )
        }
        root.addView(routeSpinner)
        root.addView(button("Zastosuj trasę audio") {
            val route = AudioRoute.entries[routeSpinner.selectedItemPosition]
            settings.audioRoute = route.wireName
            store.save()
            log(audio.applyRoute(route) + ". " +
                audio.outputDevicesDescription())
        })
        root.addView(button("kanal sluchawki") { selectChannel("sluchawki") })
        root.addView(button("kanal v2k (interfejs, fallback słuchawki)") {
            selectChannel("v2k")
        })
        root.addView(switch("kanal wycisz (odbiorca wyłącza głos)") { checked ->
            setChannelMuted(checked)
        }.also { muteSwitch = it })
        root.addView(switch("dnd — nie przeszkadzać (cichy dzwonek)") {
            checked -> setDnd(checked)
        })
        root.addView(button("Sprawdź / poproś o uprawnienia") {
            requestNeededPermissions()
            log(permissionsDescription())
        })

        root.addView(label("Dziennik"))
        logView = TextView(this)
        root.addView(logView)
        styleUiTree(root)
        window.statusBarColor = Color.rgb(8, 24, 20)
        window.navigationBarColor = Color.rgb(8, 24, 20)
        return ScrollView(this).apply {
            setBackgroundColor(Color.rgb(8, 24, 20))
            isFillViewport = true
            addView(root)
        }
    }

    private fun uiDp(value: Int): Int =
        (value * resources.displayMetrics.density).toInt()

    private fun uiShape(fill: Int, stroke: Int = Color.TRANSPARENT): GradientDrawable =
        GradientDrawable().apply {
            setColor(fill)
            cornerRadius = uiDp(16).toFloat()
            if (stroke != Color.TRANSPARENT) setStroke(uiDp(1), stroke)
        }

    private fun styleUiTree(view: View) {
        when (view) {
            is Switch -> {
                view.setTextColor(Color.rgb(220, 239, 226))
                view.thumbTintList = android.content.res.ColorStateList.valueOf(Color.rgb(91, 220, 145))
                view.trackTintList = android.content.res.ColorStateList.valueOf(Color.rgb(62, 105, 80))
            }
            is CheckBox -> view.setTextColor(Color.rgb(220, 239, 226))
            is Button -> {
                view.isAllCaps = false
                view.textSize = 14f
                view.typeface = android.graphics.Typeface.DEFAULT_BOLD
                view.setTextColor(Color.rgb(5, 35, 24))
                view.background = uiShape(
                    if (view === pttButton) Color.rgb(125, 245, 169)
                    else Color.rgb(91, 220, 145),
                )
                view.minHeight = uiDp(48)
                view.setPadding(uiDp(14), uiDp(8), uiDp(14), uiDp(8))
            }
            is EditText -> {
                view.setTextColor(Color.rgb(238, 248, 242))
                view.setHintTextColor(Color.rgb(129, 157, 143))
                view.background = uiShape(Color.rgb(19, 43, 35), Color.rgb(48, 91, 69))
            }
            is Spinner -> view.background = uiShape(Color.rgb(19, 43, 35), Color.rgb(48, 91, 69))
            is TextView -> {
                if (view.tag != "section" && view.tag != "brand" &&
                    view !== statusView && view !== incomingView
                ) {
                    view.setTextColor(Color.rgb(218, 235, 224))
                    if (view.textSize < 13f) view.textSize = 13f
                }
            }
        }
        if (view is ViewGroup) {
            for (i in 0 until view.childCount) styleUiTree(view.getChildAt(i))
        }
    }

    private var rttSwitch: Switch? = null
    private var consentSwitch: Switch? = null
    private var chatbotSwitch: Switch? = null
    private var volumePttSwitch: Switch? = null
    private var opusSwitch: Switch? = null
    private var muteSwitch: Switch? = null

    private fun applySettingsToUi() {
        volumePttSwitch?.isChecked = settings.volumePtt
        opusSwitch?.isChecked = settings.preferOpus
        audio.applyRoute(AudioRoute.fromWire(settings.audioRoute))
    }

    private fun log(message: String) {
        runOnUiThread {
            val lines = (logView.text.toString() + "\n" + message)
                .lines().takeLast(60)
            logView.text = lines.joinToString("\n").trim()
        }
    }

    private fun refreshBookList() {
        runOnUiThread {
            bookListView.removeAllViews()
            val users = book.users.values.sortedBy { it.id }
            if (users.isEmpty()) {
                bookListView.addView(TextView(this).apply {
                    text = "Brak kontaktów. Dodaj znajomego formularzem " +
                        "poniżej — nowy kontakt jest domyślnie disabled."
                })
            }
            for (user in users) {
                val row = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL
                    setPadding(0, 12, 0, 12)
                }
                val endpoint = store.endpointFor(user.id)
                val selectedMark = if (user.id == selectedPeerId) " [wybrany]" else ""
                row.addView(TextView(this).apply {
                    text = "${user.displayName} (${user.id})$selectedMark\n" +
                        "${relationLabelPl(user.relation)}, " +
                        (if (user.enabled) "enabled" else "disabled") +
                        (user.networkId?.let { ", adres: $it" } ?: "") +
                        (user.phone?.let { ", tel: $it" } ?: "") +
                        "\nUDP: " +
                        (if (endpoint.host.isBlank()) {
                            "brak adresu"
                        } else {
                            "${endpoint.host}:${endpoint.port}"
                        }) +
                        ", sekret pary: " +
                        (if (endpoint.passphrase.length >=
                            FriendEndpoint.MIN_PASSPHRASE_CHARS
                        ) {
                            "ustawiony"
                        } else {
                            "brak/za krótki"
                        })
                })
                val buttons = LinearLayout(this).apply {
                    orientation = LinearLayout.HORIZONTAL
                }
                buttons.addView(Button(this).apply {
                    text = "Wybierz"
                    setOnClickListener {
                        selectedPeerId = user.id
                        refreshBookList()
                        refreshStatus()
                    }
                })
                buttons.addView(Switch(this).apply {
                    text = "enabled"
                    isChecked = user.enabled
                    setOnCheckedChangeListener { _, checked ->
                        setUserEnabled(user.id, checked)
                    }
                })
                buttons.addView(Button(this).apply {
                    text = "Usuń"
                    setOnClickListener { removeContact(user.id) }
                })
                row.addView(buttons)
                row.background = uiShape(Color.rgb(16, 39, 31), Color.rgb(38, 77, 57))
                row.setPadding(uiDp(12), uiDp(10), uiDp(12), uiDp(10))
                styleUiTree(row)
                bookListView.addView(row)
            }
        }
    }

    private fun activeSession(): Session? = synchronized(callLock) {
        sessions.values.firstOrNull {
            it.state == CallState.INCOMING || it.state == CallState.RINGING ||
                it.state == CallState.ACTIVE
        }
    }

    private fun refreshStatus() {
        runOnUiThread {
            val session = activeSession()
            val stateText = when (session?.state) {
                CallState.INCOMING ->
                    "dzwoni ${displayName(session.peerId)} — odbierz albo odrzuć"
                CallState.RINGING ->
                    "dzwonię do ${displayName(session.peerId)}… " +
                        "audio dopiero po akceptacji"
                CallState.ACTIVE ->
                    "połączony z ${displayName(session.peerId)} — " +
                        "PTT aktywne" +
                        if (transmitting) " (nadawanie)" else ""
                else -> "disabled (brak połączenia)"
            }
            val selected = selectedPeerId?.let {
                "Wybrany: ${displayName(it)} ($it). "
            } ?: "Nikt nie wybrany. "
            statusView.text = "Stan: $stateText\n$selected" +
                "Rust core: " + (if (RustCore.isLoaded) "aktywny (protokół ${RustCore.protocolVersion})" else "brak — fallback Kotlin") + "\n" +
                "Kodek: " + when {
                    !settings.preferOpus -> "PCM (Opus wyłączony)"
                    opus.opusAvailable -> "Opus (MediaCodec), fallback PCM"
                    else -> "PCM (Opus niedostępny na tym urządzeniu/API)"
                } + "\n" + consent.statusText() + "\n" +
                (chatbot?.statusText() ?: "Chatbot: brak backendu.") +
                "\n" + (session?.rttStatus()?.statusText()
                    ?: "RTT: wyłączony (domyślnie), brak połączenia.")
            incomingView.text = if (session?.state == CallState.INCOMING) {
                "Połączenie przychodzące: ${displayName(session.peerId)}"
            } else {
                ""
            }
            acceptButton.isEnabled = session?.state == CallState.INCOMING
            rejectButton.isEnabled = session?.state == CallState.INCOMING
            endButton.isEnabled = session != null
            callButton.isEnabled = session == null && selectedPeerId != null
            pttButton.isEnabled = session?.audioAllowed == true
        }
    }

    private fun displayName(userId: String): String =
        book.getAny(userId)?.displayName ?: userId

    // -----------------------------------------------------------------
    // Książka adresowa
    // -----------------------------------------------------------------

    private fun saveContact(
        id: String,
        displayName: String,
        relationWire: String,
        networkId: String,
        phone: String,
        host: String,
        port: String,
        passphrase: String,
    ) {
        try {
            val relation = Relation.fromWire(relationWire)
            val existing = book.get(id.trim().lowercase())
            val user = User(
                id = id.trim(),
                displayName = displayName.trim().ifEmpty { null },
                relation = relation,
                // Nowy kontakt zawsze disabled; istniejący zachowuje
                // stan enabled (zmiana tylko przełącznikiem na liście).
                enabled = existing?.enabled ?: false,
                networkId = networkId.trim().ifEmpty { null },
                phone = phone.trim().ifEmpty { null },
            )
            synchronized(callLock) {
                book.addUser(user, replace = true)
                val endpoint = store.endpointFor(user.id)
                if (host.isNotBlank()) endpoint.host = host.trim()
                port.trim().toIntOrNull()?.let {
                    require(it in 1..65535) { "Port UDP poza zakresem 1-65535." }
                    endpoint.port = it
                }
                if (passphrase.isNotEmpty()) {
                    require(
                        passphrase.length >= FriendEndpoint.MIN_PASSPHRASE_CHARS,
                    ) {
                        "Sekret pary min. " +
                            "${FriendEndpoint.MIN_PASSPHRASE_CHARS} znaków."
                    }
                    endpoint.passphrase = passphrase
                }
                // Zmiana konfiguracji unieważnia starą sesję/transport
                // tylko poza połączeniem; w połączeniu nie ruszamy.
                if (sessions[user.id]?.state !in listOf(
                        CallState.INCOMING, CallState.RINGING, CallState.ACTIVE,
                    )
                ) {
                    sessions.remove(user.id)
                    transports.remove(user.id)
                    replayGuards.remove(user.id)
                }
                store.save()
            }
            selectedPeerId = user.id
            log(
                "Zapisano kontakt ${user.id} " +
                    "(${relationLabelPl(user.relation)}, " +
                    if (user.enabled) "enabled" else "disabled (domyślnie)",
            )
            refreshBookList()
            refreshStatus()
        } catch (error: Exception) {
            log("Nie zapisano kontaktu: ${error.message}")
        }
    }

    private fun setUserEnabled(userId: String, enabled: Boolean) {
        synchronized(callLock) {
            try {
                book.setEnabled(userId, enabled)
                store.save()
            } catch (error: Exception) {
                log("Nie zmieniono enabled: ${error.message}")
                return
            }
            if (!enabled) {
                // Wyłączenie znajomego kończy też jego połączenie:
                // disabled nie łączy się i nie utrzymuje audio.
                val session = sessions[userId]
                if (session != null && session.state != CallState.IDLE &&
                    session.state != CallState.ENDED
                ) {
                    try {
                        session.endCall()
                    } catch (ignored: Exception) {
                    }
                    onCallFinishedUi("Znajomy wyłączony — połączenie zakończone.")
                }
                sessions.remove(userId)
                transports.remove(userId)
            }
        }
        log("$userId: ${if (enabled) "enabled" else "disabled"}.")
        refreshBookList()
        refreshStatus()
    }

    private fun removeContact(userId: String) {
        synchronized(callLock) {
            val session = sessions[userId]
            if (session != null && session.state != CallState.IDLE &&
                session.state != CallState.ENDED
            ) {
                log("Najpierw rozłącz połączenie z $userId.")
                return
            }
            try {
                book.removeUser(userId)
            } catch (error: Exception) {
                log("Nie usunięto: ${error.message}")
                return
            }
            store.endpoints.remove(userId)
            sessions.remove(userId)
            transports.remove(userId)
            replayGuards.remove(userId)
            if (selectedPeerId == userId) selectedPeerId = null
            store.save()
        }
        log("Usunięto kontakt $userId z lokalnej książki.")
        refreshBookList()
        refreshStatus()
    }

    private fun saveSelf(
        id: String,
        displayName: String,
        networkId: String,
        listenPort: String,
    ) {
        synchronized(callLock) {
            if (activeSessionLocked() != null) {
                log("Zmień dane po rozłączeniu bieżącego połączenia.")
                return
            }
            val oldSelfId = book.selfUser.id
            val oldSelfName = book.selfUser.displayName
            try {
                val newSelf = User(
                    id = id.trim(),
                    displayName = displayName.trim().ifEmpty { null },
                    relation = Relation.SELF,
                    enabled = true,
                    networkId = networkId.trim().ifEmpty { null },
                    phone = book.selfUser.phone,
                )
                val users = book.users.values.toList()
                // AddressBookStore trzyma książkę; podmiana przez
                // odtworzenie z mapy zachowuje kontakty 1:1.
                val rebuilt = pl.armani.komunikator.core.AddressBook(
                    newSelf, users,
                )
                replaceBook(rebuilt)
                if (oldSelfId != newSelf.id || oldSelfName != newSelf.displayName) {
                    fishAudio.clear()
                    log("Zmiana profilu: próbka i klucz Fish Audio wyczyszczone z pamięci.")
                }
                listenPort.trim().toIntOrNull()?.let {
                    require(it in 1..65535) { "Port nasłuchu poza zakresem." }
                    settings.listenPort = it
                }
                sessions.clear()
                transports.clear()
                replayGuards.clear()
                store.save()
            } catch (error: Exception) {
                log("Nie zapisano moich danych: ${error.message}")
                return
            }
        }
        log("Zapisano moje dane. Nowy port nasłuchu działa po restarcie aplikacji.")
        refreshBookList()
        refreshStatus()
    }

    private fun replaceBook(newBook: pl.armani.komunikator.core.AddressBook) {
        store.replaceBook(newBook)
    }

    private fun activeSessionLocked(): Session? = sessions.values.firstOrNull {
        it.state == CallState.INCOMING || it.state == CallState.RINGING ||
            it.state == CallState.ACTIVE
    }

    // -----------------------------------------------------------------
    // Sesje i połączenia
    // -----------------------------------------------------------------

    private fun nowSeconds(): Double = System.nanoTime() / 1_000_000_000.0

    /**
     * Sesja dla znajomego; requireFriend w konstruktorze Session
     * odrzuca obcego/kontakt/disabled. Transport i kanał odbiorcy
     * są wstrzykiwane tutaj (UDP/AES-GCM + słuchawki/V2K).
     */
    private fun sessionFor(peerId: String): Session = synchronized(callLock) {
        sessions[peerId]?.let { existing ->
            // Książka mogła się zmienić: reguła obowiązuje zawsze.
            val peer = book.requireFriend(peerId)
            if (!RustCore.canConnect(peer.relation, peer.enabled)) {
                throw IllegalStateException("Rust core odrzucił połączenie: wymagany aktywny znajomy.")
            }
            return@synchronized existing
        }
        val peer = book.requireFriend(peerId)
        if (!RustCore.canConnect(peer.relation, peer.enabled)) {
            throw IllegalStateException("Rust core odrzucił połączenie: wymagany aktywny znajomy.")
        }
        val transport = transports.getOrPut(peerId) {
            UdpTransport(
                selfId = book.selfUser.id,
                selfNetworkId = { book.selfUser.networkId ?: "" },
                peerId = peerId,
                endpoint = { store.endpointFor(peerId) },
                socket = { socket },
                opus = opus,
            )
        }
        val router = VoiceDeliveryRouter(
            headphones = HeadphoneChannel { pcm -> audio.playPcm(pcm) },
            v2k = V2KChannel(backend = null),
        )
        Session(
            book = book,
            peerId = peerId,
            transport = transport,
            deliveryRouter = router,
            consent = consent,
        ).also { sessions[peerId] = it }
    }

    private fun callSelected() {
        val peerId = selectedPeerId ?: run {
            log("Wybierz znajomego z książki.")
            return
        }
        controlExecutor.execute {
            try {
                val endpoint = store.endpointFor(peerId)
                require(endpoint.configured) {
                    "Brak adresu UDP albo sekretu pary (min. 12 znaków) " +
                        "dla $peerId — uzupełnij formularz kontaktu."
                }
                val session = sessionFor(peerId)
                synchronized(callLock) {
                    session.setNow(nowSeconds())
                    // Jawna komenda zadzwon = zgoda na tę transmisję.
                    session.initiateCall()
                }
                lastInviteRetransmitMs = System.currentTimeMillis()
                log("Dzwonię do ${displayName(peerId)}…")
                log(audio.onCallStarted())
            } catch (error: Exception) {
                log("Nie zadzwoniono: ${error.message}")
            }
            refreshStatus()
        }
    }

    private fun acceptIncoming() {
        val session = activeSession() ?: return
        if (session.state != CallState.INCOMING) return
        controlExecutor.execute {
            try {
                synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.acceptCall()
                }
                audio.stopRinging()
                log("Odebrano połączenie z ${displayName(session.peerId)}.")
                log(audio.onCallStarted())
            } catch (error: Exception) {
                log("Nie odebrano: ${error.message}")
            }
            refreshStatus()
        }
    }

    private fun rejectIncoming() {
        val session = activeSession() ?: return
        if (session.state != CallState.INCOMING) return
        controlExecutor.execute {
            try {
                synchronized(callLock) { session.rejectCall() }
                audio.stopRinging()
                resetRttUi()
                log("Odrzucono połączenie. Stan: disabled.")
            } catch (error: Exception) {
                log("Nie odrzucono: ${error.message}")
            }
            refreshStatus()
        }
    }

    private fun endCurrentCall() {
        val session = activeSession() ?: run {
            log("Brak połączenia do zakończenia.")
            return
        }
        controlExecutor.execute {
            try {
                synchronized(callLock) { session.endCall() }
            } catch (error: Exception) {
                log("Rozłączanie: ${error.message}")
            }
            onCallFinishedUi("Rozłączono. Stan: disabled.")
            refreshStatus()
        }
    }

    /** Wspólne sprzątanie po końcu połączenia (każda przyczyna). */
    private fun onCallFinishedUi(message: String) {
        stopTransmitting()
        audio.onCallEnded()
        resetRttUi()
        log(message)
    }

    private fun sendTextMessage(text: String) {
        val peerId = selectedPeerId ?: run {
            log("Wybierz znajomego, do którego wysłać wiadomość.")
            return
        }
        if (text.isBlank()) return
        controlExecutor.execute {
            try {
                val session = sessionFor(peerId)
                synchronized(callLock) {
                    // Jawna komenda wiadomosc = zgoda na tę jedną.
                    session.sendTextMessage(text)
                }
                log("Ja -> ${displayName(peerId)}: $text")
            } catch (error: Exception) {
                log("Nie wysłano wiadomości: ${error.message}")
            }
        }
    }

    // -----------------------------------------------------------------
    // PTT: ekran, klawisze głośności, przycisk Bluetooth
    // -----------------------------------------------------------------

    private fun startTransmitting(source: String) {
        val session = activeSession()
        if (session == null || !session.audioAllowed) {
            log("PTT ($source): brak zaakceptowanego połączenia, nic nie nadaję.")
            return
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            log("PTT: brak uprawnienia RECORD_AUDIO.")
            requestNeededPermissions()
            return
        }
        if (transmitting) return
        transmitting = true
        val started = audio.startCapture { frame ->
            // Bramki rdzenia: zgoda nadawcy + akceptacja odbiorcy.
            // Wyjątek = ramka nie wychodzi (np. rozłączenie w trakcie).
            try {
                synchronized(callLock) {
                    if (!RustCore.canTransmitAudio(
                            session.state == CallState.ACTIVE,
                            session.senderConsentActive,
                        )
                    ) throw IllegalStateException("Rust core zablokował audio przed akceptacją.")
                    session.sendAudioFrame(frame)
                }
            } catch (ignored: Exception) {
                // Cisza zamiast spamu w dzienniku co 20 ms.
            }
        }
        if (!started) {
            transmitting = false
            log("PTT: nie udało się uruchomić mikrofonu.")
        }
        refreshStatus()
    }

    private fun stopTransmitting() {
        if (!transmitting) return
        transmitting = false
        audio.stopCapture()
        refreshStatus()
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val isVolume = event.keyCode == KeyEvent.KEYCODE_VOLUME_UP ||
            event.keyCode == KeyEvent.KEYCODE_VOLUME_DOWN
        if (isVolume && settings.volumePtt) {
            when (event.action) {
                KeyEvent.ACTION_DOWN -> if (event.repeatCount == 0) {
                    startTransmitting("klawisz głośności")
                }
                KeyEvent.ACTION_UP -> stopTransmitting()
            }
            // Klawisz przejęty tylko przy włączonym PTT głośności;
            // inaczej głośność działa normalnie (super poniżej).
            return true
        }
        if (event.keyCode == KeyEvent.KEYCODE_HEADSETHOOK ||
            event.keyCode == KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE ||
            event.keyCode == KeyEvent.KEYCODE_MEDIA_PLAY ||
            event.keyCode == KeyEvent.KEYCODE_MEDIA_PAUSE
        ) {
            if (event.action == KeyEvent.ACTION_DOWN &&
                event.repeatCount == 0
            ) {
                toggleTransmitting("przycisk zestawu Bluetooth")
            }
            return true
        }
        return super.dispatchKeyEvent(event)
    }

    /** Przycisk zestawu: jedno kliknięcie start, drugie stop. */
    private fun toggleTransmitting(source: String) {
        if (transmitting) stopTransmitting() else startTransmitting(source)
    }

    /**
     * MediaSession odbiera przyciski zestawu Bluetooth (headset
     * hook / media button) także, gdy fokus nie jest na przycisku
     * PTT. Sesja jest aktywna tylko przy uruchomionej aplikacji;
     * bez usługi pierwszoplanowej system może oddać przycisk
     * odtwarzaczowi muzyki — uczciwie nieprzetestowane.
     */
    private fun setupMediaSession() {
        try {
            val session = MediaSession(this, "komunikator-ptt")
            @Suppress("DEPRECATION")
            session.setFlags(
                MediaSession.FLAG_HANDLES_MEDIA_BUTTONS or
                    MediaSession.FLAG_HANDLES_TRANSPORT_CONTROLS,
            )
            session.setCallback(object : MediaSession.Callback() {
                override fun onMediaButtonEvent(
                    mediaButtonIntent: Intent,
                ): Boolean {
                    val event = if (Build.VERSION.SDK_INT >=
                        Build.VERSION_CODES.TIRAMISU
                    ) {
                        mediaButtonIntent.getParcelableExtra(
                            Intent.EXTRA_KEY_EVENT, KeyEvent::class.java,
                        )
                    } else {
                        @Suppress("DEPRECATION")
                        mediaButtonIntent.getParcelableExtra<KeyEvent>(
                            Intent.EXTRA_KEY_EVENT,
                        )
                    }
                    if (event != null &&
                        event.action == KeyEvent.ACTION_DOWN &&
                        event.repeatCount == 0
                    ) {
                        toggleTransmitting("przycisk Bluetooth (MediaSession)")
                        return true
                    }
                    return super.onMediaButtonEvent(mediaButtonIntent)
                }

                override fun onPlay() {
                    toggleTransmitting("przycisk Bluetooth (play)")
                }

                override fun onPause() {
                    stopTransmitting()
                }
            })
            session.setPlaybackState(
                PlaybackState.Builder()
                    .setActions(
                        PlaybackState.ACTION_PLAY or
                            PlaybackState.ACTION_PAUSE or
                            PlaybackState.ACTION_PLAY_PAUSE,
                    )
                    .setState(PlaybackState.STATE_PAUSED, 0, 0f)
                    .build(),
            )
            session.isActive = true
            mediaSession = session
        } catch (error: Exception) {
            log("MediaSession niedostępna: ${error.javaClass.simpleName}")
        }
    }

    // -----------------------------------------------------------------
    // Odbiór UDP: weryfikacja nadawcy, odszyfrowanie, dzwonek, audio
    // -----------------------------------------------------------------

    private fun receiveLoop() {
        val sock = try {
            DatagramSocket(settings.listenPort).apply {
                reuseAddress = true
            }
        } catch (error: Exception) {
            log(
                "Nie nasłuchuję UDP ${settings.listenPort}: " +
                    "${error.message}. Połączenia przychodzące nie zadzwonią.",
            )
            return
        }
        socket = sock
        log("Nasłuch UDP na porcie ${settings.listenPort}. Stan: disabled.")
        val buffer = ByteArray(65_535)
        while (running) {
            val packet = DatagramPacket(buffer, buffer.size)
            try {
                sock.receive(packet)
            } catch (error: Exception) {
                if (running) {
                    log("Błąd odbioru UDP: ${error.javaClass.simpleName}")
                }
                continue
            }
            handleDatagram(packet)
        }
    }

    private fun handleDatagram(packet: DatagramPacket) {
        val data = packet.data
        val length = packet.length
        // 1) Jawny nagłówek tylko podpowiada nadawcę. Obcy, kontakt
        //    i disabled są odrzucani od razu, bez dzwonka i bez
        //    odszyfrowywania (requireFriend).
        val peeked = PacketCrypto.peek(data, length) ?: return
        val senderId = peeked.first
        val friend = try {
            synchronized(callLock) {
                val verified = book.requireFriend(senderId)
                if (!RustCore.canConnect(verified.relation, verified.enabled)) {
                    throw IllegalArgumentException("Rust core odrzucił nadawcę.")
                }
                verified
            }
        } catch (error: Exception) {
            return // obcy/kontakt/disabled: cisza
        }
        val endpoint = store.endpointFor(friend.id)
        if (endpoint.passphrase.length < FriendEndpoint.MIN_PASSPHRASE_CHARS) {
            return // brak sekretu pary: nie ma jak uwierzytelnić
        }
        // 2) Tożsamość dowodzi dopiero poprawne odszyfrowanie
        //    AES-GCM sekretem tej pary (nagłówek jako AAD).
        val wire = PacketCrypto.decrypt(
            passphrase = endpoint.passphrase,
            data = data,
            length = length,
            fromAddress = packet.address,
            fromPort = packet.port,
        ) ?: return
        if (wire.senderId != friend.id) return
        // Adres sieciowy z nagłówka, jeśli ustawiony u znajomego,
        // musi się zgadzać z książką.
        if (friend.networkId != null && wire.networkId.isNotEmpty() &&
            wire.networkId != friend.networkId
        ) {
            return
        }
        // 3) Ochrona przed powtórkami w obrębie nadawcy.
        val guard = synchronized(callLock) {
            replayGuards.getOrPut(friend.id) { ReplayGuard() }
        }
        if (!guard.accept(wire.sequence)) return
        // 4) Uwierzytelniony adres źródłowy do odpowiedzi.
        val session = try {
            sessionFor(friend.id)
        } catch (error: Exception) {
            return
        }
        transports[friend.id]?.let {
            it.learnedAddress = wire.fromAddress
            it.learnedPort = wire.fromPort
        }
        when (wire.kind) {
            PacketCrypto.KIND_AUDIO -> handleAudio(session, wire)
            PacketCrypto.KIND_CONTROL -> handleControl(session, wire)
        }
    }

    private fun handleAudio(session: Session, wire: WirePacket) {
        // Audio tylko po akceptacji i przy włączonym kanale
        // odbiorcy — bramkę egzekwuje Session.receiveAudioFrame
        // z VoiceDeliveryRouter (znajomy + akceptacja + wyciszenie).
        if (!session.audioAllowed) return
        val pcm = opus.decode(wire.payload)
        synchronized(callLock) {
            session.receiveAudioFrame(wire.senderId, pcm)
        }
    }

    private fun handleControl(session: Session, wire: WirePacket) {
        val message = try {
            JSONObject(String(wire.payload, Charsets.UTF_8))
        } catch (error: Exception) {
            return
        }
        val type = message.optString("type")
        if (type !in UdpTransport.CONTROL_TYPES) return
        if (message.optString("from") != wire.senderId) return
        if (message.optString("to") != book.selfUser.id) return
        val callId = message.optString("call_id")
        when (type) {
            "invite" -> {
                // Zajętość innym połączeniem: busy tylko przy
                // włączonej zgodzie na sygnalizację w tle; bez niej
                // cisza (dzwonek lokalny też nie gra dla drugiego).
                val other = activeSession()
                if (other != null && other.peerId != session.peerId) {
                    if (consent.allows(
                            TransmissionOrigin.AUTOMATIC,
                            BackgroundChannel.SIGNALING,
                        )
                    ) {
                        transports[session.peerId]
                            ?.sendControlExtra("busy", callId, emptyMap())
                    }
                    return
                }
                val action = synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.onInvite(callId)
                }
                when (action) {
                    "ring" -> {
                        selectedPeerId = session.peerId
                        if (!session.call.doNotDisturb) {
                            audio.startRinging()
                        }
                        log(
                            "Dzwoni ${displayName(session.peerId)} — " +
                                "odbierz albo odrzuć. Audio jeszcze nie płynie.",
                        )
                        refreshBookList()
                    }
                    "duplicate" -> Unit // dzwonek już gra
                    "accept-again" -> log(
                        "${displayName(session.peerId)} ponawia zaproszenie " +
                            "w zaakceptowanym połączeniu.",
                    )
                    else -> log(
                        "Zaproszenie od ${displayName(session.peerId)}: zajęte.",
                    )
                }
                refreshStatus()
            }
            "ringing" -> {
                log("Dzwoni u ${displayName(session.peerId)}…")
            }
            "accept" -> {
                val accepted = synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.onAccept(callId)
                }
                if (accepted) {
                    log(
                        "${displayName(session.peerId)} zaakceptował(a) " +
                            "połączenie. PTT aktywne.",
                    )
                    log(audio.onCallStarted())
                }
                refreshStatus()
            }
            "reject", "busy" -> {
                val ended = synchronized(callLock) {
                    session.onReject(callId) || session.onRemoteEnd(callId)
                }
                if (ended) {
                    onCallFinishedUi(
                        "${displayName(session.peerId)} " +
                            if (type == "reject") {
                                "odrzucił(a) połączenie. Stan: disabled."
                            } else {
                                "jest zajęty(a). Stan: disabled."
                            },
                    )
                }
                refreshStatus()
            }
            "end" -> {
                val ended = synchronized(callLock) {
                    session.onRemoteEnd(callId)
                }
                if (ended) {
                    onCallFinishedUi(
                        "${displayName(session.peerId)} zakończył(a) " +
                            "połączenie. Stan: disabled.",
                    )
                }
                refreshStatus()
            }
            "text" -> {
                val text = message.optString("text").take(1000)
                if (text.isNotEmpty()) {
                    log("${displayName(session.peerId)}: $text")
                    val msgId = message.optString("msg_id")
                    if (msgId.isNotEmpty() && consent.allows(
                            TransmissionOrigin.AUTOMATIC,
                            BackgroundChannel.SIGNALING,
                        )
                    ) {
                        transports[session.peerId]?.sendControlExtra(
                            "text_ack", callId, mapOf("msg_id" to msgId),
                        )
                    }
                }
            }
            "text_ack" -> log(
                "Wiadomość do ${displayName(session.peerId)} dostarczona.",
            )
            "message" -> {
                // Tekst mówiony (myśl) tylko w zaakceptowanym
                // połączeniu o tym samym call_id.
                if (session.audioAllowed &&
                    callId == session.call.callId
                ) {
                    val text = message.optString("text").take(500)
                    if (text.isNotEmpty()) {
                        log("${displayName(session.peerId)} (myśl): $text")
                        val voice = message.opt("voice")
                        if (voice != true && voice != "cloned" &&
                            voice != "piper" &&
                            session.deliveryRouter.preferredEnabled
                        ) {
                            speakSystemTts(text)
                        }
                    }
                }
            }
            "rtt_state" -> {
                if (session.audioAllowed &&
                    callId == session.call.callId
                ) {
                    val enabled = rttStateEnabled(message)
                    synchronized(callLock) { session.onRttState(enabled) }
                    log(
                        "RTT u rozmówcy: " +
                            if (enabled) "włączony" else "wyłączony",
                    )
                    refreshStatus()
                }
            }
            "rtt" -> {
                // Bramki egzekwuje rdzeń (Session.receiveRttFrame):
                // znajomy/peer, akceptacja, RTT włączony u obu
                // stron, ten callId, kolejność i duplikaty.
                val snapshot = synchronized(callLock) {
                    session.receiveRttFrame(
                        wire.senderId, rttControlToCoreMap(message),
                    )
                } ?: return
                runOnUiThread {
                    rttPeerView.text = buildString {
                        append("Rozmówca pisze: ")
                        append(snapshot.current.ifEmpty { "—" })
                        if (snapshot.history.isNotEmpty()) {
                            append("\nHistoria RTT (sesja):\n")
                            append(snapshot.history.joinToString("\n"))
                        }
                    }
                }
            }
        }
    }

    // -----------------------------------------------------------------
    // RTT w UI
    // -----------------------------------------------------------------

    private val rttWatcher = object : TextWatcher {
        override fun beforeTextChanged(
            s: CharSequence?, start: Int, count: Int, after: Int,
        ) = Unit

        override fun onTextChanged(
            s: CharSequence?, start: Int, before: Int, count: Int,
        ) = Unit

        override fun afterTextChanged(editable: Editable?) {
            if (suppressRttWatcher) return
            val newText = editable?.toString().orEmpty()
            sendRttDiff(lastRttText, newText)
            lastRttText = newText
        }
    }

    private fun setRttEnabled(enabled: Boolean) {
        val session = activeSession()
        if (session == null) {
            if (enabled) {
                log(
                    "RTT: brak zaakceptowanego połączenia. Najpierw " +
                        "zadzwon do znajomego i poczekaj na akceptację, " +
                        "potem rtt wlacz.",
                )
                if (rttSwitch?.isChecked == true) {
                    rttSwitch?.isChecked = false
                }
            }
            return
        }
        // Rdzeń: Session.setRttEnabled egzekwuje akceptację,
        // friend+enabled i zgodę nadawcy oraz wysyła rtt_state
        // transportem. Wysyłka sieciowa poza wątkiem UI.
        controlExecutor.execute {
            try {
                synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.setRttEnabled(enabled)
                }
                if (enabled) {
                    log(
                        "RTT włączony u Ciebie. Znaki pójdą na żywo, " +
                            "gdy rozmówca też włączy RTT u siebie " +
                            "(rtt wlacz).",
                    )
                } else {
                    resetRttUi()
                    log(
                        "RTT wyłączony. Strumień zatrzymany, " +
                            "tekst wyczyszczony.",
                    )
                }
            } catch (error: Exception) {
                log("RTT: ${error.message}")
                runOnUiThread {
                    if (rttSwitch?.isChecked == true) {
                        rttSwitch?.isChecked = false
                    }
                }
            }
            refreshStatus()
        }
    }

    /** Różnica pól tekstowych -> ramki backspace + insert na żywo. */
    private fun sendRttDiff(oldText: String, newText: String) {
        val session = activeSession() ?: return
        if (!session.audioAllowed) return
        var prefix = 0
        while (prefix < minOf(oldText.length, newText.length) &&
            oldText[prefix] == newText[prefix]
        ) {
            prefix += 1
        }
        val backspaces = oldText.length - prefix
        val inserted = newText.substring(prefix)
        if (backspaces == 0 && inserted.isEmpty()) return
        controlExecutor.execute {
            try {
                synchronized(callLock) {
                    session.setNow(nowSeconds())
                    // Bramki rdzenia: obie strony RTT włączone,
                    // akceptacja, zgoda nadawcy, limity tempa/linii.
                    if (backspaces > 0) {
                        session.sendRttBackspace(backspaces)
                    }
                    if (inserted.isNotEmpty()) {
                        session.sendRttText(inserted)
                    }
                }
            } catch (error: Exception) {
                // Np. rozmówca jeszcze nie włączył RTT: znaki nie
                // są kolejkowane, status pokazuje stan obu stron.
                log("RTT: ${error.message}")
            }
        }
    }

    private fun rttNewline() {
        val session = activeSession()
        if (session == null || !session.audioAllowed) {
            log("RTT: nowa linia tylko w zaakceptowanym połączeniu.")
            return
        }
        controlExecutor.execute {
            try {
                synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.sendRttNewline()
                }
            } catch (error: Exception) {
                log("RTT: ${error.message}")
            }
        }
        suppressRttWatcher = true
        rttInput.setText("")
        suppressRttWatcher = false
        lastRttText = ""
    }

    private fun resetRttUi() {
        runOnUiThread {
            rttSwitch?.isChecked = false
            suppressRttWatcher = true
            if (::rttInput.isInitialized) rttInput.setText("")
            suppressRttWatcher = false
            lastRttText = ""
            if (::rttPeerView.isInitialized) {
                rttPeerView.text = "Rozmówca pisze: —"
            }
        }
    }

    // -----------------------------------------------------------------
    // Zgoda nadawcy, chatbot, kanał odbiorcy, DND
    // -----------------------------------------------------------------

    private fun setBackgroundConsent(enabled: Boolean) {
        if (enabled) {
            consent.enableAll()
            log(
                "zgoda wlacz: transmisje w tle włączone świadomie " +
                    "(sygnalizacja, ponowna wysyłka, kolejka myśli, " +
                    "telemetria, XCAP).",
            )
        } else {
            // Wyłączenie zgody czyści kolejki myśli sesji i RTT:
            // nic nie wznawia się po cichu po ponownym włączeniu.
            synchronized(callLock) {
                sessions.values.forEach {
                    it.disableBackgroundConsent()
                }
            }
            resetRttUi()
            log(
                "zgoda wylacz: tło wyłączone, kolejki wyczyszczone. " +
                    "Jawne komendy nadal działają jako zgoda na jedną " +
                    "transmisję.",
            )
        }
        refreshStatus()
    }

    private fun rebuildChatbot() {
        val wasEnabled = chatbot?.enabled == true
        chatbot = Chatbot(
            backend = chatbotBackendFromSettings(settings),
            consent = consent,
        )
        if (wasEnabled) {
            chatbotSwitch?.isChecked = false
        }
    }

    private fun setChatbotEnabled(enabled: Boolean) {
        val bot = chatbot ?: return
        if (enabled) {
            try {
                val warning = bot.enable()
                log("chatbot wlacz. $warning")
            } catch (error: Exception) {
                chatbotSwitch?.isChecked = false
                log("Chatbot niedostępny: ${error.message}")
            }
        } else {
            bot.disable()
            chatbotTranscript.clear()
            chatbotAnswerView.text = ""
            log("chatbot wylacz. Historia rozmowy z botem wyczyszczona.")
        }
        refreshStatus()
    }

    private fun askChatbot(text: String) {
        val bot = chatbot ?: return
        if (text.isBlank()) return
        // Jedna jawna komenda właściciela = token zgody na dokładnie
        // tę treść do odbiorcy "chatbot". Bot nie pisze pierwszy.
        val token = try {
            bot.consentFor(text)
        } catch (error: Exception) {
            log("Chatbot: ${error.message}")
            return
        }
        chatbotTranscript.append("Ty: ").append(text.trim()).append("\n")
        chatbotAnswerView.text = chatbotTranscript.toString() +
            "\n[Chatbot (bot, nie człowiek)] myśli…"
        chatbotExecutor.execute {
            try {
                val reply = bot.ask(text, token)
                val replyText = reply.displayText()
                if (fishAudio.isConfigured && replyText.isNotBlank()) {
                    try {
                        val audioBytes = fishAudio.synthesizeMp3(replyText)
                        val audioFile = File(cacheDir, "fish-audio-session.mp3")
                        audioFile.writeBytes(audioBytes)
                        runOnUiThread { playFishAudio(audioFile) }
                    } catch (voiceError: Exception) {
                        log("Fish Audio niedostępne: ${voiceError.message ?: voiceError.javaClass.simpleName}; odpowiedź pozostaje tekstowa.")
                    }
                }
                runOnUiThread {
                    chatbotTranscript.append(replyText).append("\n\n")
                    chatbotAnswerView.text = chatbotTranscript.toString()
                }
                log("Ja -> chatbot (bot): $text")
            } catch (error: Exception) {
                runOnUiThread {
                    chatbotTranscript.append("[Błąd chatbota] ")
                        .append(error.message ?: "Nieznany błąd")
                        .append("\n\n")
                    chatbotAnswerView.text = chatbotTranscript.toString()
                }
            }
            handler.post { refreshStatus() }
        }
    }

    private fun playFishAudio(file: File) {
        try {
            fishPlayer?.release()
            fishPlayer = MediaPlayer().apply {
                setDataSource(file.absolutePath)
                setOnPreparedListener { it.start() }
                setOnCompletionListener { player -> player.release(); if (fishPlayer === player) fishPlayer = null }
                setOnErrorListener { player, _, _ -> player.release(); if (fishPlayer === player) fishPlayer = null; true }
                prepareAsync()
            }
        } catch (e: Exception) {
            log("Nie można odtworzyć głosu Fish Audio (${e.javaClass.simpleName}).")
        }
    }

    private fun selectChannel(name: String) {
        val session = activeSession() ?: selectedPeerId?.let {
            try {
                sessionFor(it)
            } catch (error: Exception) {
                null
            }
        }
        if (session == null) {
            log("Kanał odbiorcy: wybierz najpierw znajomego.")
            return
        }
        try {
            val selected = session.deliveryRouter.select(name)
            log(
                "kanal $name: wybrany kanał odbiorcy to $selected" +
                    if (selected == "v2k") {
                        " (interfejs bez backendu V2K — fallback słuchawki)"
                    } else {
                        ""
                    } + ".",
            )
        } catch (error: Exception) {
            log("Kanał odbiorcy: ${error.message}")
        }
    }

    private fun setChannelMuted(muted: Boolean) {
        // Wyciszenie dotyczy wszystkich sesji odbiorcy: wyłączony
        // kanał blokuje dostarczenie bez cichego fallbacku.
        synchronized(callLock) {
            for (session in sessions.values) {
                session.deliveryRouter.setEnabled("sluchawki", !muted)
                session.deliveryRouter.setEnabled("v2k", !muted)
            }
        }
        log(
            if (muted) {
                "kanal wycisz: głos rozmówcy nie będzie odtwarzany."
            } else {
                "Kanał odbiorcy włączony."
            },
        )
    }

    private fun setDnd(enabled: Boolean) {
        synchronized(callLock) {
            for (session in sessions.values) {
                session.call.doNotDisturb = enabled
            }
        }
        if (enabled) audio.stopRinging()
        log(
            if (enabled) {
                "dnd włączone: dzwonek cichy, połączenie nadal przychodzi."
            } else {
                "dnd wyłączone."
            },
        )
    }

    // -----------------------------------------------------------------
    // Uprawnienia, TTS, zegar sesji
    // -----------------------------------------------------------------

    private fun neededPermissions(): Array<String> {
        val permissions = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            permissions.add(Manifest.permission.BLUETOOTH_CONNECT)
        }
        return permissions.toTypedArray()
    }

    private fun requestNeededPermissions() {
        val missing = neededPermissions().filter {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            requestPermissions(missing.toTypedArray(), PERMISSION_REQUEST)
        }
    }

    private fun permissionsDescription(): String {
        val mic = checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        val bluetooth = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
                PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
        return "Uprawnienia: mikrofon ${if (mic) "tak" else "NIE"}, " +
            "Bluetooth ${if (bluetooth) "tak" else "NIE (trasa BT " +
                "niedostępna, audio na głośniku/słuchawce)"}. " +
            audio.outputDevicesDescription()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == PERMISSION_REQUEST) {
            log(permissionsDescription())
            refreshStatus()
        }
    }

    private fun setupTts() {
        tts = TextToSpeech(this) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            if (ttsReady) {
                tts?.language = Locale("pl", "PL")
            }
        }
    }

    private fun speakSystemTts(text: String) {
        if (!ttsReady) return
        tts?.speak(text, TextToSpeech.QUEUE_ADD, null, "komunikator-mysl")
    }

    /**
     * Zegar sesji: timeout dzwonienia (30 s w rdzeniu) i ponowna
     * wysyłka zaproszenia co 3 s — ta druga tylko przy włączonej
     * zgodzie na ponowną wysyłkę w tle (zgoda wlacz), zgodnie
     * z bramką nadawcy. Bez niej zaproszenie leci raz.
     */
    private val tickRunnable = object : Runnable {
        override fun run() {
            if (!running) return
            val session = activeSession()
            if (session != null) {
                val expired = synchronized(callLock) {
                    session.setNow(nowSeconds())
                    session.tick()
                }
                if (expired) {
                    onCallFinishedUi(
                        "Timeout dzwonienia — połączenie wygasło. " +
                            "Stan: disabled.",
                    )
                    refreshStatus()
                } else if (session.state == CallState.RINGING &&
                    consent.allows(
                        TransmissionOrigin.AUTOMATIC,
                        BackgroundChannel.RETRY,
                    )
                ) {
                    val nowMs = System.currentTimeMillis()
                    if (nowMs - lastInviteRetransmitMs >= 3_000) {
                        lastInviteRetransmitMs = nowMs
                        val callId = session.call.callId ?: ""
                        controlExecutor.execute {
                            transports[session.peerId]?.sendControlExtra(
                                "invite", callId, emptyMap(),
                            )
                        }
                    }
                }
            }
            handler.postDelayed(this, 500)
        }
    }

    companion object {
        private const val PERMISSION_REQUEST: Int = 1
    }

    private var selfPassphraseField: android.widget.EditText? = null
    private fun showMyQr() {
        val secret = try { selfPassphraseField?.text.toString() } catch (e: Exception) { "" }
        val useSecret = if (secret.length >= 12) secret else generatePairSecret()
        val payload = buildPairQrPayload(book.selfUser.id ?: "", book.selfUser.displayName ?: "", book.selfUser.networkId ?: "", settings.listenPort.toString(), useSecret, IdTypes.fromStored(book.selfUser.networkId).key)
        val img = ImageView(this).apply { setImageBitmap(qrBitmap(payload, 640)); setPadding(32,32,32,32) }
        AlertDialog.Builder(this).setTitle("Moj QR parowania").setView(img).setPositiveButton("ZAMKNIJ", null).show()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: android.content.Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
    if (requestCode != 1001) return
        val contents = if (resultCode == RESULT_OK) data?.getStringExtra("SCAN_RESULT") else null
        val parsed = contents?.let { parsePairQrPayload(it) } ?: run { log("QR nie jest kodem parowania."); return }
        log("Zeskanowano QR: id=" + (parsed["id"] ?: ""))
        saveContact(id = parsed["id"] ?: "", displayName = parsed["name"] ?: "", relationWire = "friend", networkId = run { val ipQ = parsed["ip"] ?: ""; val macQ = try { NetworkResolver.resolve(ipQ).mac } catch (e: Exception) { null }; if (macQ != null) "mac:" + macQ else ipQ }, phone = "", host = parsed["ip"] ?: "", port = parsed["port"] ?: "5005", passphrase = parsed["secret"] ?: "")
        log("Kontakt z QR zapisany. Wybierz go z listy.")
    }
}
