package pl.armani.komunikator
import android.app.Activity
import android.content.Intent
import android.graphics.BitmapFactory
import android.hardware.Camera
import android.os.Bundle
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.Toast
import com.google.zxing.BinaryBitmap
import com.google.zxing.MultiFormatReader
import com.google.zxing.NotFoundException
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
class ScannerActivity : Activity(), SurfaceHolder.Callback, Camera.PreviewCallback {
    var cam: Camera? = null
    var done = false
    var lastFrame: ByteArray? = null
    var lastW = 0
    var lastH = 0
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val fl = FrameLayout(this)
        val sv = SurfaceView(this)
        sv.holder.addCallback(this)
        fl.addView(sv)
        val btn = Button(this).apply {
            text = "ZRÓB ZDJĘCIE QR"
            setOnClickListener { takePhoto() }
        }
        val lp = FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT)
        lp.gravity = android.view.Gravity.BOTTOM
        fl.addView(btn, lp)
        setContentView(fl)
    }
    fun rotateYUV90(data: ByteArray, w: Int, h: Int): ByteArray {
        val out = ByteArray(data.size)
        // obrót 90° w prawo: nowy wymiar h x w
        for (y in 0 until h) for (x in 0 until w) {
            out[x * h + (h - y - 1)] = data[y * w + x]
        }
        return out
    }
    fun finishWith(text: String) {
        if (done) return
        done = true; releaseCam()
        val i = Intent(); i.putExtra("SCAN_RESULT", text)
        setResult(RESULT_OK, i); finish()
    }
    fun takePhoto() {
        try {
            cam?.takePicture(null, null) { data, _ ->
                try {
                    var bmp = BitmapFactory.decodeByteArray(data, 0, data.size)
                    // obrót bitmapy 90° w prawo
                    val m = android.graphics.Matrix(); m.postRotate(90f)
                    bmp = android.graphics.Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true)
                    val px = IntArray(bmp.width * bmp.height)
                    bmp.getPixels(px, 0, bmp.width, 0, 0, bmp.width, bmp.height)
                    val r = MultiFormatReader().decode(BinaryBitmap(HybridBinarizer(RGBLuminanceSource(bmp.width, bmp.height, px))))
                    finishWith(r.text)
                } catch (e: Exception) {
                    Toast.makeText(this, "Nie wykryto QR na zdjęciu, spróbuj ponownie", Toast.LENGTH_SHORT).show()
                    try { cam?.startPreview() } catch (e2: Exception) {}
                }
            }
        } catch (e: Exception) {
            Toast.makeText(this, "Nie udało się zrobić zdjęcia", Toast.LENGTH_SHORT).show()
        }
    }
    override fun surfaceCreated(h: SurfaceHolder) {
        try {
            cam = Camera.open()
            cam?.setDisplayOrientation(90)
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
            lastFrame = data; lastW = s.width; lastH = s.height
            // podgląd jest poziomy, obracamy klatkę o 90° w prawo do dekodowania
            val rotated = rotateYUV90(data, s.width, s.height)
            val src = PlanarYUVLuminanceSource(rotated, s.height, s.width, 0, 0, s.height, s.width, false)
            val r = MultiFormatReader().decode(BinaryBitmap(HybridBinarizer(src)))
            finishWith(r.text)
        } catch (e: NotFoundException) {} catch (e: Exception) {}
    }
    override fun onPause() { super.onPause(); releaseCam() }
}
