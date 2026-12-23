package pl.armani.komunikator

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager

/** Trasa audio wybierana przez właściciela w UI. */
enum class AudioRoute(val wireName: String, val labelPl: String) {
    AUTO("auto", "automatyczna"),
    BLUETOOTH("bluetooth", "słuchawki Bluetooth"),
    SPEAKER("speaker", "głośnik"),
    EARPIECE("earpiece", "słuchawka telefonu"),
    ;

    companion object {
        fun fromWire(value: String): AudioRoute =
            entries.firstOrNull { it.wireName == value } ?: AUTO
    }
}

/**
 * Silnik audio aplikacji: przechwytywanie PTT (AudioRecord),
 * odtwarzanie ramek rozmówcy (AudioTrack), trasa Bluetooth
 * SCO / głośnik / słuchawka, dzwonek i wibracja.
 *
 * Mikrofon działa tylko podczas nadawania PTT w zaakceptowanym
 * połączeniu (startCapture woła MainActivity po bramkach
 * rdzenia) — poza tym AudioRecord nie istnieje.
 *
 * Nieprzetestowane na urządzeniu: SCO na Moto G54, przełączanie
 * trasy w trakcie połączenia i zachowanie przy braku uprawnień
 * BLUETOOTH_CONNECT wymagają próby na telefonie.
 */
class AudioEngine(context: Context) {
    private val appContext = context.applicationContext
    private val audioManager =
        appContext.getSystemService(Context.AUDIO_SERVICE) as AudioManager

    private var track: AudioTrack? = null
    private var record: AudioRecord? = null
    private var captureThread: Thread? = null

    @Volatile
    private var capturing = false

    var route: AudioRoute = AudioRoute.AUTO
        private set

    private var ringtone: Ringtone? = null
    private var previousMode: Int = AudioManager.MODE_NORMAL

    /** Opis dostępnych urządzeń wyjściowych do pokazania w UI. */
    fun outputDevicesDescription(): String {
        val devices = try {
            audioManager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)
        } catch (error: Exception) {
            return "urządzenia audio: brak dostępu (${error.javaClass.simpleName})"
        }
        val names = devices.map { device ->
            when (device.type) {
                AudioDeviceInfo.TYPE_BLUETOOTH_SCO -> "Bluetooth SCO"
                AudioDeviceInfo.TYPE_BLUETOOTH_A2DP -> "Bluetooth A2DP"
                AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> "głośnik"
                AudioDeviceInfo.TYPE_BUILTIN_EARPIECE -> "słuchawka"
                AudioDeviceInfo.TYPE_WIRED_HEADSET,
                AudioDeviceInfo.TYPE_WIRED_HEADPHONES -> "słuchawki przewodowe"
                else -> "typ ${device.type}"
            }
        }.distinct()
        return "Wyjścia audio: " +
            if (names.isEmpty()) "brak danych" else names.joinToString(", ")
    }

    fun hasBluetoothHeadset(): Boolean = try {
        audioManager.getDevices(AudioManager.GET_DEVICES_OUTPUTS).any {
            it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
                (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
                    it.type == AudioDeviceInfo.TYPE_BLE_HEADSET)
        } || @Suppress("DEPRECATION") audioManager.isBluetoothScoAvailableOffCall
    } catch (error: Exception) {
        false
    }

    /**
     * Ustawia trasę na czas połączenia. Bluetooth: na API 31+
     * setCommunicationDevice (SCO/BLE headset), starsze:
     * startBluetoothSco. Brak urządzenia/uprawnień nie wywala
     * aplikacji — zwraca opis, co faktycznie ustawiono.
     */
    fun applyRoute(newRoute: AudioRoute): String {
        route = newRoute
        return try {
            when (newRoute) {
                AudioRoute.BLUETOOTH -> applyBluetooth()
                AudioRoute.SPEAKER -> applyBuiltin(
                    AudioDeviceInfo.TYPE_BUILTIN_SPEAKER, speaker = true,
                )
                AudioRoute.EARPIECE -> applyBuiltin(
                    AudioDeviceInfo.TYPE_BUILTIN_EARPIECE, speaker = false,
                )
                AudioRoute.AUTO -> {
                    clearCommunicationDevice()
                    @Suppress("DEPRECATION")
                    audioManager.isSpeakerphoneOn = false
                    "trasa automatyczna (system wybiera wyjście)"
                }
            }
        } catch (error: SecurityException) {
            "brak uprawnienia Bluetooth (BLUETOOTH_CONNECT) — " +
                "trasa bez zmian, audio na głośniku/słuchawce"
        } catch (error: Exception) {
            "nie udało się ustawić trasy (${error.javaClass.simpleName})"
        }
    }

    private fun applyBluetooth(): String {
        audioManager.mode = AudioManager.MODE_IN_COMMUNICATION
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val device = audioManager.availableCommunicationDevices
                .firstOrNull {
                    it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
                        it.type == AudioDeviceInfo.TYPE_BLE_HEADSET
                }
            if (device != null &&
                audioManager.setCommunicationDevice(device)
            ) {
                return "trasa: słuchawki Bluetooth (${device.productName})"
            }
            return "brak połączonych słuchawek Bluetooth (SCO/BLE) — " +
                "audio na głośniku/słuchawce"
        }
        @Suppress("DEPRECATION")
        if (audioManager.isBluetoothScoAvailableOffCall) {
            @Suppress("DEPRECATION")
            audioManager.startBluetoothSco()
            @Suppress("DEPRECATION")
            audioManager.isBluetoothScoOn = true
            return "trasa: Bluetooth SCO (startBluetoothSco)"
        }
        return "Bluetooth SCO niedostępne na tym urządzeniu"
    }

    private fun applyBuiltin(type: Int, speaker: Boolean): String {
        audioManager.mode = AudioManager.MODE_IN_COMMUNICATION
        stopBluetoothSco()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val device = audioManager.availableCommunicationDevices
                .firstOrNull { it.type == type }
            if (device != null &&
                audioManager.setCommunicationDevice(device)
            ) {
                return if (speaker) "trasa: głośnik" else "trasa: słuchawka"
            }
        }
        @Suppress("DEPRECATION")
        audioManager.isSpeakerphoneOn = speaker
        return if (speaker) "trasa: głośnik" else "trasa: słuchawka"
    }

    private fun clearCommunicationDevice() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            audioManager.clearCommunicationDevice()
        }
        stopBluetoothSco()
    }

    private fun stopBluetoothSco() {
        try {
            @Suppress("DEPRECATION")
            if (audioManager.isBluetoothScoOn) {
                @Suppress("DEPRECATION")
                audioManager.isBluetoothScoOn = false
                @Suppress("DEPRECATION")
                audioManager.stopBluetoothSco()
            }
        } catch (ignored: Exception) {
        }
    }

    /** Początek połączenia: tryb komunikacji + wybrana trasa. */
    fun onCallStarted(): String {
        previousMode = audioManager.mode
        audioManager.mode = AudioManager.MODE_IN_COMMUNICATION
        return applyRoute(route)
    }

    /** Koniec połączenia: zwolnienie trasy i powrót trybu audio. */
    fun onCallEnded() {
        stopCapture()
        stopRinging()
        clearCommunicationDevice()
        @Suppress("DEPRECATION")
        audioManager.isSpeakerphoneOn = false
        audioManager.mode = previousMode
    }

    /**
     * Start przechwytywania mikrofonu (tylko PTT po akceptacji).
     * [onFrame] dostaje ramki PCM16 640 B z wątku przechwytywania.
     * Zwraca false przy braku uprawnienia RECORD_AUDIO/błędzie.
     */
    fun startCapture(onFrame: (ByteArray) -> Unit): Boolean {
        if (capturing) return true
        val minBuffer = AudioRecord.getMinBufferSize(
            SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
        )
        if (minBuffer <= 0) return false
        val recorder = try {
            AudioRecord(
                MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                maxOf(minBuffer, PCM_FRAME_BYTES * 4),
            )
        } catch (error: SecurityException) {
            return false
        }
        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            return false
        }
        record = recorder
        capturing = true
        try {
            recorder.startRecording()
        } catch (error: Exception) {
            capturing = false
            recorder.release()
            record = null
            return false
        }
        captureThread = Thread {
            val frame = ByteArray(PCM_FRAME_BYTES)
            while (capturing) {
                var filled = 0
                while (capturing && filled < PCM_FRAME_BYTES) {
                    val read = recorder.read(
                        frame, filled, PCM_FRAME_BYTES - filled,
                    )
                    if (read <= 0) break
                    filled += read
                }
                if (capturing && filled == PCM_FRAME_BYTES) {
                    onFrame(frame.copyOf())
                }
            }
        }.apply {
            name = "komunikator-ptt"
            isDaemon = true
            start()
        }
        return true
    }

    fun stopCapture() {
        capturing = false
        val recorder = record
        record = null
        captureThread = null
        if (recorder != null) {
            try {
                recorder.stop()
            } catch (ignored: Exception) {
            }
            recorder.release()
        }
    }

    /** Odtwarza ramkę PCM16 rozmówcy (po bramkach rdzenia). */
    @Synchronized
    fun playPcm(pcm: ByteArray) {
        if (pcm.isEmpty()) return
        val output = track ?: createTrack().also { track = it }
        try {
            if (output.playState != AudioTrack.PLAYSTATE_PLAYING) {
                output.play()
            }
            output.write(pcm, 0, pcm.size)
        } catch (error: Exception) {
            // Uszkodzony AudioTrack (np. zmiana trasy): odtwórz przy
            // następnej ramce zamiast wywalać wątek odbioru.
            try {
                output.release()
            } catch (ignored: Exception) {
            }
            track = null
        }
    }

    private fun createTrack(): AudioTrack {
        val minBuffer = AudioTrack.getMinBufferSize(
            SAMPLE_RATE, AudioFormat.CHANNEL_OUT_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
        )
        val attributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        val format = AudioFormat.Builder()
            .setSampleRate(SAMPLE_RATE)
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .build()
        return AudioTrack(
            attributes, format,
            maxOf(minBuffer, PCM_FRAME_BYTES * 4),
            AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE,
        )
    }

    /** Dzwonek + wibracja połączenia przychodzącego (tylko znajomy). */
    fun startRinging() {
        stopRinging()
        try {
            val uri = RingtoneManager.getDefaultUri(
                RingtoneManager.TYPE_RINGTONE,
            )
            ringtone = RingtoneManager.getRingtone(appContext, uri)?.apply {
                audioAttributes = AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build()
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                    isLooping = true
                }
                play()
            }
        } catch (ignored: Exception) {
            // Brak dzwonka systemowego: zostaje wibracja i UI.
        }
        vibrate()
    }

    fun stopRinging() {
        try {
            ringtone?.stop()
        } catch (ignored: Exception) {
        }
        ringtone = null
        try {
            vibrator()?.cancel()
        } catch (ignored: Exception) {
        }
    }

    private fun vibrate() {
        val vibrator = vibrator() ?: return
        val pattern = longArrayOf(0, 600, 400, 600, 1000)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            vibrator.vibrate(
                VibrationEffect.createWaveform(pattern, 0),
            )
        } else {
            @Suppress("DEPRECATION")
            vibrator.vibrate(pattern, 0)
        }
    }

    private fun vibrator(): Vibrator? =
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            (appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE)
                as? VibratorManager)?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            appContext.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        }

    fun release() {
        onCallEnded()
        synchronized(this) {
            try {
                track?.stop()
            } catch (ignored: Exception) {
            }
            try {
                track?.release()
            } catch (ignored: Exception) {
            }
            track = null
        }
    }

    companion object {
        const val SAMPLE_RATE: Int = 16_000
        const val PCM_FRAME_BYTES: Int = 640
    }
}
