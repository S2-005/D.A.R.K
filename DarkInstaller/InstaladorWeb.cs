using System.ComponentModel;
using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using DarkSetup;
using DarkSetup.Downloads;
using DarkSetup.Hardware;
using DarkSetup.Manifest;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace DarkInstaller;

/// <summary>Qué hace el instalador al abrirse: instalar, reparar una instalación o desinstalarla.</summary>
internal enum ModoInstalador { Instalar, Reparar, Desinstalar }

/// <summary>
/// El instalador con la interfaz nueva (prototipos/instalador): una página web embebida —la misma
/// ignición y el mismo núcleo que D.A.R.K.— dentro de una ventana de .NET. La página solo pinta y pregunta;
/// lo que de verdad importa (verificar el manifiesto firmado, comprobar el espacio, descargar con huella,
/// extraer, registrar la desinstalación) lo sigue haciendo este código con las mismas funciones del
/// instalador clásico, que quedó como respaldo si WebView2 no está disponible.
///
/// Habla con la página por mensajes JSON: la página manda <c>{op, ...}</c> y esta clase responde con
/// <c>{tipo, ...}</c>. La página nunca recibe rutas ni acciones que no haya pedido el usuario, y los
/// enlaces que abre salen de las URL del manifiesto, no de lo que mande la página.
/// </summary>
internal sealed class InstaladorWebForm : Form
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private readonly WebView2 web = new() { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.Black };
    private readonly ModoInstalador modo;
    private readonly string? rutaReparacion;
    private readonly RetryableCancellation cancellation = new();
    private readonly HashSet<string> licenciasRevisadas = new(StringComparer.OrdinalIgnoreCase);
    private IReadOnlySet<string> hostsPermitidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    private VerifiedManifest? manifest;
    private string? errorManifiesto;
    private UninstallManager.PlanDesinstalacion? planDesinstalacion;
    private string? errorDesinstalacion;
    private bool trabajando;
    private bool instaladorExternoAbierto;
    private string? rutaApp;

    /// <summary>True si WebView2 no pudo arrancar: quien nos abrió debe usar el instalador clásico.</summary>
    public bool UsarClasico { get; private set; }

    public InstaladorWebForm(ModoInstalador modo, string? rutaReparacion = null)
    {
        this.modo = modo;
        this.rutaReparacion = rutaReparacion;
        Text = modo switch
        {
            ModoInstalador.Reparar => "D.A.R.K. — Reparar",
            ModoInstalador.Desinstalar => "D.A.R.K. — Desinstalar",
            _ => "D.A.R.K. — Instalador",
        };
        var area = Screen.PrimaryScreen?.WorkingArea ?? new Rectangle(0, 0, 1280, 800);
        MinimumSize = new Size(Math.Min(900, area.Width), Math.Min(640, area.Height));
        Size = new Size(Math.Min(1180, area.Width - 40), Math.Min(780, area.Height - 40));
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.Black;
        Controls.Add(web);
        FormClosing += (_, evento) =>
        {
            if (!trabajando) return;
            // Mientras se instala, cerrar cancela (lo descargado a medias se conserva para reanudar).
            evento.Cancel = true;
            if (!instaladorExternoAbierto) cancellation.Cancel();
        };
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
            ajustes.AreDevToolsEnabled = string.Equals(LeerMetadato("InstallerDistributionChannel"), "Development",
                StringComparison.OrdinalIgnoreCase);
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
            web.CoreWebView2.WebMessageReceived += async (_, e) => await AlRecibirAsync(e.WebMessageAsJson);
            web.CoreWebView2.NavigateToString(LeerPagina());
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

    private static string LeerPagina()
    {
        using var flujo = typeof(InstaladorWebForm).Assembly.GetManifestResourceStream("DarkInstaller.ui.html")
            ?? throw new InvalidDataException("Falta la página del instalador.");
        using var lector = new StreamReader(flujo, System.Text.Encoding.UTF8);
        return lector.ReadToEnd();
    }

    private static string? LeerMetadato(string clave) => typeof(InstaladorWebForm).Assembly
        .GetCustomAttributes<System.Reflection.AssemblyMetadataAttribute>()
        .SingleOrDefault(a => a.Key == clave)?.Value;

    private void Enviar(object datos)
    {
        if (IsDisposed || web.CoreWebView2 is null) return;
        web.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(datos, Json));
    }

    // ------------------------------------------------------------------ mensajes de la página
    private async Task AlRecibirAsync(string crudo)
    {
        try
        {
            using var doc = JsonDocument.Parse(crudo);
            var msg = doc.RootElement;
            switch (msg.TryGetProperty("op", out var op) ? op.GetString() : null)
            {
                case "listo": await EnviarEstadoAsync(); break;
                case "examinar": Examinar(msg); break;
                case "instalar": await InstalarAsync(msg); break;
                case "cancelar": if (trabajando && !instaladorExternoAbierto) cancellation.Cancel(); break;
                case "enlace": AbrirEnlace(msg); break;
                case "avisos": AbrirAvisos(); break;
                case "abrir": AbrirDark(msg, abrir: true); break;
                case "cerrar": AbrirDark(msg, abrir: false); break;
                case "desinstalar": await DesinstalarAsync(); break;
            }
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException or KeyNotFoundException)
        {
            Enviar(new { tipo = "error", mensaje = "No entendí lo que pidió la pantalla: " + error.Message });
        }
    }

    // ------------------------------------------------------------------ estado inicial
    private void CargarManifiesto()
    {
        manifest = null;
        errorManifiesto = null;
        try
        {
            var clavePublica = InstallerForm.ReadEmbeddedPublicKey();
            var bytes = InstallerForm.ReadReleaseManifestBytes();
            hostsPermitidos = InstallerForm.ReadAllowedSourceHostsLines().Select(l => l.Trim())
                .Where(l => l.Length > 0 && !l.StartsWith('#')).ToHashSet(StringComparer.OrdinalIgnoreCase);
            if (hostsPermitidos.Count == 0) throw new InvalidDataException("Falta la lista de hosts HTTPS aprobados.");
            manifest = ManifestManager.Verify(bytes, clavePublica, allowedSourceHosts: hostsPermitidos);
            if (InstallerForm.TermsVersion.Contains("draft", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Las condiciones actuales siguen en borrador y no pueden aceptarse para una instalación de lanzamiento.");
            if (!string.Equals(manifest.Payload.TermsVersion, InstallerForm.TermsVersion, StringComparison.Ordinal))
                throw new InvalidDataException("La versión de condiciones no coincide con la versión incluida en el manifiesto firmado.");
            if (!string.Equals(manifest.Payload.TermsSha256, InstallerForm.TermsSha256, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("El texto de condiciones no coincide con el SHA-256 firmado en el manifiesto.");
            if (manifest.Artifacts.Count == 0)
                throw new InvalidDataException("El manifiesto verificado no declara componentes descargables.");
            if (manifest.Artifacts.Any(item => item.Kind == "model"))
                throw new InvalidDataException("El manifiesto principal contiene modelos. Los modelos se eligen y descargan después, durante la configuración inicial.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or CryptographicException
                                      or InvalidDataException or OverflowException or TypeInitializationException)
        {
            manifest = null;
            errorManifiesto = error is TypeInitializationException { InnerException: { } interno } ? interno.Message : error.Message;
        }
    }

    private async Task EnviarEstadoAsync()
    {
        CargarManifiesto();
        if (modo == ModoInstalador.Desinstalar)
        {
            try { planDesinstalacion = UninstallManager.Preparar(); errorDesinstalacion = null; }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                          or InvalidDataException or System.Security.SecurityException)
            {
                planDesinstalacion = null;
                errorDesinstalacion = error.Message;
            }
        }
        var destino = rutaReparacion ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "DARK", "app");
        var equipo = await Task.Run(() => LeerEquipo(destino));
        var requeridos = ResolverSeleccion(Array.Empty<string>());
        Enviar(new
        {
            tipo = "estado",
            modo = modo.ToString().ToLowerInvariant(),
            version = manifest?.Artifacts.FirstOrDefault(a => a.InstallAction == "extractZip" && a.InstallTargetPath == ".")?.Version,
            destino,
            destinoFijo = rutaReparacion is not null,
            manifiesto = new
            {
                ok = manifest is not null,
                error = errorManifiesto,
                huella = manifest?.PayloadSha256,
            },
            terminos = new
            {
                version = InstallerForm.TermsVersion,
                huella = InstallerForm.TermsSha256,
                texto = InstallerForm.Terms,
            },
            equipo,
            artefactos = manifest?.Artifacts.Select(a => new
            {
                id = a.Id,
                nombre = a.DisplayName ?? a.Id,
                descripcion = a.Description ?? "",
                version = a.Version,
                bytes = a.SizeBytes,
                instaladoBytes = a.EstimatedInstalledBytes ?? a.SizeBytes,
                opcional = a.Optional,
                seleccionado = requeridos.Contains(a.Id),
                dependeDe = a.DependsOn ?? Array.Empty<string>(),
                licencia = a.LicenseId,
                editor = a.Publisher ?? "",
                accion = InstallerForm.DescribeAction(a.InstallAction),
            }).ToArray() ?? [],
            desinstalacion = modo == ModoInstalador.Desinstalar
                ? new { ruta = planDesinstalacion?.InstallRoot, anteriores = planDesinstalacion?.Anteriores.Count ?? 0, error = errorDesinstalacion }
                : null,
        });
    }

    private static object LeerEquipo(string destino)
    {
        try
        {
            var r = HardwareProbe.Collect(Path.IsPathFullyQualified(destino) ? Path.GetDirectoryName(destino) is { Length: > 0 } d && Directory.Exists(d) ? d : null : null);
            var gpu = r.Gpus.OrderByDescending(g => g.DedicatedMemoryBytes ?? 0).FirstOrDefault();
            return new
            {
                ramBytes = r.Memory.TotalBytes,
                gpu = gpu?.Name,
                vramBytes = gpu?.DedicatedMemoryBytes,
                libreBytes = r.TargetStorage.AvailableBytes,
                unidad = r.TargetStorage.DriveRoot,
                perfil = r.Profile,
                sistema = r.OperatingSystem.Name,
            };
        }
        catch (Exception error) when (error is PlatformNotSupportedException or IOException or InvalidOperationException
                                      or Win32Exception or UnauthorizedAccessException)
        {
            return new { error = error.Message };
        }
    }

    /// <summary>Los componentes pedidos más los requeridos y sus dependencias, sin repetir.</summary>
    private HashSet<string> ResolverSeleccion(IEnumerable<string> pedidos)
    {
        var elegidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (manifest is null) return elegidos;
        var porId = manifest.Artifacts.ToDictionary(a => a.Id, StringComparer.OrdinalIgnoreCase);
        void Incluir(string id)
        {
            if (!porId.TryGetValue(id, out var artefacto)) throw new InvalidDataException($"El componente «{id}» no existe en el manifiesto.");
            if (!elegidos.Add(id)) return;
            foreach (var dependencia in artefacto.DependsOn ?? []) Incluir(dependencia);
        }
        foreach (var requerido in manifest.Artifacts.Where(a => !a.Optional)) Incluir(requerido.Id);
        foreach (var id in pedidos) Incluir(id);
        return elegidos;
    }

    // ------------------------------------------------------------------ pequeñas acciones
    private void Examinar(JsonElement msg)
    {
        if (trabajando || rutaReparacion is not null) return;
        var actual = msg.TryGetProperty("actual", out var a) ? a.GetString() : null;
        using var dialogo = new FolderBrowserDialog
        {
            Description = "Elige la carpeta donde instalar D.A.R.K.",
            UseDescriptionForTitle = true,
            SelectedPath = !string.IsNullOrWhiteSpace(actual) && Directory.Exists(actual) ? actual : Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "DARK"),
        };
        if (dialogo.ShowDialog(this) == DialogResult.OK) Enviar(new { tipo = "destino", ruta = dialogo.SelectedPath });
    }

    private void AbrirEnlace(JsonElement msg)
    {
        if (manifest is null) return;
        var id = msg.TryGetProperty("id", out var i) ? i.GetString() : null;
        var cual = msg.TryGetProperty("cual", out var c) ? c.GetString() : null;
        var artefacto = manifest.Artifacts.FirstOrDefault(a => string.Equals(a.Id, id, StringComparison.OrdinalIgnoreCase));
        if (artefacto is null) return;
        var uri = cual == "licencia" ? artefacto.LicenseUri : artefacto.SourceUri;
        // Solo las direcciones del propio manifiesto firmado, y solo https.
        if (!Uri.TryCreate(uri, UriKind.Absolute, out var url) || url.Scheme != Uri.UriSchemeHttps) return;
        try
        {
            Process.Start(new ProcessStartInfo(url.AbsoluteUri) { UseShellExecute = true });
            if (cual == "licencia") licenciasRevisadas.Add(artefacto.Id);
        }
        catch (Exception error) when (error is Win32Exception or InvalidOperationException)
        {
            Enviar(new { tipo = "aviso", mensaje = "No se pudo abrir el enlace: " + error.Message });
        }
    }

    private void AbrirAvisos()
    {
        var avisos = rutaApp is null ? null : Path.Combine(rutaApp, "THIRD-PARTY-NOTICES.md");
        if (avisos is null || !File.Exists(avisos)) return;
        try { Process.Start(new ProcessStartInfo(avisos) { UseShellExecute = true }); }
        catch (Exception error) when (error is Win32Exception or InvalidOperationException or IOException)
        {
            Enviar(new { tipo = "aviso", mensaje = "No se pudieron abrir los avisos; están en " + avisos });
        }
    }

    /// <summary>«Abrir D.A.R.K.» o «Cerrar»: deja fijado el inicio con Windows y, si toca, lanza el Supervisor.</summary>
    private void AbrirDark(JsonElement msg, bool abrir)
    {
        var supervisor = rutaApp is null ? null : Path.Combine(rutaApp, "DarkSupervisor.exe");
        var hayApp = supervisor is not null && File.Exists(supervisor);
        if (hayApp && msg.TryGetProperty("inicio", out var inicio) && inicio.ValueKind is JsonValueKind.True or JsonValueKind.False)
        {
            try { InicioConWindows.Fijar(supervisor, inicio.GetBoolean()); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                          or System.Security.SecurityException)
            {
                MessageBox.Show(this, "No se pudo dejar D.A.R.K. abriéndose al encender el equipo. Puedes activarlo después en "
                    + "el Centro de configuración → Sistema.\n\n" + error.Message, "Inicio con Windows",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }
        if (abrir && hayApp)
        {
            try { Process.Start(new ProcessStartInfo(supervisor!) { UseShellExecute = true, WorkingDirectory = rutaApp! }); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException or Win32Exception)
            {
                MessageBox.Show(this, "No se pudo abrir D.A.R.K. Ábrelo desde el menú Inicio.\n\n" + error.Message,
                    "Abrir D.A.R.K.", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
        }
        Close();
    }

    // ------------------------------------------------------------------ instalar o reparar
    private async Task InstalarAsync(JsonElement msg)
    {
        if (manifest is null || trabajando) return;
        if (!(msg.TryGetProperty("acepto", out var acepto) && acepto.ValueKind == JsonValueKind.True))
        {
            Enviar(new { tipo = "error", mensaje = "Falta aceptar las condiciones.", recuperable = true });
            return;
        }
        var destino = rutaReparacion ?? (msg.TryGetProperty("destino", out var d) ? d.GetString()?.Trim() : null) ?? "";
        if (string.IsNullOrWhiteSpace(destino) || !Path.IsPathFullyQualified(destino))
        {
            Enviar(new { tipo = "error", mensaje = "Elige una carpeta de instalación válida.", recuperable = true });
            return;
        }
        if (!InstallerForm.IsSafeInstallTarget(destino, out var motivo))
        {
            Enviar(new { tipo = "error", mensaje = motivo, recuperable = true });
            return;
        }
        destino = Path.GetFullPath(destino);
        IReadOnlyList<ManifestArtifact> elegidos;
        IReadOnlyList<ManifestArtifact> ordenados;
        try
        {
            var pedidos = msg.TryGetProperty("seleccion", out var s) && s.ValueKind == JsonValueKind.Array
                ? s.EnumerateArray().Select(e => e.GetString() ?? "").Where(x => x.Length > 0).ToList() : [];
            var ids = ResolverSeleccion(pedidos);
            elegidos = manifest.Artifacts.Where(a => ids.Contains(a.Id)).ToList();
            ordenados = InstallerForm.OrderSelectedArtifacts(elegidos);
        }
        catch (InvalidDataException error)
        {
            Enviar(new { tipo = "error", mensaje = error.Message, recuperable = true });
            return;
        }
        var raizDescargas = InstallerForm.GetDownloadRoot(manifest.PayloadSha256);
        if (!InstallerForm.CanFitSelected(elegidos, destino, raizDescargas))
        {
            Enviar(new { tipo = "error", mensaje = "No se pudo confirmar espacio libre suficiente en el destino y en la carpeta de descargas reanudables.", recuperable = true });
            return;
        }

        trabajando = true;
        var token = cancellation.BeginRun();
        var totalBytes = elegidos.Sum(a => a.SizeBytes);
        Enviar(new { tipo = "inicio", orden = ordenados.Select(a => a.Id).ToArray(), totalBytes });
        try
        {
            await InstallerForm.SaveTermsAcceptanceAsync(elegidos, manifest.PayloadSha256, licenciasRevisadas);
            Directory.CreateDirectory(raizDescargas);
            using var descargador = new ArtifactDownloader(allowedHosts: hostsPermitidos);
            long baseBytes = 0;
            foreach (var artefacto in ordenados)
            {
                var ultimaFrac = -1d;
                var ultimoEnvio = Stopwatch.StartNew();
                // Progress<T> entrega los avisos en el hilo de la interfaz, algunos después de que este bucle
                // sume el artefacto a `baseBytes`: cada artefacto lleva su propia copia de la base, o esos
                // avisos tardíos contarían lo descargado dos veces (el 180 %).
                var baseDeEste = baseBytes;
                var informeCerrado = false;
                var informe = new Progress<DownloadProgress>(p =>
                {
                    if (informeCerrado) return;
                    var frac = p.TotalBytes <= 0 ? 0 : Math.Clamp((double)p.BytesDownloaded / p.TotalBytes, 0, 1);
                    // Unos diez avisos por segundo bastan para pintar; el último (100 %) siempre pasa.
                    if (frac < 1 && frac - ultimaFrac < 0.005 && ultimoEnvio.ElapsedMilliseconds < 100) return;
                    ultimaFrac = frac;
                    ultimoEnvio.Restart();
                    Enviar(new { tipo = "progreso", id = artefacto.Id, fase = "descargando", frac, hecho = baseDeEste + p.BytesDownloaded, total = totalBytes });
                });
                await descargador.DownloadAsync(manifest, artefacto.Id, raizDescargas, informe, token);
                informeCerrado = true;  // los avisos que aún no llegaron a la interfaz ya no cuentan
                baseBytes += artefacto.SizeBytes;
                // El descargador ya comprobó la huella antes de devolver: el componente está intacto.
                Enviar(new { tipo = "descargado", id = artefacto.Id, hecho = baseBytes, total = totalBytes });
            }

            var reinicioPendiente = false;
            string? appInstalada = null;
            string? versionPrevia = null;
            foreach (var artefacto in ordenados)
            {
                token.ThrowIfCancellationRequested();
                var paquete = InstallerForm.ResolveContainedPath(raizDescargas, artefacto.RelativePath);
                Enviar(new { tipo = "instalando", id = artefacto.Id, accion = InstallerForm.DescribeAction(artefacto.InstallAction) });
                if (artefacto.InstallAction == "extractZip")
                {
                    var destinoZip = InstallerForm.ResolveContainedPath(destino, artefacto.InstallTargetPath!);
                    // La aplicación se extrae por partes (núcleo, interfaz, gestor, voz, motor, avisos): cada una
                    // avisa de su avance y la página las enciende una a una.
                    var esLaApp = string.Equals(Path.GetFullPath(destinoZip), destino, StringComparison.OrdinalIgnoreCase);
                    Func<string, int>? orden = null;
                    Action<string, long>? alExtraer = null;
                    if (esLaApp)
                    {
                        var totales = PartesApp.Totales(paquete);
                        var hechas = new long[PartesApp.Todas.Count];
                        var ultimoAviso = new long[PartesApp.Todas.Count];
                        Enviar(new { tipo = "partes", partes = PartesApp.Todas.Select((p, i) => new { id = p.Id, bytes = totales[i] }).ToArray() });
                        orden = PartesApp.IndiceDe;
                        alExtraer = (ruta, tamano) =>
                        {
                            var i = PartesApp.IndiceDe(ruta);
                            hechas[i] += tamano;
                            var completa = hechas[i] >= totales[i];
                            // Unos pocos avisos por parte bastan; el último (completa) siempre pasa.
                            if (!completa && hechas[i] - ultimoAviso[i] < Math.Max(1, totales[i] / 40)) return;
                            ultimoAviso[i] = hechas[i];
                            var avance = new { tipo = "parte", id = PartesApp.Todas[i].Id, frac = totales[i] <= 0 ? 1d : Math.Min(1d, (double)hechas[i] / totales[i]), hecho = hechas.Sum(), total = totales.Sum() };
                            // Esto corre en el hilo de la extracción: el mensaje sale por el hilo de la interfaz, en orden.
                            BeginInvoke(() => Enviar(avance));
                        };
                    }
                    var previa = await Task.Run(() => InstallerForm.ExtractAndInstallSafely(paquete, destinoZip, destino,
                        artefacto.EstimatedInstalledBytes!.Value, orden, alExtraer));
                    if (string.Equals(Path.GetFullPath(destinoZip), destino, StringComparison.OrdinalIgnoreCase))
                    {
                        appInstalada = destinoZip;
                        versionPrevia = previa;
                    }
                }
                else if (artefacto.InstallAction == "runInstaller")
                {
                    using var proceso = InstallerForm.StartExternalSetup(paquete)
                        ?? throw new IOException($"No se pudo iniciar el instalador {artefacto.Id}.");
                    try
                    {
                        instaladorExternoAbierto = true;
                        Enviar(new { tipo = "externo", id = artefacto.Id });
                        await proceso.WaitForExitAsync();
                    }
                    finally { instaladorExternoAbierto = false; }
                    if (!artefacto.AllowedExitCodes!.Contains(proceso.ExitCode))
                        throw new InvalidOperationException($"El instalador {artefacto.Id} terminó con código {proceso.ExitCode}.");
                    if (InstallerExitCode.RequiresRestart(proceso.ExitCode)) reinicioPendiente = true;
                }
                Enviar(new { tipo = "instalado", id = artefacto.Id });
            }

            var advertencias = new List<string>();
            if (appInstalada is not null)
            {
                try
                {
                    var version = ordenados.FirstOrDefault(a => a.InstallAction == "extractZip" && a.InstallTargetPath == ".")?.Version ?? "desconocida";
                    UninstallManager.Register(appInstalada, version);
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                              or System.Security.SecurityException)
                {
                    advertencias.Add("No se pudo registrar la desinstalación por usuario. " + error.Message);
                }
                try { InstallerForm.CreateStartMenuShortcut(Path.Combine(appInstalada, "DarkSupervisor.exe")); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or COMException or InvalidOperationException)
                {
                    advertencias.Add("No se pudo crear el acceso del menú Inicio. " + error.Message);
                }
            }
            rutaApp = appInstalada;
            var avisos = appInstalada is null ? null : Path.Combine(appInstalada, "THIRD-PARTY-NOTICES.md");
            Enviar(new
            {
                tipo = "fin",
                ok = true,
                reinicio = reinicioPendiente,
                puedeAbrir = appInstalada is not null && File.Exists(Path.Combine(appInstalada, "DarkSupervisor.exe")) && !reinicioPendiente,
                hayAvisos = avisos is not null && File.Exists(avisos),
                versionAnterior = versionPrevia,
                advertencias,
            });
        }
        catch (OperationCanceledException)
        {
            Enviar(new { tipo = "cancelado", mensaje = "Cancelado. Lo descargado a medias se conserva para reanudar." });
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            Enviar(new { tipo = "error", mensaje = "No se completó: " + error.Message, recuperable = true });
        }
        finally
        {
            trabajando = false;
            cancellation.EndRun();
        }
    }

    // ------------------------------------------------------------------ desinstalar
    private async Task DesinstalarAsync()
    {
        if (modo != ModoInstalador.Desinstalar || trabajando || planDesinstalacion is null) return;
        trabajando = true;
        try
        {
            var plan = planDesinstalacion;
            var errorPaso = (Exception?)null;
            await Task.Run(() =>
            {
                try { UninstallManager.Ejecutar(plan, (id, fase) => Invoke(() => Enviar(new { tipo = "paso", id, fase }))); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                              or InvalidDataException or System.Security.SecurityException or Win32Exception)
                {
                    errorPaso = error;
                }
            });
            if (errorPaso is null) Enviar(new { tipo = "fin", ok = true });
            else Enviar(new { tipo = "error", mensaje = "No se pudo desinstalar D.A.R.K.: " + errorPaso.Message, recuperable = true });
        }
        finally { trabajando = false; }
    }
}

/// <summary>
/// Cómo se reparte la aplicación en partes que la página dibuja como nodos. Es solo una agrupación por carpeta del
/// mismo ZIP firmado: no cambia lo que se descarga ni lo que se verifica.
/// </summary>
internal static class PartesApp
{
    internal sealed record Parte(string Id);

    /// <summary>En el orden en que se extraen y se encienden.</summary>
    internal static readonly IReadOnlyList<Parte> Todas =
        [new("nucleo"), new("interfaz"), new("gestor"), new("voz"), new("motor"), new("avisos")];

    internal static int IndiceDe(string ruta)
    {
        var r = ruta.Replace("\\", "/");
        string id;
        if (r.StartsWith("ui/") || r.StartsWith("electron/")) id = "interfaz";
        else if (r.StartsWith("services/")) id = "gestor";
        else if (r.StartsWith("dark_python/plugins/")) id = "voz";
        else if (r.StartsWith("python/") || r.StartsWith("node/")) id = "motor";
        else if (r.StartsWith("third-party-notices/")
                 || (!r.Contains('/') && (r.EndsWith(".md", StringComparison.OrdinalIgnoreCase)
                                          || r.EndsWith(".txt", StringComparison.OrdinalIgnoreCase)))) id = "avisos";
        else id = "nucleo";
        for (var i = 0; i < Todas.Count; i++) if (Todas[i].Id == id) return i;
        return 0;
    }

    /// <summary>Bytes que ocupa cada parte una vez expandida, leídos del directorio central del ZIP.</summary>
    internal static long[] Totales(string zip)
    {
        var totales = new long[Todas.Count];
        using var archivo = System.IO.Compression.ZipFile.OpenRead(zip);
        foreach (var entrada in archivo.Entries)
            if (!entrada.FullName.EndsWith('/')) totales[IndiceDe(entrada.FullName)] += entrada.Length;
        return totales;
    }
}
