package com.financas.aberto

import android.annotation.SuppressLint
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.util.Base64
import android.view.View
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.JsResult
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.ServerSocket
import java.net.URL
import java.security.SecureRandom
import java.util.concurrent.Executors
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var loadingOverlay: LinearLayout
    private lateinit var loadingText: TextView

    private val executor = Executors.newCachedThreadPool()
    private var serverPort: Int = 0
    private lateinit var appSecret: String
    private lateinit var setupCode: String
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val fileChooserLauncher =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            val callback = filePathCallback
            filePathCallback = null
            if (callback == null) return@registerForActivityResult

            if (result.resultCode == RESULT_OK && result.data != null) {
                val data = result.data!!
                val uris = mutableListOf<Uri>()
                val clipData = data.clipData
                if (clipData != null) {
                    for (i in 0 until clipData.itemCount) {
                        clipData.getItemAt(i).uri?.let { uris.add(it) }
                    }
                } else {
                    data.data?.let { uris.add(it) }
                }
                callback.onReceiveValue(if (uris.isNotEmpty()) uris.toTypedArray() else null)
            } else {
                callback.onReceiveValue(null)
            }
        }

    @Volatile
    private var serverStarted = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        webView = findViewById(R.id.webView)
        loadingOverlay = findViewById(R.id.loadingOverlay)
        loadingText = findViewById(R.id.loadingText)

        appSecret = generateHexToken(32)
        setupCode = generateHexToken(8).uppercase()

        setupBackNavigation()
        configureWebView()
        startLocalPythonServer()
    }

    private fun generateHexToken(byteCount: Int): String {
        val bytes = ByteArray(byteCount)
        SecureRandom().nextBytes(bytes)
        return bytes.joinToString("") { "%02x".format(it) }
    }

    private fun setupBackNavigation() {
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (!::webView.isInitialized) {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                    return
                }
                webView.evaluateJavascript(
                    "(function(){ return window.__handleAndroidBack ? window.__handleAndroidBack() : false; })()"
                ) { result ->
                    if (result == "true") {
                        return@evaluateJavascript
                    }
                    if (webView.canGoBack()) {
                        webView.goBack()
                    } else {
                        isEnabled = false
                        onBackPressedDispatcher.onBackPressed()
                    }
                }
            }
        })
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configureWebView() {
        val cookieManager = CookieManager.getInstance()
        cookieManager.setAcceptCookie(true)

        webView.setBackgroundColor(0xFF0F0D1F.toInt())
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            // Segurança: desabilita acesso a arquivos locais e conteúdo externo via file://
            allowFileAccess = false
            allowContentAccess = false
            @Suppress("DEPRECATION")
            allowFileAccessFromFileURLs = false
            @Suppress("DEPRECATION")
            allowUniversalAccessFromFileURLs = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            setSupportZoom(false)
        }

        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView?,
                request: WebResourceRequest?
            ): Boolean {
                val uri = request?.url ?: return false
                val isLocalServer =
                    uri.scheme == "http" &&
                        uri.host == "127.0.0.1" &&
                        uri.port == serverPort

                if (isLocalServer) {
                    return false
                }

                if (uri.scheme == "http" || uri.scheme == "https") {
                    try {
                        startActivity(Intent(Intent.ACTION_VIEW, uri))
                    } catch (_: Exception) {
                        Toast.makeText(
                            this@MainActivity,
                            "Nenhum navegador encontrado para abrir o link.",
                            Toast.LENGTH_SHORT
                        ).show()
                    }
                }
                return true
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                CookieManager.getInstance().flush()
                loadingOverlay.visibility = View.GONE
            }
        }

        webView.webChromeClient = object : WebChromeClient() {
            override fun onJsConfirm(
                view: WebView?,
                url: String?,
                message: String?,
                result: JsResult?
            ): Boolean {
                if (isFinishing || isDestroyed) {
                    result?.cancel()
                    return true
                }
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Confirmação")
                    .setMessage(message ?: "")
                    .setCancelable(true)
                    .setPositiveButton("Confirmar") { _, _ -> result?.confirm() }
                    .setNegativeButton("Cancelar") { _, _ -> result?.cancel() }
                    .setOnCancelListener { result?.cancel() }
                    .show()
                return true
            }

            override fun onJsAlert(
                view: WebView?,
                url: String?,
                message: String?,
                result: JsResult?
            ): Boolean {
                if (isFinishing || isDestroyed) {
                    result?.cancel()
                    return true
                }
                AlertDialog.Builder(this@MainActivity)
                    .setTitle("Aviso")
                    .setMessage(message ?: "")
                    .setCancelable(true)
                    .setPositiveButton("OK") { _, _ -> result?.confirm() }
                    .setOnCancelListener { result?.cancel() }
                    .show()
                return true
            }

            override fun onShowFileChooser(
                webView: WebView?,
                filePathCallback: ValueCallback<Array<Uri>>?,
                fileChooserParams: FileChooserParams?
            ): Boolean {
                this@MainActivity.filePathCallback?.onReceiveValue(null)
                this@MainActivity.filePathCallback = filePathCallback
                val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = "*/*"
                }
                return try {
                    fileChooserLauncher.launch(intent)
                    true
                } catch (_: Exception) {
                    this@MainActivity.filePathCallback = null
                    false
                }
            }
        }

        webView.addJavascriptInterface(AndroidDownloadBridge(), "AndroidDownloadBridge")

        webView.setDownloadListener { url, _, contentDisposition, mimeType, _ ->
            handleFileDownload(url, contentDisposition, mimeType)
        }
    }

    private fun startLocalPythonServer() {
        executor.execute {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(applicationContext))
                }

                val py = Python.getInstance()
                val entryModule = py.getModule("android_entry")
                val filesDirPath = filesDir.absolutePath
                val needsSetup = !entryModule.callAttr("is_setup_complete", filesDirPath).toBoolean()

                serverPort = allocateLocalPort()

                // Thread dedicada para o servidor HTTP local
                val serverThread = Thread {
                    entryModule.callAttr(
                        "start",
                        filesDirPath,
                        serverPort,
                        appSecret,
                        setupCode
                    )
                }
                serverThread.isDaemon = true
                serverThread.start()

                // Aguarda o servidor responder localmente em 127.0.0.1
                val ready = waitForServerReady(serverPort)
                if (!ready) {
                    runOnUiThread {
                        loadingText.text = "Erro ao iniciar o servidor local."
                    }
                    return@execute
                }

                serverStarted = true
                runOnUiThread {
                    webView.loadUrl("http://127.0.0.1:$serverPort/?secret=$appSecret")
                    if (needsSetup) {
                        showInitialSetupCodeDialog(setupCode)
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    loadingText.text = "Falha ao inicializar Python: ${e.message}"
                }
            }
        }
    }

    private fun allocateLocalPort(): Int {
        val prefs = getSharedPreferences("openkofre_prefs", Context.MODE_PRIVATE)
        val savedPort = prefs.getInt("server_port", 0)
        val loopback = InetAddress.getByName("127.0.0.1")
        if (savedPort in 1024..65535) {
            try {
                return ServerSocket(savedPort, 1, loopback).use { it.localPort }
            } catch (_: Exception) {
                // Porta anterior ocupada; aloca uma nova
            }
        }
        val newPort = ServerSocket(0, 1, loopback).use { it.localPort }
        prefs.edit().putInt("server_port", newPort).apply()
        return newPort
    }

    private fun waitForServerReady(port: Int): Boolean {
        val url = URL("http://127.0.0.1:$port/api/setup/status")
        repeat(150) {
            try {
                val conn = (url.openConnection() as HttpURLConnection).apply {
                    connectTimeout = 200
                    readTimeout = 200
                    setRequestProperty("X-App-Secret", appSecret)
                }
                val code = conn.responseCode
                conn.disconnect()
                if (code in 200..499) {
                    return true
                }
            } catch (_: Exception) {
                // Servidor ainda subindo
            }
            Thread.sleep(100)
        }
        return false
    }

    private fun showInitialSetupCodeDialog(code: String) {
        AlertDialog.Builder(this)
            .setTitle("Primeiro Acesso")
            .setMessage(
                "Código de configuração inicial:\n\n$code\n\n" +
                    "Informe este código na tela de configuração do administrador."
            )
            .setPositiveButton("Copiar código") { _, _ ->
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.setPrimaryClip(ClipData.newPlainText("Código de Setup", code))
                Toast.makeText(this, "Código copiado.", Toast.LENGTH_SHORT).show()
            }
            .setNegativeButton("Fechar", null)
            .show()
    }

    private inner class AndroidDownloadBridge {
        @JavascriptInterface
        fun saveBase64File(dataUrl: String, fileName: String, mimeType: String) {
            executor.execute {
                try {
                    val commaIdx = dataUrl.indexOf(',')
                    val base64Part = if (commaIdx >= 0) dataUrl.substring(commaIdx + 1) else dataUrl
                    val bytes = Base64.decode(base64Part, Base64.DEFAULT)
                    val resolvedMime = mimeType.ifBlank { "application/octet-stream" }
                    val safeName = sanitizeFileName(fileName, resolvedMime)
                    deliverDownloadedBytes(safeName, resolvedMime, bytes)
                } catch (e: Exception) {
                    runOnUiThread {
                        Toast.makeText(
                            this@MainActivity,
                            "Falha ao salvar arquivo: ${e.message}",
                            Toast.LENGTH_LONG
                        ).show()
                    }
                }
            }
        }
    }

    private fun handleFileDownload(
        url: String,
        contentDisposition: String?,
        mimeType: String?
    ) {
        if (url.startsWith("blob:")) {
            val innerUri = Uri.parse(url.removePrefix("blob:"))
            if (innerUri.host != "127.0.0.1" || innerUri.port != serverPort) {
                Toast.makeText(this, "Download bloqueado por segurança.", Toast.LENGTH_SHORT).show()
                return
            }
            fetchBlobViaJs(url, contentDisposition, mimeType)
            return
        }

        val parsed = Uri.parse(url)
        if (parsed.host != "127.0.0.1" || parsed.port != serverPort) {
            Toast.makeText(this, "Download bloqueado por segurança.", Toast.LENGTH_SHORT).show()
            return
        }

        Toast.makeText(this, "Baixando arquivo...", Toast.LENGTH_SHORT).show()
        executor.execute {
            try {
                val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                    setRequestProperty("X-App-Secret", appSecret)
                    val cookies = CookieManager.getInstance().getCookie(url)
                    if (!cookies.isNullOrEmpty()) {
                        setRequestProperty("Cookie", cookies)
                    }
                    connectTimeout = 10000
                    readTimeout = 30000
                }

                if (conn.responseCode !in 200..299) {
                    conn.disconnect()
                    runOnUiThread {
                        Toast.makeText(
                            this,
                            "Erro no download (HTTP ${conn.responseCode}).",
                            Toast.LENGTH_SHORT
                        ).show()
                    }
                    return@execute
                }

                val resolvedMime = mimeType ?: conn.contentType ?: "application/octet-stream"
                val rawDisp = contentDisposition ?: conn.getHeaderField("Content-Disposition")
                val guessed = URLUtil.guessFileName(url, rawDisp, resolvedMime)
                val fileName = sanitizeFileName(guessed, resolvedMime)

                val bytes = conn.inputStream.use { it.readBytes() }
                conn.disconnect()

                deliverDownloadedBytes(fileName, resolvedMime, bytes)
            } catch (e: Exception) {
                runOnUiThread {
                    Toast.makeText(
                        this,
                        "Falha ao baixar arquivo: ${e.message}",
                        Toast.LENGTH_LONG
                    ).show()
                }
            }
        }
    }

    private fun fetchBlobViaJs(url: String, contentDisposition: String?, mimeType: String?) {
        val resolvedMime = mimeType ?: "application/octet-stream"
        val guessedName = URLUtil.guessFileName(url, contentDisposition, resolvedMime)
            .ifBlank { "financas_export_${System.currentTimeMillis()}" }
        val jsUrl = JSONObject.quote(url)
        val jsName = JSONObject.quote(guessedName)
        val jsMime = JSONObject.quote(resolvedMime)
        val js = """
            (function() {
                fetch($jsUrl)
                    .then(function(r) { return r.blob(); })
                    .then(function(b) {
                        var reader = new FileReader();
                        reader.onloadend = function() {
                            window.AndroidDownloadBridge.saveBase64File(reader.result, $jsName, b.type || $jsMime);
                        };
                        reader.readAsDataURL(b);
                    });
            })();
        """.trimIndent()
        Toast.makeText(this, "Baixando arquivo...", Toast.LENGTH_SHORT).show()
        webView.evaluateJavascript(js, null)
    }

    private fun sanitizeFileName(rawName: String?, mimeType: String): String {
        val base = if (rawName.isNullOrBlank()) {
            "financas_export_${System.currentTimeMillis()}"
        } else {
            rawName
        }
        val clean = base.replace(Regex("[^a-zA-Z0-9._-]"), "_")
        if (clean.contains('.')) return clean
        val ext = when {
            mimeType.contains("json") -> "json"
            mimeType.contains("csv") -> "csv"
            mimeType.contains("pdf") -> "pdf"
            mimeType.contains("spreadsheetml") -> "xlsx"
            mimeType.contains("sqlite") -> "db"
            else -> "bin"
        }
        return "$clean.$ext"
    }

    private fun deliverDownloadedBytes(fileName: String, mimeType: String, bytes: ByteArray) {
        // Salva no cache privado para compartilhamento via FileProvider
        val shareDir = File(cacheDir, "downloads").apply { mkdirs() }
        val cacheFile = File(shareDir, fileName)
        FileOutputStream(cacheFile).use { it.write(bytes) }

        // Também salva em Downloads (MediaStore no Android 10+)
        val savedToDownloads = saveToPublicDownloads(fileName, mimeType, bytes)

        runOnUiThread {
            val msg = if (savedToDownloads) {
                "Arquivo '$fileName' salvo em Downloads."
            } else {
                "Arquivo '$fileName' pronto."
            }
            AlertDialog.Builder(this)
                .setTitle("Download concluído")
                .setMessage("$msg Deseja compartilhar ou abrir em outro app?")
                .setPositiveButton("Compartilhar") { _, _ ->
                    shareDownloadedFile(cacheFile, mimeType)
                }
                .setNegativeButton("OK", null)
                .show()
        }
    }

    private fun saveToPublicDownloads(
        fileName: String,
        mimeType: String,
        bytes: ByteArray
    ): Boolean {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                val values = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, fileName)
                    put(MediaStore.Downloads.MIME_TYPE, mimeType)
                    put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                }
                val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                if (uri != null) {
                    contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                    true
                } else {
                    false
                }
            } else {
                @Suppress("DEPRECATION")
                val downloadsDir =
                    Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                if (!downloadsDir.exists()) downloadsDir.mkdirs()
                val outFile = File(downloadsDir, fileName)
                FileOutputStream(outFile).use { it.write(bytes) }
                true
            }
        } catch (_: Exception) {
            false
        }
    }

    private fun shareDownloadedFile(file: File, mimeType: String) {
        try {
            val uri = FileProvider.getUriForFile(
                this,
                "${packageName}.fileprovider",
                file
            )
            val shareIntent = Intent(Intent.ACTION_SEND).apply {
                type = mimeType
                putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }
            startActivity(Intent.createChooser(shareIntent, "Compartilhar arquivo"))
        } catch (e: Exception) {
            Toast.makeText(
                this,
                "Não foi possível compartilhar: ${e.message}",
                Toast.LENGTH_SHORT
            ).show()
        }
    }

    override fun onPause() {
        super.onPause()
        CookieManager.getInstance().flush()
    }

    override fun onStop() {
        super.onStop()
        CookieManager.getInstance().flush()
    }

    override fun onDestroy() {
        super.onDestroy()
        executor.shutdownNow()
    }
}
