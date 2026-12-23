package pl.armani.komunikator
import android.content.Context
import android.telephony.TelephonyManager

object ImsiCatcherDetector {
    var enabled = false
    var lastType = ""
    fun check(ctx: Context, onLog: (String) -> Unit) {
        if (!enabled) { onLog("DETEKTOR IMSI: WYLACZONY suwakiem"); return }
        try {
            val tm = ctx.getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
            val net = tm.networkType
            val name = when (net) {
                TelephonyManager.NETWORK_TYPE_LTE -> "4G LTE"
                TelephonyManager.NETWORK_TYPE_NR -> "5G NR"
                TelephonyManager.NETWORK_TYPE_UMTS, TelephonyManager.NETWORK_TYPE_HSPAP -> "3G"
                TelephonyManager.NETWORK_TYPE_GPRS, TelephonyManager.NETWORK_TYPE_EDGE, TelephonyManager.NETWORK_TYPE_GSM -> "2G - UWAGA!"
                else -> "typ $net"
            }
            onLog("DETEKTOR IMSI: teraz $name")
            if (name.startsWith("2G") && (lastType.contains("4G") || lastType.contains("5G"))) {
                onLog("UWAGA! Spadek 4G/5G -> 2G! Mozliwy IMSI catcher - wymuszony downgrade. Nie loguj sie do banku!")
            }
            if (name.startsWith("2G")) onLog("PODPOWIEDZ: w Ustawieniach wlacz tylko 4G/5G, wylacz 2G jak mozesz")
            lastType = name
        } catch (e: Exception) { onLog("DETEKTOR blad: " + e.message) }
    }
}
