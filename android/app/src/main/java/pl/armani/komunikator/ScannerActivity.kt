package pl.armani.komunikator
import android.app.Activity
import android.content.Intent
import android.hardware.Camera
import android.os.Bundle
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.FrameLayout
import com.google.zxing.BinaryBitmap
import com.google.zxing.MultiFormatReader
import com.google.zxing.NotFoundException
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
class ScannerActivity : Activity(), SurfaceHolder.Callback, Camera.PreviewCallback {
    var cam: Camera? = null
    var done = false
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val fl = FrameLayout(this)
        val sv = SurfaceView(this)
        sv.holder.addCallback(this)
        fl.addView(sv)
        setContentView(fl)
    }
    override fun surfaceCreated(h: SurfaceHolder) {
        try {
            cam = Camera.open()
            cam?.setPreviewDisplay(h)
            cam?.setPreviewCallback(this)
            cam?.startPreview()
        } catch (e: Exception) { finish() }
    }
    override fun surfaceChanged(h: SurfaceHolder, f: Int, w: Int, hh: Int) {}
    override fun surfaceDestroyed(h: SurfaceHolder) { releaseCam() }
    fun releaseCam() {
        try { cam?.stopPreview(); cam?.setPreviewCallback(null); cam?.release() } catch (e: Exception) {}
        cam = null
    }
    override fun onPreviewFrame(data: ByteArray, c: Camera) {
        if (done) return
        try {
            val s = c.parameters.previewSize
            val src = PlanarYUVLuminanceSource(data, s.width, s.height, 0, 0, s.width, s.height, false)
            val r = MultiFormatReader().decode(BinaryBitmap(HybridBinarizer(src)))
            done = true; releaseCam()
            val i = Intent(); i.putExtra("SCAN_RESULT", r.text)
            setResult(RESULT_OK, i); finish()
        } catch (e: NotFoundException) {} catch (e: Exception) {}
    }
    override fun onPause() { super.onPause(); releaseCam() }
}
