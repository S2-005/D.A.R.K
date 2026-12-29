using System.ComponentModel;
using System.Diagnostics;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using DarkSetup.Instalacion;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Win32;

namespace DarkInstaller;

/// <summary>
/// La ventana de Windows del instalador con la interfaz nueva (prototipos/instalador): WebView2 muestra
/// <c>instalador.html</c> y <see cref="SesionInstalador"/> —la misma lógica que usa el instalador de Linux— hace
/// todo lo que importa (manifiesto firmado, espacio, descargas con huella, extracción, registro). Esta clase solo
/// aporta lo propio de Windows: la ventana, la barra de título oscura, el diálogo de carpeta y los avisos. El
/// instalador clásico queda como respaldo si WebView2 no está disponible.
/// </summary>
internal sealed class InstaladorWebForm : Form, IAnfitrionInstalador
{
    private readonly WebView2 web = new() { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.Black };
    private readonly PaqueteInstalador paquete = new(typeof(InstaladorWebForm).Assembly);
    private readonly SesionInstalador sesion;

    /// <summary>True si WebView2 no pudo arrancar: quien nos abrió debe usar el instalador clásico.</summary>
    public bool UsarClasico { get; private set; }

    public InstaladorWebForm(ModoInstalador modo, string? rutaReparacion = null)
    {
        sesion = new SesionInstalador(this, new IntegracionWindows(), paquete, modo, rutaReparacion);
        Text = SesionInstalador.Titulo(modo);
        var area = Screen.PrimaryScreen?.WorkingArea ?? new Rectangle(0, 0, 1280, 800);
        MinimumSize = new Size(Math.Min(900, area.Width), Math.Min(640, area.Height));
        Size = new Size(Math.Min(1180, area.Width - 40), Math.Min(780, area.Height - 40));
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.Black;
        Controls.Add(web);
        // Mientras se instala, cerrar cancela (lo descargado a medias se conserva para reanudar).
        FormClosing += (_, evento) => evento.Cancel = !sesion.PuedeCerrar();
        Shown += async (_, _) => await IniciarAsync();
    }

    // ------------------------------------------------------------------ barra de título
    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr ventana, int atributo, ref int valor, int tamano);

    /// <summary>
    /// La barra de título blanca de Windows rompe la escena negra: se tiñe de negro (con el texto y los
    /// botones en claro) y se quita el borde. Es un adorno: en un Windows sin esos atributos se queda como estaba.
    /// </summary>
    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        try
        {
            var oscuro = 1;
            DwmSetWindowAttribute(Handle, 20, ref oscuro, sizeof(int));            // DWMWA_USE_IMMERSIVE_DARK_MODE
            var negro = 0x000000;                                                   // COLORREF 0x00BBGGRR
            DwmSetWindowAttribute(Handle, 35, ref negro, sizeof(int));             // DWMWA_CAPTION_COLOR
            DwmSetWindowAttribute(Handle, 34, ref negro, sizeof(int));             // DWMWA_BORDER_COLOR
            var texto = 0xC8C8C8;
            DwmSetWindowAttribute(Handle, 36, ref texto, sizeof(int));             // DWMWA_TEXT_COLOR
        }
        catch (Exception error) when (error is DllNotFoundException or EntryPointNotFoundException)
        {
            // Sin DWM no hay nada que teñir.
        }
    }

    // ------------------------------------------------------------------ arranque
    private async Task IniciarAsync()
    {
        try
        {
            var carpeta = Path.Combine(Path.GetTempPath(), "DARK-instalador-web");
            var entorno = await CoreWebView2Environment.CreateAsync(null, carpeta);
            await web.EnsureCoreWebView2Async(entorno);
            var ajustes = web.CoreWebView2.Settings;
            ajustes.AreDefaultContextMenusEnabled = false;
            ajustes.AreDevToolsEnabled = paquete.EsDesarrollo;
            ajustes.IsStatusBarEnabled = false;
            ajustes.IsZoomControlEnabled = false;
            ajustes.IsPasswordAutosaveEnabled = false;
            ajustes.IsGeneralAutofillEnabled = false;
            // La página es local y no navega: cualquier salida o ventana nueva se bloquea.
            web.CoreWebView2.NavigationStarting += (_, e) =>
            {
                if (!e.Uri.StartsWith("data:", StringComparison.OrdinalIgnoreCase)
                    && !e.Uri.StartsWith("about:", StringComparison.OrdinalIgnoreCase)) e.Cancel = true;
            };
            web.CoreWebView2.NewWindowRequested += (_, e) => e.Handled = true;
            web.CoreWebView2.WebMessageReceived += async (_, e) => await sesion.AlRecibirAsync(e.WebMessageAsJson);
            web.CoreWebView2.NavigateToString(paquete.LeerPagina());
        }
        catch (Exception error) when (error is WebView2RuntimeNotFoundException or InvalidOperationException
                                      or COMException or IOException or Win32Exception or FileNotFoundException
                                      or InvalidDataException)
        {
            // Sin WebView2 (o sin la página embebida) se usa el instalador de siempre.
            UsarClasico = true;
            Close();
        }
    }

    // ------------------------------------------------------------------ IAnfitrionInstalador
    public void Enviar(string json)
    {
        if (IsDisposed) return;
        // Desde otro hilo (la extracción) el mensaje sale por el de la interfaz, en orden.
        if (InvokeRequired) { BeginInvoke(() => Enviar(json)); return; }
        if (web.CoreWebView2 is null) return;
        web.CoreWebView2.PostWebMessageAsJson(json);
    }

    public string? ElegirCarpeta(string inicial)
    {
        using var dialogo = new FolderBrowserDialog
        {
            Description = Textos.T("Elige la carpeta donde instalar D.A.R.K."),
            UseDescriptionForTitle = true,
            SelectedPath = inicial,
        };
        return dialogo.ShowDialog(this) == DialogResult.OK ? dialogo.SelectedPath : null;
    }

    public void AbrirExterno(string destino) => Process.Start(new ProcessStartInfo(destino) { UseShellExecute = true });

    public void Avisar(string titulo, string mensaje) =>
        MessageBox.Show(this, mensaje, titulo, MessageBoxButtons.OK, MessageBoxIcon.Warning);

    public void Cerrar() => Close();
}

/// <summary>Lo propio de Windows alrededor de la carpeta instalada: registro, menú Inicio, inicio con Windows.</summary>
internal sealed class IntegracionWindows : IIntegracionSistema
{
    public string CarpetaPorDefecto => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "DARK", "app");
    public string NombreMenu => "el menú Inicio";
    public string NombreInicio => "Inicio con Windows";

    public void Registrar(string raizApp, string version) => UninstallManager.Register(raizApp, version);
    public void CrearAcceso(string supervisor) => InstallerForm.CreateStartMenuShortcut(supervisor);
    public void FijarInicio(string supervisor, bool activo) => InicioConWindows.Fijar(supervisor, activo);

    public void AbrirDark(string supervisor, string raizApp) =>
        Process.Start(new ProcessStartInfo(supervisor) { UseShellExecute = true, WorkingDirectory = raizApp });

    public PlanDesinstalacion PrepararDesinstalacion() => UninstallManager.Preparar();
    public void EjecutarDesinstalacion(PlanDesinstalacion plan, Action<string, string> paso) => UninstallManager.Ejecutar(plan, paso);

    // VLC se descarga de VideoLAN, que reparte a espejos que cambian según el país: lo que da confianza no es el
    // servidor sino la huella publicada por VideoLAN, fijada aquí. Al subir de versión se cambian las tres juntas.
    private const string VlcUrl = "https://download.videolan.org/pub/videolan/vlc/3.0.24/win64/vlc-3.0.24-win64.exe";
    private const string VlcSha256 = "d711e1e1fe52052748c39080c7dce63f6b7e4c315efedf1774a3f1957b782ff3";
    private const long VlcBytes = 46_269_360;

    /// <summary>Donde lo busca python-vlc: el registro de 64 bits (un VLC de 32 bits no le sirve).</summary>
    public bool OfrecerVlc
    {
        get
        {
            foreach (var raiz in new[] { RegistryHive.LocalMachine, RegistryHive.CurrentUser })
            {
                using var registro = RegistryKey.OpenBaseKey(raiz, RegistryView.Registry64);
                using var clave = registro.OpenSubKey(@"Software\VideoLAN\VLC");
                if (clave?.GetValue("InstallDir") is string carpeta && File.Exists(Path.Combine(carpeta, "libvlc.dll")))
                    return false;
            }
            return true;
        }
    }

    public async Task<Func<Task<int>>> DescargarVlcAsync(Action<double> progreso, CancellationToken token)
    {
        var carpeta = Directory.CreateTempSubdirectory("DARK-VLC-");
        var ruta = Path.Combine(carpeta.FullName, "vlc-win64.exe");
        try
        {
            // HttpClient sigue redirecciones, pero nunca de https a http.
            using var http = new HttpClient();
            http.DefaultRequestHeaders.UserAgent.ParseAdd("DarkInstaller/1.0");
            using var respuesta = await http.GetAsync(VlcUrl, HttpCompletionOption.ResponseHeadersRead, token);
            respuesta.EnsureSuccessStatusCode();
            await using (var entrada = await respuesta.Content.ReadAsStreamAsync(token))
            await using (var salida = new FileStream(ruta, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                var bufer = new byte[128 * 1024];
                long total = 0;
                int leidos;
                while ((leidos = await entrada.ReadAsync(bufer, token)) > 0)
                {
                    total += leidos;
                    if (total > VlcBytes) throw new InvalidDataException(Textos.T("la descarga no es la esperada."));
                    await salida.WriteAsync(bufer.AsMemory(0, leidos), token);
                    progreso((double)total / VlcBytes);
                }
            }
        }
        catch
        {
            Borrar(carpeta);
            throw;
        }
        return () => EjecutarVlcAsync(carpeta, ruta);
    }

    private static async Task<int> EjecutarVlcAsync(DirectoryInfo carpeta, string ruta)
    {
        try
        {
            // El archivo queda bloqueado contra escritura desde que se comprueba su huella hasta que termina: se
            // ejecuta con permisos de administrador y nadie debe poder cambiarlo en medio.
            await using var candado = new FileStream(ruta, FileMode.Open, FileAccess.Read, FileShare.Read);
            var huella = Convert.ToHexString(await SHA256.HashDataAsync(candado));
            if (!string.Equals(huella, VlcSha256, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(Textos.T("la huella no coincide con la publicada por VideoLAN."));
            // /S: sin preguntas (la persona ya dijo que sí); Windows pide el permiso de administrador.
            using var proceso = Process.Start(new ProcessStartInfo(ruta, "/L=1034 /S") { UseShellExecute = true })
                ?? throw new IOException(Textos.T("no se abrió su instalador."));
            await proceso.WaitForExitAsync();
            return proceso.ExitCode;
        }
        finally { Borrar(carpeta); }
    }

    private static void Borrar(DirectoryInfo carpeta)
    {
        try { carpeta.Delete(recursive: true); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
    }
}
