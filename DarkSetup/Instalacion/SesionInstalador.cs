using System.ComponentModel;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using DarkSetup.Downloads;
using DarkSetup.Hardware;
using DarkSetup.Manifest;

namespace DarkSetup.Instalacion;

/// <summary>Qué hace el instalador al abrirse: instalar, reparar una instalación o desinstalarla.</summary>
public enum ModoInstalador { Instalar, Reparar, Desinstalar }

/// <summary>Lo que hay que borrar al desinstalar: la carpeta de la app y los respaldos de versiones anteriores.</summary>
public sealed record PlanDesinstalacion(string InstallRoot, IReadOnlyList<string> Anteriores);

/// <summary>La ventana que muestra la página: WebView2 en Windows, WebKitGTK en Linux.</summary>
public interface IAnfitrionInstalador
{
    /// <summary>Manda un mensaje JSON a la página. Se puede llamar desde cualquier hilo; llegan en orden.</summary>
    void Enviar(string json);
    /// <summary>Diálogo para elegir carpeta; null si se cancela.</summary>
    string? ElegirCarpeta(string inicial);
    /// <summary>Abre una URL o un archivo con la aplicación del sistema; lanza si no puede.</summary>
    void AbrirExterno(string destino);
    /// <summary>Un aviso que no puede esperar a la página (la ventana ya se va a cerrar).</summary>
    void Avisar(string titulo, string mensaje);
    void Cerrar();
}

/// <summary>Lo que cada sistema hace a su manera alrededor de la carpeta instalada.</summary>
public interface IIntegracionSistema
{
    /// <summary>Dónde se propone instalar la app.</summary>
    string CarpetaPorDefecto { get; }
    /// <summary>Cómo llama el sistema al lugar donde aparecen las apps («el menú Inicio»).</summary>
    string NombreMenu { get; }
    /// <summary>Título del aviso si falla el inicio automático («Inicio con Windows»).</summary>
    string NombreInicio { get; }
    /// <summary>Deja constancia de la instalación para poder desinstalarla después.</summary>
    void Registrar(string raizApp, string version);
    void CrearAcceso(string supervisor);
    void FijarInicio(string supervisor, bool activo);
    void AbrirDark(string supervisor, string raizApp);
    PlanDesinstalacion PrepararDesinstalacion();
    void EjecutarDesinstalacion(PlanDesinstalacion plan, Action<string, string> paso);
    /// <summary>True si se puede ofrecer VLC (música y vídeo) porque no está en el equipo.</summary>
    bool OfrecerVlc => false;
    /// <summary>Descarga VLC; devuelve una función que abre su instalador y devuelve el código de salida.</summary>
    Task<Func<Task<int>>> DescargarVlcAsync(Action<double> progreso, CancellationToken token) =>
        throw new PlatformNotSupportedException();
}

/// <summary>
/// El instalador con la interfaz nueva (prototipos/instalador): una página web embebida —la misma ignición y el
/// mismo núcleo que D.A.R.K.— dentro de una ventana nativa. La página solo pinta y pregunta; lo que de verdad
/// importa (verificar el manifiesto firmado, comprobar el espacio, descargar con huella, extraer, registrar la
/// desinstalación) lo hace esta clase, igual en Windows y en Linux.
///
/// Habla con la página por mensajes JSON: la página manda <c>{op, ...}</c> y esta clase responde con
/// <c>{tipo, ...}</c>. La página nunca recibe rutas ni acciones que no haya pedido el usuario, y los
/// enlaces que abre salen de las URL del manifiesto, no de lo que mande la página.
/// </summary>
public sealed class SesionInstalador
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private readonly IAnfitrionInstalador ventana;
    private readonly IIntegracionSistema sistema;
    private readonly PaqueteInstalador paquete;
    private readonly ModoInstalador modo;
    private readonly string? rutaReparacion;
    private readonly RetryableCancellation cancellation = new();
    private readonly HashSet<string> licenciasRevisadas = new(StringComparer.OrdinalIgnoreCase);
    private IReadOnlySet<string> hostsPermitidos = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    private VerifiedManifest? manifest;
    private string? errorManifiesto;
    private PlanDesinstalacion? planDesinstalacion;
    private string? errorDesinstalacion;
    private bool trabajando;
    private bool instaladorExternoAbierto;
    private string? rutaApp;

    public SesionInstalador(IAnfitrionInstalador ventana, IIntegracionSistema sistema, PaqueteInstalador paquete,
        ModoInstalador modo, string? rutaReparacion = null)
    {
        this.ventana = ventana;
        this.sistema = sistema;
        this.paquete = paquete;
        this.modo = modo;
        this.rutaReparacion = rutaReparacion;
    }

    public static string Titulo(ModoInstalador modo) => modo switch
    {
        ModoInstalador.Reparar => Textos.T("D.A.R.K. — Reparar"),
        ModoInstalador.Desinstalar => Textos.T("D.A.R.K. — Desinstalar"),
        _ => "D.A.R.K. — Instalador",
    };

    /// <summary>
    /// La ventana pide cerrarse. Mientras se instala no se cierra: se cancela (lo descargado a medias se conserva
    /// para reanudar). Devuelve true si puede cerrarse ya.
    /// </summary>
    public bool PuedeCerrar()
    {
        if (!trabajando) return true;
        if (!instaladorExternoAbierto) cancellation.Cancel();
        return false;
    }

    private void Enviar(object datos) => ventana.Enviar(JsonSerializer.Serialize(datos, Json));

    // ------------------------------------------------------------------ mensajes de la página
    public async Task AlRecibirAsync(string crudo)
    {
        try
        {
            using var doc = JsonDocument.Parse(crudo);
            var msg = doc.RootElement;
            switch (msg.TryGetProperty("op", out var op) ? op.GetString() : null)
            {
                case "listo": await EnviarEstadoAsync(); break;
                case "idioma": Textos.Idioma = LeerIdioma(msg) ?? Textos.Idioma; break;
                case "examinar": Examinar(msg); break;
                case "instalar": await InstalarAsync(msg); break;
                case "cancelar": if (trabajando && !instaladorExternoAbierto) cancellation.Cancel(); break;
                case "enlace": AbrirEnlace(msg); break;
                case "avisos": AbrirAvisos(); break;
                case "vlc": await InstalarVlcAsync(); break;
                case "abrir": AbrirDark(msg, abrir: true); break;
                case "cerrar": AbrirDark(msg, abrir: false); break;
                case "desinstalar": await DesinstalarAsync(); break;
            }
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException or KeyNotFoundException)
        {
            Enviar(new { tipo = "error", mensaje = Textos.T("No entendí lo que pidió la pantalla: ") + error.Message });
        }
    }

    // ------------------------------------------------------------------ estado inicial
    private void CargarManifiesto()
    {
        manifest = null;
        errorManifiesto = null;
        try
        {
            var clavePublica = paquete.LeerClavePublica();
            var bytes = paquete.LeerManifiesto();
            hostsPermitidos = paquete.LeerHostsPermitidos().Select(l => l.Trim())
                .Where(l => l.Length > 0 && !l.StartsWith('#')).ToHashSet(StringComparer.OrdinalIgnoreCase);
            if (hostsPermitidos.Count == 0) throw new InvalidDataException(Textos.T("Falta la lista de hosts HTTPS aprobados."));
            manifest = ManifestManager.Verify(bytes, clavePublica, allowedSourceHosts: hostsPermitidos);
            if (paquete.TermsVersion.Contains("draft", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(Textos.T("Las condiciones actuales siguen en borrador y no pueden aceptarse para una instalación de lanzamiento."));
            if (!string.Equals(manifest.Payload.TermsVersion, paquete.TermsVersion, StringComparison.Ordinal))
                throw new InvalidDataException(Textos.T("La versión de condiciones no coincide con la versión incluida en el manifiesto firmado."));
            if (!string.Equals(manifest.Payload.TermsSha256, paquete.TermsSha256, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(Textos.T("El texto de condiciones no coincide con el SHA-256 firmado en el manifiesto."));
            if (manifest.Artifacts.Count == 0)
                throw new InvalidDataException(Textos.T("El manifiesto verificado no declara componentes descargables."));
            // Un manifiesto firmado sirve a un solo sistema: el de Linux no se instala en Windows ni al revés.
            var propia = PasosInstalacion.ArquitecturaPropia;
            if (manifest.Artifacts.FirstOrDefault(a => a.Architecture != "any" && a.Architecture != propia) is { } ajeno)
                throw new InvalidDataException(Textos.T("Este paquete es para {0} y este equipo es {1}.", ajeno.Architecture, propia));
            if (manifest.Artifacts.Any(item => item.Kind == "model"))
                throw new InvalidDataException(Textos.T("El manifiesto principal contiene modelos. Los modelos se eligen y descargan después, durante la configuración inicial."));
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
            try { planDesinstalacion = sistema.PrepararDesinstalacion(); errorDesinstalacion = null; }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                          or InvalidDataException or System.Security.SecurityException)
            {
                planDesinstalacion = null;
                errorDesinstalacion = error.Message;
            }
        }
        var destino = rutaReparacion ?? sistema.CarpetaPorDefecto;
        var equipo = await Task.Run(() => LeerEquipo(destino));
        var requeridos = ResolverSeleccion(Array.Empty<string>());
        Enviar(new
        {
            tipo = "estado",
            idioma = Textos.Idioma,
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
                version = paquete.TermsVersion,
                huella = paquete.TermsSha256,
                texto = paquete.Terms,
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
                accion = Textos.T(PasosInstalacion.DescribeAction(a.InstallAction)),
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
            if (!porId.TryGetValue(id, out var artefacto)) throw new InvalidDataException(Textos.T("El componente «{0}» no existe en el manifiesto.", id));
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
        var inicial = !string.IsNullOrWhiteSpace(actual) && Directory.Exists(actual)
            ? actual
            : Path.GetDirectoryName(sistema.CarpetaPorDefecto) ?? sistema.CarpetaPorDefecto;
        var elegida = ventana.ElegirCarpeta(inicial);
        if (elegida is not null) Enviar(new { tipo = "destino", ruta = elegida });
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
            ventana.AbrirExterno(url.AbsoluteUri);
            if (cual == "licencia") licenciasRevisadas.Add(artefacto.Id);
        }
        catch (Exception error) when (error is Win32Exception or InvalidOperationException or IOException)
        {
            Enviar(new { tipo = "aviso", mensaje = Textos.T("No se pudo abrir el enlace: ") + error.Message });
        }
    }

    private void AbrirAvisos()
    {
        var avisos = rutaApp is null ? null : Path.Combine(rutaApp, "THIRD-PARTY-NOTICES.md");
        if (avisos is null || !File.Exists(avisos)) return;
        try { ventana.AbrirExterno(avisos); }
        catch (Exception error) when (error is Win32Exception or InvalidOperationException or IOException)
        {
            Enviar(new { tipo = "aviso", mensaje = Textos.T("No se pudieron abrir los avisos; están en ") + avisos });
        }
    }

    /// <summary>«Abrir D.A.R.K.» o «Cerrar»: deja fijado el inicio automático y, si toca, lanza el Supervisor.</summary>
    private void AbrirDark(JsonElement msg, bool abrir)
    {
        var supervisor = rutaApp is null ? null : Path.Combine(rutaApp, PasosInstalacion.NombreSupervisor);
        var hayApp = supervisor is not null && File.Exists(supervisor);
        if (hayApp && msg.TryGetProperty("inicio", out var inicio) && inicio.ValueKind is JsonValueKind.True or JsonValueKind.False)
        {
            try { sistema.FijarInicio(supervisor!, inicio.GetBoolean()); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                          or System.Security.SecurityException)
            {
                ventana.Avisar(Textos.T(sistema.NombreInicio), Textos.T("No se pudo dejar D.A.R.K. abriéndose al encender el equipo. Puedes activarlo después en el Centro de configuración → Sistema.")
                    + "\n\n" + error.Message);
            }
        }
        if (abrir && hayApp)
        {
            try { sistema.AbrirDark(supervisor!, rutaApp!); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException or Win32Exception)
            {
                ventana.Avisar(Textos.T("Abrir D.A.R.K."), Textos.T("No se pudo abrir D.A.R.K. Ábrelo desde {0}.", Textos.T(sistema.NombreMenu)) + "\n\n" + error.Message);
                return;
            }
        }
        ventana.Cerrar();
    }

    // ------------------------------------------------------------------ instalar o reparar
    private static string? LeerIdioma(JsonElement msg) =>
        msg.TryGetProperty("idioma", out var idioma) && idioma.ValueKind == JsonValueKind.String
        && idioma.GetString() is "es" or "en" or "ur" ? idioma.GetString() : null;

    private async Task InstalarAsync(JsonElement msg)
    {
        if (manifest is null || trabajando) return;
        if (!(msg.TryGetProperty("acepto", out var acepto) && acepto.ValueKind == JsonValueKind.True))
        {
            Enviar(new { tipo = "error", mensaje = Textos.T("Falta aceptar las condiciones."), recuperable = true });
            return;
        }
        var destino = rutaReparacion ?? (msg.TryGetProperty("destino", out var d) ? d.GetString()?.Trim() : null) ?? "";
        if (string.IsNullOrWhiteSpace(destino) || !Path.IsPathFullyQualified(destino))
        {
            Enviar(new { tipo = "error", mensaje = Textos.T("Elige una carpeta de instalación válida."), recuperable = true });
            return;
        }
        if (!PasosInstalacion.IsSafeInstallTarget(destino, out var motivo))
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
            ordenados = PasosInstalacion.OrderSelectedArtifacts(elegidos);
        }
        catch (InvalidDataException error)
        {
            Enviar(new { tipo = "error", mensaje = error.Message, recuperable = true });
            return;
        }
        var raizDescargas = PasosInstalacion.GetDownloadRoot(manifest.PayloadSha256);
        if (!PasosInstalacion.CanFitSelected(elegidos, destino, raizDescargas))
        {
            Enviar(new { tipo = "error", mensaje = Textos.T("No se pudo confirmar espacio libre suficiente en el destino y en la carpeta de descargas reanudables."), recuperable = true });
            return;
        }

        trabajando = true;
        var token = cancellation.BeginRun();
        var totalBytes = elegidos.Sum(a => a.SizeBytes);
        Enviar(new { tipo = "inicio", orden = ordenados.Select(a => a.Id).ToArray(), totalBytes });
        try
        {
            await PasosInstalacion.SaveTermsAcceptanceAsync(paquete, elegidos, manifest.PayloadSha256, licenciasRevisadas);
            await PasosInstalacion.SaveLanguageAsync(LeerIdioma(msg));
            Directory.CreateDirectory(raizDescargas);
            // Bundle sin red (Tester): si el paquete viaja junto al instalador se copia de ahí; la huella firmada
            // se comprueba igual que en una descarga.
            var bundleLocal = ordenados.All(a => File.Exists(PasosInstalacion.ResolveContainedPath(AppContext.BaseDirectory, a.RelativePath)))
                ? AppContext.BaseDirectory : null;
            using var descargador = new ArtifactDownloader(allowedHosts: hostsPermitidos, localBundleRoot: bundleLocal);
            long baseBytes = 0;
            foreach (var artefacto in ordenados)
            {
                var ultimaFrac = -1d;
                var ultimoEnvio = Stopwatch.StartNew();
                // Los avisos de progreso pueden llegar después de que este bucle sume el artefacto a `baseBytes`:
                // cada artefacto lleva su propia copia de la base, o esos avisos tardíos contarían lo descargado
                // dos veces (el 180 %).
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
                var paqueteZip = PasosInstalacion.ResolveContainedPath(raizDescargas, artefacto.RelativePath);
                Enviar(new { tipo = "instalando", id = artefacto.Id, accion = Textos.T(PasosInstalacion.DescribeAction(artefacto.InstallAction)) });
                if (artefacto.InstallAction == "extractZip")
                {
                    var destinoZip = PasosInstalacion.ResolveContainedPath(destino, artefacto.InstallTargetPath!);
                    // La aplicación se extrae por partes (núcleo, interfaz, gestor, voz, motor, avisos): cada una
                    // avisa de su avance y la página las enciende una a una.
                    var esLaApp = string.Equals(Path.GetFullPath(destinoZip), destino, PasosInstalacion.ComparacionRutas);
                    Func<string, int>? orden = null;
                    Action<string, long>? alExtraer = null;
                    if (esLaApp)
                    {
                        var totales = PartesApp.Totales(paqueteZip);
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
                            // Esto corre en el hilo de la extracción; la ventana entrega los mensajes en orden.
                            Enviar(new { tipo = "parte", id = PartesApp.Todas[i].Id, frac = totales[i] <= 0 ? 1d : Math.Min(1d, (double)hechas[i] / totales[i]), hecho = hechas.Sum(), total = totales.Sum() });
                        };
                    }
                    var previa = await Task.Run(() => PasosInstalacion.ExtractAndInstallSafely(paqueteZip, destinoZip, destino,
                        artefacto.EstimatedInstalledBytes!.Value, orden, alExtraer));
                    if (esLaApp)
                    {
                        appInstalada = destinoZip;
                        versionPrevia = previa;
                    }
                }
                else if (artefacto.InstallAction == "runInstaller")
                {
                    using var proceso = PasosInstalacion.StartExternalSetup(paqueteZip)
                        ?? throw new IOException(Textos.T("No se pudo iniciar el instalador {0}.", artefacto.Id));
                    try
                    {
                        instaladorExternoAbierto = true;
                        Enviar(new { tipo = "externo", id = artefacto.Id });
                        await proceso.WaitForExitAsync();
                    }
                    finally { instaladorExternoAbierto = false; }
                    if (!artefacto.AllowedExitCodes!.Contains(proceso.ExitCode))
                        throw new InvalidOperationException(Textos.T("El instalador {0} terminó con código {1}.", artefacto.Id, proceso.ExitCode));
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
                    sistema.Registrar(appInstalada, version);
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                              or System.Security.SecurityException)
                {
                    advertencias.Add(Textos.T("No se pudo registrar la desinstalación por usuario. ") + error.Message);
                }
                try { sistema.CrearAcceso(Path.Combine(appInstalada, PasosInstalacion.NombreSupervisor)); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException
                                              or System.Runtime.InteropServices.COMException or InvalidOperationException)
                {
                    advertencias.Add(Textos.T("No se pudo crear el acceso en {0}. ", Textos.T(sistema.NombreMenu)) + error.Message);
                }
            }
            rutaApp = appInstalada;
            PasosInstalacion.BorrarDescargas();
            var avisos = appInstalada is null ? null : Path.Combine(appInstalada, "THIRD-PARTY-NOTICES.md");
            Enviar(new
            {
                tipo = "fin",
                ok = true,
                reinicio = reinicioPendiente,
                puedeAbrir = appInstalada is not null && File.Exists(Path.Combine(appInstalada, PasosInstalacion.NombreSupervisor)) && !reinicioPendiente,
                hayAvisos = avisos is not null && File.Exists(avisos),
                ofrecerVlc = sistema.OfrecerVlc,
                versionAnterior = versionPrevia,
                advertencias,
            });
        }
        catch (OperationCanceledException)
        {
            Enviar(new { tipo = "cancelado", mensaje = Textos.T("Cancelado. Lo descargado a medias se conserva para reanudar.") });
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            Enviar(new { tipo = "error", mensaje = Textos.T("No se completó: ") + error.Message, recuperable = true });
        }
        finally
        {
            trabajando = false;
            cancellation.EndRun();
        }
    }

    // ------------------------------------------------------------------ VLC (opcional, al terminar)
    /// <summary>La persona pidió VLC en la pantalla final. Si falla, D.A.R.K. ya está instalado: solo se dice.</summary>
    private async Task InstalarVlcAsync()
    {
        if (trabajando || rutaApp is null || !sistema.OfrecerVlc) return;
        trabajando = true;
        var token = cancellation.BeginRun();
        try
        {
            var ultimo = -1;
            var abrirInstalador = await sistema.DescargarVlcAsync(frac =>
            {
                var pct = (int)(frac * 100);
                if (pct == ultimo) return;
                ultimo = pct;
                Enviar(new { tipo = "vlc", fase = "descargando", pct });
            }, token);
            Enviar(new { tipo = "vlc", fase = "instalando" });
            instaladorExternoAbierto = true;
            var codigo = await abrirInstalador();
            Enviar(sistema.OfrecerVlc
                ? new { tipo = "vlc", fase = "error", mensaje = Textos.T("VLC no quedó instalado (código {0}).", codigo) }
                : new { tipo = "vlc", fase = "listo", mensaje = "" });
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested)
        {
            Enviar(new { tipo = "vlc", fase = "error", mensaje = Textos.T("Descarga de VLC cancelada.") });
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            Enviar(new { tipo = "vlc", fase = "error", mensaje = Textos.T("No se pudo instalar VLC: ") + error.Message });
        }
        finally
        {
            instaladorExternoAbierto = false;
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
                try { sistema.EjecutarDesinstalacion(plan, (id, fase) => Enviar(new { tipo = "paso", id, fase })); }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                              or InvalidDataException or System.Security.SecurityException or Win32Exception)
                {
                    errorPaso = error;
                }
            });
            if (errorPaso is null)
            {
                PasosInstalacion.BorrarDescargas();
                Enviar(new { tipo = "fin", ok = true });
            }
            else Enviar(new { tipo = "error", mensaje = Textos.T("No se pudo desinstalar D.A.R.K.: ") + errorPaso.Message, recuperable = true });
        }
        finally { trabajando = false; }
    }
}
