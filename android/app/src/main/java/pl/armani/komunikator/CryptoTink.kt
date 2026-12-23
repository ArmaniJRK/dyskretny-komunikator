package pl.armani.komunikator
import com.google.crypto.tink.Aead
import com.google.crypto.tink.KeyTemplates
import com.google.crypto.tink.aead.AeadConfig
import com.google.crypto.tink.integration.android.AndroidKeysetManager
import android.content.Context
object CryptoTink {
    private var aead: Aead? = null
    fun init(ctx: Context) {
        try {
            AeadConfig.register()
            val km = AndroidKeysetManager.Builder()
                .withSharedPref(ctx, "tink_keyset", "tink_keyset_pref")
                .withKeyTemplate(KeyTemplates.get("AES256_GCM"))
                .withMasterKeyUri("android-keystore://tink_master")
                .build()
            aead = km.keysetHandle.getPrimitive(Aead::class.java)
        } catch (e: Exception) { e.printStackTrace() }
    }
    fun encrypt(plain: String): String {
        val a = aead ?: return "TINK-NIE-ZAINICJOWANY"
        val ct = a.encrypt(plain.toByteArray(), null)
        return android.util.Base64.encodeToString(ct, android.util.Base64.NO_WRAP)
    }
    fun decrypt(b64: String): String {
        val a = aead ?: return "TINK-NIE-ZAINICJOWANY"
        val ct = android.util.Base64.decode(b64, android.util.Base64.NO_WRAP)
        return String(a.decrypt(ct, null))
    }
}
