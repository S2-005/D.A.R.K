using System.ComponentModel;
using System.Diagnostics;
using DarkSetup.Downloads;
using DarkSetup.Manifest;

namespace DarkSetup.Instalacion;

/// <summary>
/// Los pasos de instalar que no dependen de la ventana ni del sistema: ordenar lo elegido, comprobar el espacio y
/// la carpeta, extraer con respaldo de la versión anterior y dejar constancia de las condiciones aceptadas.
/// Los usan el instalador de Windows (las dos interfaces) y el de Linux.
/// </summary>
public static class PasosInstalacion
{
    /// <summary>El ejecutable que abre D.A.R.K. instalado: con .exe en Windows, sin extensión en Linux.</summary>
    public static string NombreSupervisor => OperatingSystem.IsWindows() ? "DarkSupervisor.exe" : "DarkSupervisor";

    /// <summary>Las rutas de Windows no distinguen mayúsculas; las de Linux sí.</summary>
    public static StringComparison ComparacionRutas =>
        OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal;

    /// <summary>La arquitectura de los artefactos que este equipo puede instalar (<c>win-x64</c> o <c>linux-x64</c>).</summary>
    public static string ArquitecturaPropia => OperatingSystem.IsWindows() ? "win-x64" : "linux-x64";

    /// <summary>
    /// Los datos del usuario (configuración, tareas, modelos, logs), que instalar o desinstalar nunca borra:
    /// <c>%LOCALAPPDATA%\DARK</c> en Windows y <c>$XDG_DATA_HOME/dark</c> en Linux (la misma que usa el Núcleo).
    /// </summary>
    public static string CarpetaDatos => OperatingSystem.IsWindows()
        ? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "DARK")
        : Path.Combine(Environment.GetEnvironmentVariable("XDG_DATA_HOME") is { Length: > 0 } xdg && Path.IsPathRooted(xdg)
            ? xdg
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".local", "share"), "dark");

    public static long? GetAvailableBytes(string path)
    {
        try
        {
            var fullPath = Path.GetFullPath(path);
            // En Linux la raíz de Path es «/»: se mira el punto de montaje más largo que contiene la ruta.
            if (!OperatingSystem.IsWindows())
            {
                var montaje = DriveInfo.GetDrives()
                    .Where(d => d.IsReady && IsSameOrChildPath(fullPath, d.RootDirectory.FullName))
                    .OrderByDescending(d => d.RootDirectory.FullName.Length).FirstOrDefault();
                return montaje?.AvailableFreeSpace;
            }
            var root = Path.GetPathRoot(fullPath);
            if (string.IsNullOrWhiteSpace(root)) return null;
            return new DriveInfo(root).AvailableFreeSpace;
        }
        catch (Exception error) when (error is ArgumentException or IOException or UnauthorizedAccessException or NotSupportedException)
        {
            return null;
        }
    }

    /// <summary>El volumen que contiene la ruta (la unidad en Windows, el punto de montaje en Linux).</summary>
    public static string? VolumenDe(string path)
    {
        var fullPath = Path.GetFullPath(path);
        if (OperatingSystem.IsWindows()) return Path.GetPathRoot(fullPath);
        return DriveInfo.GetDrives()
            .Where(d => d.IsReady && IsSameOrChildPath(fullPath, d.RootDirectory.FullName))
            .OrderByDescending(d => d.RootDirectory.FullName.Length).FirstOrDefault()?.RootDirectory.FullName;
    }

    public static string FormatBytes(long bytes) => bytes >= 1024L * 1024 * 1024
        ? $"{bytes / (1024d * 1024 * 1024):0.00} GB"
        : $"{bytes / (1024d * 1024):0.0} MB";

    public static IReadOnlyList<ManifestArtifact> OrderSelectedArtifacts(IEnumerable<ManifestArtifact> selected)
    {
        var byId = selected.ToDictionary(artifact => artifact.Id, StringComparer.Ordinal);
        var ordered = new List<ManifestArtifact>(byId.Count);
        var visited = new HashSet<string>(StringComparer.Ordinal);
        void Visit(ManifestArtifact artifact)
        {
            if (!visited.Add(artifact.Id)) return;
            foreach (var dependencyId in artifact.DependsOn!)
            {
                if (!byId.TryGetValue(dependencyId, out var dependency))
                    throw new InvalidDataException(Textos.T("{0} requiere seleccionar también {1}.", artifact.DisplayName, dependencyId));
                Visit(dependency);
            }
            ordered.Add(artifact);
        }
        foreach (var artifact in byId.Values) Visit(artifact);
        return ordered;
    }

    public static long RequiredStorageBytes(IEnumerable<ManifestArtifact> selected) => selected.Sum(artifact =>
        checked(artifact.SizeBytes + (artifact.EstimatedInstalledBytes ?? 0)));

    public static string GetDownloadRoot(string manifestDigest)
    {
        if (manifestDigest.Length != 64 || manifestDigest.Any(character => !Uri.IsHexDigit(character)))
            throw new InvalidDataException(Textos.T("El identificador de descargas del manifiesto no es un SHA-256 válido."));
        return Path.Combine(CarpetaDescargas, manifestDigest.ToLowerInvariant());
    }

    /// <summary>Los paquetes descargados (~600 MB cada uno): solo sirven para reanudar una instalación a medias.</summary>
    public static string CarpetaDescargas => Path.Combine(CarpetaDatos, "setup", "downloads");

    /// <summary>
    /// Tras instalar o desinstalar con éxito las descargas ya no sirven: se borran todas, también las de
    /// versiones anteriores. Si algo las tiene abiertas se quedan; no es motivo para dar la instalación por fallida.
    /// </summary>
    public static void BorrarDescargas()
    {
        try
        {
            if (Directory.Exists(CarpetaDescargas)) Directory.Delete(CarpetaDescargas, recursive: true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
        }
    }

    public static bool CanFitSelected(IEnumerable<ManifestArtifact> selected, string target, string downloadRoot)
    {
        if (!IsSafeInstallTarget(target, out _)) return false;
        var artifacts = selected.ToArray();
        var downloads = artifacts.Sum(item => item.SizeBytes);
        var installed = artifacts.Sum(item => item.EstimatedInstalledBytes ?? 0);
        var targetFree = GetAvailableBytes(target);
        var downloadsFree = GetAvailableBytes(downloadRoot);
        if (targetFree is null || downloadsFree is null) return false;
        return string.Equals(VolumenDe(target), VolumenDe(downloadRoot), ComparacionRutas)
            ? targetFree >= checked(downloads + installed)
            : targetFree >= installed && downloadsFree >= downloads;
    }

    public static bool IsSafeInstallTarget(string target, out string reason)
    {
        try
        {
            var fullTarget = Path.TrimEndingDirectorySeparator(Path.GetFullPath(target));
            var volumeRoot = Path.GetPathRoot(Path.GetFullPath(target));
            if (string.IsNullOrWhiteSpace(volumeRoot)
                || string.Equals(fullTarget, Path.TrimEndingDirectorySeparator(volumeRoot), ComparacionRutas)
                || fullTarget.Length == 0)
            {
                reason = Textos.T("No se puede instalar DARK en la raíz de una unidad.");
                return false;
            }

            var protectedPaths = new List<string>
            {
                CarpetaDatos,
                Path.Combine(Path.GetTempPath(), "DARK"),
            };
            if (OperatingSystem.IsWindows())
                protectedPaths.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "Temp", "DARK"));
            else
            {
                // La carpeta personal (o una que la contenga) no puede ser la de la app: desinstalar la borraría.
                var personal = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                if (personal.Length > 0 && IsSameOrChildPath(personal, fullTarget))
                {
                    reason = Textos.T("Elige una carpeta dentro de tu carpeta personal, no la carpeta personal ni una que la contenga.");
                    return false;
                }
            }
            foreach (var protectedPath in protectedPaths.Select(p => Path.TrimEndingDirectorySeparator(Path.GetFullPath(p))))
            {
                if (PathsOverlap(fullTarget, protectedPath))
                {
                    reason = Textos.T("Elige una carpeta fuera de las rutas de datos compartidos y temporales de DARK. La aplicación y sus datos deben permanecer separados para que actualizar o desinstalar no borre tus archivos.");
                    return false;
                }
            }

            reason = string.Empty;
            return true;
        }
        catch (Exception error) when (error is ArgumentException or IOException or UnauthorizedAccessException or NotSupportedException)
        {
            reason = Textos.T("La ruta de instalación no es válida: ") + error.Message;
            return false;
        }
    }

    public static bool PathsOverlap(string first, string second) => IsSameOrChildPath(first, second)
        || IsSameOrChildPath(second, first);

    public static bool IsSameOrChildPath(string candidate, string parent)
    {
        candidate = Path.TrimEndingDirectorySeparator(Path.GetFullPath(candidate));
        parent = Path.TrimEndingDirectorySeparator(Path.GetFullPath(parent));
        return string.Equals(candidate, parent, ComparacionRutas)
            || candidate.StartsWith(Path.EndsInDirectorySeparator(parent) ? parent : parent + Path.DirectorySeparatorChar,
                ComparacionRutas);
    }

    /// <summary>
    /// Extrae el ZIP en una carpeta de paso y la cambia por la de destino; la versión anterior queda como respaldo
    /// (<c>.previous-…</c>) y se devuelve su ruta. Si el destino es la raíz de la app, el ZIP tiene que traer el
    /// Supervisor de este sistema y <c>config/runtime.json</c>.
    /// </summary>
    public static string? ExtractAndInstallSafely(string archivePath, string destination, string installRoot,
        long maximumExpandedBytes, Func<string, int>? ordenDeEntrada = null, Action<string, long>? alExtraer = null)
    {
        var fullDestination = Path.GetFullPath(destination);
        var fullRoot = Path.GetFullPath(installRoot);
        var staging = fullDestination + ".installing-" + Guid.NewGuid().ToString("N");
        var backup = fullDestination + ".previous-" + DateTime.UtcNow.ToString("yyyyMMddHHmmss")
            + "-" + Guid.NewGuid().ToString("N");
        var isAppRoot = string.Equals(Path.TrimEndingDirectorySeparator(fullDestination),
            Path.TrimEndingDirectorySeparator(fullRoot), ComparacionRutas);

        if (File.Exists(fullDestination))
            throw new IOException(Textos.T("La ruta de instalación ya está ocupada por un archivo."));
        if (Directory.Exists(fullDestination) && (File.GetAttributes(fullDestination) & FileAttributes.ReparsePoint) != 0)
            throw new InvalidDataException(Textos.T("La carpeta de instalación es un punto de reanálisis."));

        ZipExtractor.ExtractSafely(archivePath, staging, maximumExpandedBytes, ordenDeEntrada, alExtraer);
        var extractedRoot = staging;
        if (isAppRoot && (!File.Exists(Path.Combine(extractedRoot, NombreSupervisor))
            || !File.Exists(Path.Combine(extractedRoot, "config", "runtime.json"))))
        {
            Directory.Delete(staging, recursive: true);
            throw new InvalidDataException(Textos.T("El ZIP no contiene un layout instalable de D.A.R.K."));
        }

        var hadExistingInstall = Directory.Exists(fullDestination);
        if (hadExistingInstall)
        {
            var existingIsApp = isAppRoot && File.Exists(Path.Combine(fullDestination, NombreSupervisor))
                && File.Exists(Path.Combine(fullDestination, "config", "runtime.json"));
            var existingIsEmpty = !Directory.EnumerateFileSystemEntries(fullDestination).Any();
            if (!existingIsApp && !existingIsEmpty)
            {
                Directory.Delete(staging, recursive: true);
                throw new IOException(Textos.T("La carpeta elegida ya contiene archivos ajenos a DARK; no se sobrescribió."));
            }
            if (existingIsApp) ProcesosInstalados.EnsureStopped(fullDestination, "actualizar su carpeta de aplicación");
            if (existingIsEmpty) Directory.Delete(fullDestination);
            else Directory.Move(fullDestination, backup);
        }

        try
        {
            Directory.Move(staging, fullDestination);
        }
        catch
        {
            if (!Directory.Exists(fullDestination) && Directory.Exists(backup))
                Directory.Move(backup, fullDestination);
            if (Directory.Exists(staging)) Directory.Delete(staging, recursive: true);
            throw;
        }
        return Directory.Exists(backup) ? backup : null;
    }

    public static async Task SaveTermsAcceptanceAsync(PaqueteInstalador paquete, IReadOnlyList<ManifestArtifact> selected,
        string manifestSha256, IReadOnlySet<string> reviewedLicenseArtifactIds)
    {
        var directory = Path.Combine(CarpetaDatos, "setup");
        Directory.CreateDirectory(directory);
        var path = Path.Combine(directory, "terms-acceptance.json");
        var temporary = path + ".tmp";
        var record = new
        {
            schemaVersion = 1,
            termsVersion = paquete.TermsVersion,
            termsSha256 = paquete.TermsSha256,
            manifestSha256,
            acceptedAtUtc = DateTimeOffset.UtcNow,
            selectedComponents = selected.Select(artifact => new
            {
                artifact.Id, artifact.Version, artifact.LicenseId, artifact.LicenseUri,
                licenseLinkOpened = reviewedLicenseArtifactIds.Contains(artifact.Id),
            }).ToArray(),
            reviewedLicenseComponentIds = selected.Where(artifact => reviewedLicenseArtifactIds.Contains(artifact.Id))
                .Select(artifact => artifact.Id).ToArray(),
        };
        await File.WriteAllTextAsync(temporary, System.Text.Json.JsonSerializer.Serialize(record));
        File.Move(temporary, path, overwrite: true);
    }

    /// <summary>Deja el idioma elegido al instalar donde lo lee el Núcleo (<c>setup/idioma.json</c>).
    /// Sin elección (reparar o actualizar sin tocar nada) no se pisa lo que hubiera.</summary>
    public static async Task SaveLanguageAsync(string? idioma, string? carpetaDatos = null)
    {
        if (idioma is not ("es" or "en" or "ur")) return;
        var directory = Path.Combine(carpetaDatos ?? CarpetaDatos, "setup");
        Directory.CreateDirectory(directory);
        var path = Path.Combine(directory, "idioma.json");
        var temporary = path + ".tmp";
        await File.WriteAllTextAsync(temporary, System.Text.Json.JsonSerializer.Serialize(new { idioma }));
        File.Move(temporary, path, overwrite: true);
    }

    /// <summary>El idioma guardado en el equipo, o null si no hay ninguno que sirva.</summary>
    public static string? ReadLanguage(string? carpetaDatos = null)
    {
        try
        {
            var path = Path.Combine(carpetaDatos ?? CarpetaDatos, "setup", "idioma.json");
            using var documento = System.Text.Json.JsonDocument.Parse(File.ReadAllText(path));
            var idioma = documento.RootElement.GetProperty("idioma").GetString();
            return idioma is "es" or "en" or "ur" ? idioma : null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Text.Json.JsonException or InvalidOperationException or KeyNotFoundException)
        {
            return null;
        }
    }

    public static string DescribeAction(string action) => action switch
    {
        "extractZip" => "Extraer ZIP",
        "runInstaller" => "Ejecutar instalador",
        _ => "Guardar archivo",
    };

    public static Process? StartExternalSetup(string path) => Process.Start(new ProcessStartInfo(path)
    {
        UseShellExecute = true,
        WorkingDirectory = Path.GetDirectoryName(path)!,
    });

    public static string ResolveContainedPath(string root, string relative)
    {
        if (string.IsNullOrWhiteSpace(relative) || Path.IsPathRooted(relative)
            || relative.Contains(':') || relative.Contains('\0'))
            throw new InvalidDataException(Textos.T("La ruta de instalación no es relativa ni segura."));
        var fullRoot = Path.GetFullPath(root);
        var target = Path.GetFullPath(Path.Combine(fullRoot, relative.Replace('/', Path.DirectorySeparatorChar)));
        if (string.Equals(target, fullRoot, ComparacionRutas)) return target;
        var prefix = Path.EndsInDirectorySeparator(fullRoot) ? fullRoot : fullRoot + Path.DirectorySeparatorChar;
        if (!target.StartsWith(prefix, ComparacionRutas))
            throw new InvalidDataException(Textos.T("La ruta solicitada sale de la carpeta de instalación."));
        return target;
    }
}

/// <summary>Los mensajes que el instalador muestra, en el idioma de quien instala. La clave es la frase en
/// español; lo que no esté en la tabla se muestra tal cual.</summary>
public static class Textos
{
    public static string Idioma { get; set; } = PasosInstalacion.ReadLanguage() ?? "es";

    private static readonly Dictionary<string, (string En, string Ur)> Tabla = new(StringComparer.Ordinal)
    {
        ["actualizar su carpeta de aplicación"] = ("updating its application folder", "اس کے ایپلیکیشن فولڈر کو اپ ڈیٹ کرنے"),
        ["No se puede instalar DARK en la raíz de una unidad."] = ("DARK can't be installed in the root of a drive.", "DARK کو ڈرائیو کی جڑ میں نصب نہیں کیا جا سکتا۔"),
        ["Elige una carpeta dentro de tu carpeta personal, no la carpeta personal ni una que la contenga."] = ("Choose a folder inside your home folder, not the home folder itself or one that contains it.", "اپنے ذاتی فولڈر کے اندر کوئی فولڈر چنیں، خود ذاتی فولڈر یا اسے رکھنے والا فولڈر نہیں۔"),
        ["Elige una carpeta fuera de las rutas de datos compartidos y temporales de DARK. La aplicación y sus datos deben permanecer separados para que actualizar o desinstalar no borre tus archivos."] = ("Choose a folder outside DARK's shared and temporary data paths. The app and its data must stay apart so that updating or uninstalling never deletes your files.", "DARK کے مشترکہ اور عارضی ڈیٹا کے راستوں سے باہر کوئی فولڈر چنیں۔ ایپ اور اس کا ڈیٹا الگ رہنے چاہئیں تاکہ اپ ڈیٹ یا ان انسٹال سے آپ کی فائلیں نہ مٹیں۔"),
        ["La ruta de instalación no es válida: "] = ("The installation path isn't valid: ", "انسٹالیشن کا راستہ درست نہیں: "),
        ["No se completó: "] = ("It couldn't be completed: ", "مکمل نہیں ہو سکا: "),
        ["No se pudo dejar D.A.R.K. abriéndose al encender el equipo. Puedes activarlo después en el Centro de configuración → Sistema."] = ("D.A.R.K. couldn't be set to open when the computer starts. You can turn it on later in the Configuration Center → System.", "D.A.R.K. کو کمپیوٹر چلنے پر خود کھلنے کے لیے مقرر نہیں کیا جا سکا۔ آپ بعد میں کنفیگریشن سینٹر → سسٹم میں اسے آن کر سکتے ہیں۔"),
        ["No se pudo abrir D.A.R.K. Ábrelo desde {0}."] = ("D.A.R.K. couldn't be opened. Open it from {0}.", "D.A.R.K. نہیں کھل سکا۔ اسے {0} سے کھولیں۔"),
        ["Abrir D.A.R.K."] = ("Open D.A.R.K.", "D.A.R.K. کھولیں"),
        ["el menú Inicio"] = ("the Start menu", "اسٹارٹ مینو"),
        ["el menú de aplicaciones"] = ("the applications menu", "ایپلیکیشنز مینو"),
        ["Inicio con Windows"] = ("Start with Windows", "Windows کے ساتھ آغاز"),
        ["Inicio con la sesión"] = ("Start at sign-in", "لاگ ان کے ساتھ آغاز"),
        ["El artefacto {0} no está en el manifiesto verificado."] = ("Artifact {0} isn't in the verified manifest.", "آرٹیفیکٹ {0} تصدیق شدہ مینی فیسٹ میں نہیں ہے۔"),
        ["No hay espacio libre suficiente para descargar {0}."] = ("There isn't enough free space to download {0}.", "{0} ڈاؤن لوڈ کرنے کے لیے کافی خالی جگہ نہیں ہے۔"),
        ["El servidor devolvió un rango que no coincide con el archivo parcial."] = ("The server returned a range that doesn't match the partial file.", "سرور نے ایسا حصہ بھیجا جو نامکمل فائل سے میل نہیں کھاتا۔"),
        ["Respuesta de descarga inesperada: {0}."] = ("Unexpected download response: {0}.", "ڈاؤن لوڈ کا غیر متوقع جواب: {0}۔"),
        ["La respuesta final de descarga no procede de un host HTTPS autorizado."] = ("The final download response doesn't come from an authorised HTTPS host.", "ڈاؤن لوڈ کا آخری جواب کسی مجاز HTTPS ہوسٹ سے نہیں آیا۔"),
        ["La descarga de {0} supera el tamaño firmado."] = ("The download of {0} exceeds the signed size.", "{0} کی ڈاؤن لوڈ دستخط شدہ سائز سے بڑی ہے۔"),
        ["La descarga de {0} quedó incompleta; puede reanudarse."] = ("The download of {0} is incomplete; it can be resumed.", "{0} کی ڈاؤن لوڈ نامکمل رہی؛ اسے دوبارہ جاری کیا جا سکتا ہے۔"),
        ["El SHA-256 de {0} no coincide con el manifiesto."] = ("The SHA-256 of {0} doesn't match the manifest.", "{0} کا SHA-256 مینی فیسٹ سے نہیں ملتا۔"),
        ["El bundle local solo admite el origen reservado para builds Tester."] = ("The local bundle only accepts the origin reserved for Tester builds.", "مقامی بنڈل صرف Tester بلڈز کے لیے مخصوص ماخذ قبول کرتا ہے۔"),
        ["Falta el payload local o su tamaño no coincide con el manifiesto firmado."] = ("The local payload is missing or its size doesn't match the signed manifest.", "مقامی پے لوڈ موجود نہیں یا اس کا سائز دستخط شدہ مینی فیسٹ سے نہیں ملتا۔"),
        ["El SHA-256 del payload local {0} no coincide con el manifiesto firmado."] = ("The SHA-256 of the local payload {0} doesn't match the signed manifest.", "مقامی پے لوڈ {0} کا SHA-256 دستخط شدہ مینی فیسٹ سے نہیں ملتا۔"),
        ["La copia local de {0} no coincide con el manifiesto firmado."] = ("The local copy of {0} doesn't match the signed manifest.", "{0} کی مقامی نقل دستخط شدہ مینی فیسٹ سے نہیں ملتی۔"),
        ["La URL de descarga o su redirección no es HTTPS."] = ("The download URL or its redirect isn't HTTPS.", "ڈاؤن لوڈ کا پتہ یا اس کی ری ڈائریکٹ HTTPS نہیں ہے۔"),
        ["La descarga excedió el límite de redirecciones."] = ("The download went over the redirect limit.", "ڈاؤن لوڈ ری ڈائریکٹ کی حد سے بڑھ گئی۔"),
        ["La redirección apunta a un host HTTPS no aprobado."] = ("The redirect points to an HTTPS host that isn't approved.", "ری ڈائریکٹ ایک غیر منظور شدہ HTTPS ہوسٹ کی طرف ہے۔"),
        ["La ruta del artefacto sale del directorio de instalación."] = ("The artifact path leaves the installation folder.", "آرٹیفیکٹ کا راستہ انسٹالیشن فولڈر سے باہر جاتا ہے۔"),
        ["El directorio de instalación es un punto de reanálisis."] = ("The installation folder is a reparse point.", "انسٹالیشن فولڈر ایک ری پارس پوائنٹ ہے۔"),
        ["La ruta de instalación atraviesa un punto de reanálisis."] = ("The installation path goes through a reparse point.", "انسٹالیشن کا راستہ ایک ری پارس پوائنٹ سے گزرتا ہے۔"),
        ["El archivo destino es un punto de reanálisis."] = ("The target file is a reparse point.", "منزل کی فائل ایک ری پارس پوائنٹ ہے۔"),
        ["El modelo {0} no está en el catálogo firmado."] = ("Model {0} isn't in the signed catalogue.", "ماڈل {0} دستخط شدہ فہرست میں نہیں ہے۔"),
        ["{0} ya existe en Ollama con un digest distinto; no se sobrescribió."] = ("{0} already exists in Ollama with a different digest; it wasn't overwritten.", "{0} پہلے سے Ollama میں مختلف ڈائجسٹ کے ساتھ موجود ہے؛ اسے تبدیل نہیں کیا گیا۔"),
        ["No se confirmó espacio libre suficiente para descargar {0}."] = ("Enough free space to download {0} couldn't be confirmed.", "{0} ڈاؤن لوڈ کرنے کے لیے کافی خالی جگہ کی تصدیق نہیں ہو سکی۔"),
        ["Ollama devolvió un estado de descarga demasiado grande."] = ("Ollama returned a download status that is too large.", "Ollama نے ڈاؤن لوڈ کی حد سے بڑی حالت بھیجی۔"),
        ["Ollama rechazó la descarga de {0}: {1}"] = ("Ollama rejected the download of {0}: {1}", "Ollama نے {0} کی ڈاؤن لوڈ مسترد کر دی: {1}"),
        ["El tamaño anunciado por Ollama excede el límite firmado para {0}."] = ("The size Ollama announced exceeds the signed limit for {0}.", "Ollama کا بتایا ہوا سائز {0} کی دستخط شدہ حد سے زیادہ ہے۔"),
        ["Ollama terminó la descarga de {0} sin confirmar success."] = ("Ollama finished downloading {0} without confirming success.", "Ollama نے {0} کی ڈاؤن لوڈ کامیابی کی تصدیق کے بغیر ختم کر دی۔"),
        ["Ollama instaló {0}, pero su digest no coincide con el catálogo firmado."] = ("Ollama installed {0}, but its digest doesn't match the signed catalogue.", "Ollama نے {0} نصب کیا، مگر اس کا ڈائجسٹ دستخط شدہ فہرست سے نہیں ملتا۔"),
        ["El tamaño instalado de {0} excede el límite firmado."] = ("The installed size of {0} exceeds the signed limit.", "{0} کا نصب شدہ سائز دستخط شدہ حد سے زیادہ ہے۔"),
        ["La etiqueta Ollama personalizada no tiene un formato válido."] = ("The custom Ollama tag doesn't have a valid format.", "حسبِ منشا Ollama ٹیگ کی شکل درست نہیں۔"),
        ["La descarga de una etiqueta personalizada requiere confirmación explícita del usuario."] = ("Downloading a custom tag needs the user's explicit confirmation.", "حسبِ منشا ٹیگ ڈاؤن لوڈ کرنے کے لیے صارف کی واضح اجازت ضروری ہے۔"),
        ["Ollama no muestra {0} después de la descarga."] = ("Ollama doesn't list {0} after the download.", "ڈاؤن لوڈ کے بعد Ollama میں {0} نظر نہیں آتا۔"),
        ["Ollama devolvió una respuesta vacía en /api/tags."] = ("Ollama returned an empty response on /api/tags.", "Ollama نے /api/tags پر خالی جواب دیا۔"),
        ["La descarga solo puede dirigirse a un endpoint Ollama local."] = ("The download can only be sent to a local Ollama endpoint.", "ڈاؤن لوڈ صرف مقامی Ollama پتے پر بھیجی جا سکتی ہے۔"),
        ["Destino ZIP inválido."] = ("Invalid ZIP destination.", "ZIP کی منزل درست نہیں۔"),
        ["El ZIP supera el límite de archivos admitido."] = ("The ZIP exceeds the supported file limit.", "ZIP فائلوں کی منظور شدہ حد سے زیادہ ہے۔"),
        ["El ZIP contiene una ruta absoluta o fuera del destino permitido."] = ("The ZIP contains an absolute path or one outside the allowed destination.", "ZIP میں مطلق راستہ یا اجازت شدہ منزل سے باہر کا راستہ ہے۔"),
        ["El ZIP contiene un enlace simbólico no admitido."] = ("The ZIP contains a symbolic link, which isn't supported.", "ZIP میں علامتی لنک ہے جس کی اجازت نہیں۔"),
        ["La ruta ZIP sale del destino permitido."] = ("A ZIP path leaves the allowed destination.", "ZIP کا راستہ اجازت شدہ منزل سے باہر جاتا ہے۔"),
        ["La carpeta de extracción ya existe."] = ("The extraction folder already exists.", "فائلیں نکالنے کا فولڈر پہلے سے موجود ہے۔"),
        ["El contenido real del ZIP supera el tamaño estimado del manifiesto."] = ("The real content of the ZIP exceeds the size estimated in the manifest.", "ZIP کا اصل مواد مینی فیسٹ کے اندازے سے بڑا ہے۔"),
        ["La ruta de extracción atraviesa un punto de reanálisis."] = ("The extraction path goes through a reparse point.", "فائلیں نکالنے کا راستہ ایک ری پارس پوائنٹ سے گزرتا ہے۔"),
        ["No se pudo determinar el número de núcleos físicos."] = ("The number of physical cores couldn't be determined.", "فزیکل کورز کی تعداد معلوم نہیں ہو سکی۔"),
        ["El identificador de CPU no está disponible."] = ("The CPU identifier isn't available.", "CPU کی شناخت دستیاب نہیں۔"),
        ["Windows no devolvió la memoria física disponible."] = ("Windows didn't report the available physical memory.", "Windows نے دستیاب فزیکل میموری نہیں بتائی۔"),
        ["DXGI no detectó adaptadores gráficos físicos."] = ("DXGI didn't detect any physical graphics adapter.", "DXGI کو کوئی فزیکل گرافکس اڈاپٹر نہیں ملا۔"),
        ["La versión del controlador gráfico no se expone mediante DXGI y queda sin determinar."] = ("DXGI doesn't expose the graphics driver version, so it remains unknown.", "DXGI گرافکس ڈرائیور کا ورژن نہیں بتاتا، اس لیے وہ نامعلوم ہے۔"),
        ["No se pudo consultar GPU/VRAM mediante DXGI: {0}."] = ("GPU/VRAM couldn't be queried through DXGI: {0}.", "DXGI سے GPU/VRAM معلوم نہیں ہو سکا: {0}۔"),
        ["La ruta no tiene una unidad raíz."] = ("The path has no root drive.", "راستے میں بنیادی ڈرائیو نہیں ہے۔"),
        ["La unidad no está disponible."] = ("The drive isn't available.", "ڈرائیو دستیاب نہیں۔"),
        ["No se pudo consultar el espacio de destino: {0}."] = ("The destination space couldn't be queried: {0}.", "منزل کی خالی جگہ معلوم نہیں ہو سکی: {0}۔"),
        ["No se pudo leer /proc/cpuinfo."] = ("/proc/cpuinfo couldn't be read.", "/proc/cpuinfo پڑھا نہیں جا سکا۔"),
        ["Linux no devolvió la memoria física disponible."] = ("Linux didn't report the available physical memory.", "Linux نے دستیاب فزیکل میموری نہیں بتائی۔"),
        ["No se pudo recorrer {0}: {1}."] = ("{0} couldn't be scanned: {1}.", "{0} کو کھنگالا نہیں جا سکا: {1}۔"),
        ["No se detectaron adaptadores gráficos en /sys/class/drm."] = ("No graphics adapters were detected in /sys/class/drm.", "/sys/class/drm میں کوئی گرافکس اڈاپٹر نہیں ملا۔"),
        ["La versión del controlador gráfico no se consulta en Linux y queda sin determinar."] = ("The graphics driver version isn't queried on Linux, so it remains unknown.", "Linux پر گرافکس ڈرائیور کا ورژن معلوم نہیں کیا جاتا، اس لیے وہ نامعلوم ہے۔"),
        ["Este paquete no incluye el texto de condiciones que se debe mostrar antes de aceptar."] = ("This package doesn't include the terms that must be shown before accepting.", "اس پیکج میں وہ شرائط شامل نہیں جو قبول کرنے سے پہلے دکھانا ضروری ہیں۔"),
        ["Este paquete no incluye un manifiesto de lanzamiento firmado."] = ("This package doesn't include a signed release manifest.", "اس پیکج میں دستخط شدہ ریلیز مینی فیسٹ شامل نہیں۔"),
        ["El manifiesto firmado tiene un tamaño inválido."] = ("The signed manifest has an invalid size.", "دستخط شدہ مینی فیسٹ کا سائز درست نہیں۔"),
        ["El manifiesto firmado está vacío."] = ("The signed manifest is empty.", "دستخط شدہ مینی فیسٹ خالی ہے۔"),
        ["El contenedor del manifiesto firmado no es válido."] = ("The signed manifest container isn't valid.", "دستخط شدہ مینی فیسٹ کا ڈھانچہ درست نہیں۔"),
        ["La versión o el algoritmo del manifiesto no están admitidos."] = ("The manifest version or algorithm isn't supported.", "مینی فیسٹ کا ورژن یا الگورتھم قابلِ قبول نہیں۔"),
        ["La carga o la firma del manifiesto no están codificadas correctamente."] = ("The manifest payload or signature isn't encoded correctly.", "مینی فیسٹ کا مواد یا دستخط درست طریقے سے انکوڈ نہیں ہیں۔"),
        ["La carga del manifiesto tiene un tamaño inválido."] = ("The manifest payload has an invalid size.", "مینی فیسٹ کے مواد کا سائز درست نہیں۔"),
        ["La clave pública de confianza no es válida."] = ("The trusted public key isn't valid.", "قابلِ اعتماد عوامی کلید درست نہیں۔"),
        ["La clave del manifiesto debe usar ECDSA P-256."] = ("The manifest key must use ECDSA P-256.", "مینی فیسٹ کی کلید ECDSA P-256 ہونی چاہیے۔"),
        ["La firma del manifiesto no coincide con la clave de confianza."] = ("The manifest signature doesn't match the trusted key.", "مینی فیسٹ کے دستخط قابلِ اعتماد کلید سے نہیں ملتے۔"),
        ["La carga del manifiesto está vacía."] = ("The manifest payload is empty.", "مینی فیسٹ کا مواد خالی ہے۔"),
        ["La carga del manifiesto no cumple el formato esperado."] = ("The manifest payload doesn't follow the expected format.", "مینی فیسٹ کا مواد متوقع شکل میں نہیں ہے۔"),
        ["Versión de manifiesto no compatible: {0}."] = ("Unsupported manifest version: {0}.", "مینی فیسٹ کا غیر موافق ورژن: {0}۔"),
        ["El manifiesto aún no es válido o ya expiró."] = ("The manifest isn't valid yet or has already expired.", "مینی فیسٹ ابھی قابلِ استعمال نہیں یا اس کی مدت ختم ہو چکی ہے۔"),
        ["El catálogo de artefactos supera el límite permitido."] = ("The artifact catalogue exceeds the allowed limit.", "آرٹیفیکٹس کی فہرست اجازت شدہ حد سے بڑی ہے۔"),
        ["El catálogo de modelos supera el límite permitido."] = ("The model catalogue exceeds the allowed limit.", "ماڈلز کی فہرست اجازت شدہ حد سے بڑی ہے۔"),
        ["La versión y el SHA-256 de las condiciones deben declararse juntos."] = ("The terms version and their SHA-256 must be declared together.", "شرائط کا ورژن اور ان کا SHA-256 ایک ساتھ دینا ضروری ہے۔"),
        ["La versión o el SHA-256 de las condiciones no son válidos."] = ("The terms version or SHA-256 isn't valid.", "شرائط کا ورژن یا SHA-256 درست نہیں۔"),
        ["El manifiesto no contiene artefactos ni modelos."] = ("The manifest contains no artifacts or models.", "مینی فیسٹ میں کوئی آرٹیفیکٹ یا ماڈل نہیں۔"),
        ["El manifiesto contiene un identificador inválido o duplicado."] = ("The manifest contains an invalid or duplicate identifier.", "مینی فیسٹ میں غلط یا دہرائی گئی شناخت ہے۔"),
        ["Tipo de artefacto no admitido: {0}."] = ("Unsupported artifact type: {0}.", "آرٹیفیکٹ کی ناقابلِ قبول قسم: {0}۔"),
        ["Versión o arquitectura inválida para {0}."] = ("Invalid version or architecture for {0}.", "{0} کا ورژن یا آرکیٹیکچر درست نہیں۔"),
        ["Tamaño inválido para {0}."] = ("Invalid size for {0}.", "{0} کا سائز درست نہیں۔"),
        ["Tamaño instalado estimado inválido para {0}."] = ("Invalid estimated installed size for {0}.", "{0} کا اندازاً نصب شدہ سائز درست نہیں۔"),
        ["El espacio total requerido por el manifiesto excede el límite permitido."] = ("The total space the manifest requires exceeds the allowed limit.", "مینی فیسٹ کو درکار کل جگہ اجازت شدہ حد سے زیادہ ہے۔"),
        ["Nombre de visualización inválido para {0}."] = ("Invalid display name for {0}.", "{0} کا دکھایا جانے والا نام درست نہیں۔"),
        ["Descripción de instalación inválida para {0}."] = ("Invalid installation description for {0}.", "{0} کی انسٹالیشن کی تفصیل درست نہیں۔"),
        ["Editor no verificado para {0}."] = ("Unverified publisher for {0}.", "{0} کا ناشر تصدیق شدہ نہیں۔"),
        ["Códigos de salida inválidos para {0}."] = ("Invalid exit codes for {0}.", "{0} کے اختتامی کوڈ درست نہیں۔"),
        ["Dependencias inválidas para {0}."] = ("Invalid dependencies for {0}.", "{0} کے انحصار درست نہیں۔"),
        ["SHA-256 inválido para {0}."] = ("Invalid SHA-256 for {0}.", "{0} کا SHA-256 درست نہیں۔"),
        ["Origen o licencia no verificados para {0}."] = ("Unverified origin or licence for {0}.", "{0} کا ماخذ یا لائسنس تصدیق شدہ نہیں۔"),
        ["El modelo {0} requiere ModelId y memoria estimada."] = ("Model {0} requires a ModelId and an estimated memory.", "ماڈل {0} کے لیے ModelId اور اندازاً میموری ضروری ہے۔"),
        ["Ruta de instalación inválida o duplicada para {0}."] = ("Invalid or duplicate installation path for {0}.", "{0} کا انسٹالیشن راستہ غلط یا دہرایا گیا ہے۔"),
        ["Acción de instalación no admitida para {0}."] = ("Unsupported installation action for {0}.", "{0} کے لیے ناقابلِ قبول انسٹالیشن عمل۔"),
        ["El ZIP {0} requiere ruta de extracción y tamaño instalado estimado."] = ("ZIP {0} requires an extraction path and an estimated installed size.", "ZIP {0} کے لیے نکالنے کا راستہ اور اندازاً نصب شدہ سائز ضروری ہے۔"),
        ["El instalador ejecutable {0} debe ser .exe, indicar el tamaño instalado estimado y admitir salida 0."] = ("The executable installer {0} must be .exe, state its estimated installed size and accept exit code 0.", "قابلِ عمل انسٹالر {0} کا .exe ہونا، اندازاً نصب شدہ سائز بتانا اور اختتامی کوڈ 0 قبول کرنا ضروری ہے۔"),
        ["La acción {0} no admite códigos de salida para {1}."] = ("Action {0} doesn't accept exit codes for {1}.", "عمل {0}، {1} کے لیے اختتامی کوڈ قبول نہیں کرتا۔"),
        ["El catálogo contiene un modelo con identificador/backend inválido o duplicado."] = ("The catalogue contains a model with an invalid or duplicate identifier or backend.", "فہرست میں ایک ماڈل کی شناخت یا بیک اینڈ غلط یا دہرایا گیا ہے۔"),
        ["Límites de almacenamiento/memoria inválidos para el modelo {0}."] = ("Invalid storage or memory limits for model {0}.", "ماڈل {0} کی اسٹوریج یا میموری کی حدیں درست نہیں۔"),
        ["Digest, función, origen o licencia inválidos para el modelo {0}."] = ("Invalid digest, role, origin or licence for model {0}.", "ماڈل {0} کا ڈائجسٹ، کردار، ماخذ یا لائسنس درست نہیں۔"),
        ["La dependencia {0} de {1} no existe en el manifiesto."] = ("Dependency {0} of {1} doesn't exist in the manifest.", "{1} کا انحصار {0} مینی فیسٹ میں موجود نہیں۔"),
        ["Las dependencias de artefactos contienen un ciclo."] = ("The artifact dependencies contain a cycle.", "آرٹیفیکٹس کے انحصار میں چکر موجود ہے۔"),
        ["El catálogo de perfiles de modelos no tiene un formato admitido."] = ("The model profile catalogue doesn't have a supported format.", "ماڈل پروفائلز کی فہرست قابلِ قبول شکل میں نہیں۔"),
        ["El catálogo debe declarar memoryBudgetRatio entre 0 y 1."] = ("The catalogue must declare memoryBudgetRatio between 0 and 1.", "فہرست میں memoryBudgetRatio 0 اور 1 کے درمیان ہونا ضروری ہے۔"),
        ["El catálogo no contiene el perfil {0}."] = ("The catalogue doesn't contain profile {0}.", "فہرست میں پروفائل {0} موجود نہیں۔"),
        ["No se pudo resolver un perfil de modelos."] = ("A model profile couldn't be resolved.", "ماڈل پروفائل طے نہیں ہو سکا۔"),
        ["El perfil {0} debe declarar chat, nucleus y coder."] = ("Profile {0} must declare chat, nucleus and coder.", "پروفائل {0} میں chat، nucleus اور coder ہونا ضروری ہے۔"),
        ["El modelo {0} no tiene una estimación de descarga válida."] = ("Model {0} doesn't have a valid download estimate.", "ماڈل {0} کی ڈاؤن لوڈ کا درست اندازہ موجود نہیں۔"),
        ["El modelo estándar {0} no existe en DarkManager/models.json."] = ("The standard model {0} doesn't exist in DarkManager/models.json.", "معیاری ماڈل {0}، DarkManager/models.json میں موجود نہیں۔"),
        ["El registro estándar {0} no tiene memoria o prioridad válidas."] = ("The standard record {0} doesn't have a valid memory or priority.", "معیاری اندراج {0} کی میموری یا ترجیح درست نہیں۔"),
        ["El modelo {0} no tiene memoria o prioridad válidas."] = ("Model {0} doesn't have a valid memory or priority.", "ماڈل {0} کی میموری یا ترجیح درست نہیں۔"),
        ["Valores de memoria/prioridad inválidos para {0}."] = ("Invalid memory or priority values for {0}.", "{0} کی میموری یا ترجیح کی قدریں درست نہیں۔"),
        ["El digest de {0} debe ser SHA-256 completo."] = ("The digest of {0} must be a full SHA-256.", "{0} کا ڈائجسٹ مکمل SHA-256 ہونا ضروری ہے۔"),
        ["El origen o la licencia de {0} debe usar HTTPS."] = ("The origin or licence of {0} must use HTTPS.", "{0} کے ماخذ یا لائسنس کا پتہ HTTPS ہونا ضروری ہے۔"),
        ["Falta el campo {0} en el perfil de modelos."] = ("Field {0} is missing from the model profile.", "ماڈل پروفائل میں خانہ {0} موجود نہیں۔"),
        ["Selecciona al menos un modelo por función válida (chat, nucleus o coder)."] = ("Select at least one model per valid role (chat, nucleus or coder).", "ہر درست کردار (chat، nucleus یا coder) کے لیے کم از کم ایک ماڈل چنیں۔"),
        ["Un modelo no puede asignarse a más de una función."] = ("A model can't be assigned to more than one role.", "ایک ماڈل کو ایک سے زیادہ کردار نہیں دیے جا سکتے۔"),
        ["El manifiesto firmado no contiene {0}."] = ("The signed manifest doesn't contain {0}.", "دستخط شدہ مینی فیسٹ میں {0} موجود نہیں۔"),
        ["El modelo firmado {0} no corresponde a la función {1}."] = ("The signed model {0} doesn't match the role {1}.", "دستخط شدہ ماڈل {0} کردار {1} سے میل نہیں کھاتا۔"),
        ["{0} ya existe con un digest distinto al firmado."] = ("{0} already exists with a digest different from the signed one.", "{0} پہلے سے دستخط شدہ ڈائجسٹ سے مختلف ڈائجسٹ کے ساتھ موجود ہے۔"),
        ["Falta espacio libre en el almacén de Ollama: se necesitan {0} bytes y hay {1}."] = ("The Ollama store is short of free space: {0} bytes are needed and there are {1}.", "Ollama کے ذخیرے میں جگہ کم ہے: {0} بائٹ درکار ہیں اور {1} دستیاب ہیں۔"),
        ["No se pudo determinar el volumen del almacén de Ollama."] = ("The Ollama store's drive couldn't be determined.", "Ollama کے ذخیرے کی ڈرائیو معلوم نہیں ہو سکی۔"),
        ["No se pudo consultar el espacio libre del almacén de Ollama."] = ("The free space of the Ollama store couldn't be queried.", "Ollama کے ذخیرے کی خالی جگہ معلوم نہیں ہو سکی۔"),
        ["No se encontró config/model-profiles.json."] = ("config/model-profiles.json wasn't found.", "config/model-profiles.json نہیں ملا۔"),
        ["Usa asignaciones explícitas separadas por coma, por ejemplo chat=standard-chat,coder=standard-coder; puedes omitir funciones."] = ("Use explicit assignments separated by commas, for example chat=standard-chat,coder=standard-coder; you may omit roles.", "کاما سے الگ کی ہوئی واضح تفویضات استعمال کریں، مثلاً chat=standard-chat,coder=standard-coder؛ کچھ کردار چھوڑے جا سکتے ہیں۔"),
        ["Una dependencia obligatoria no terminó correctamente."] = ("A required dependency didn't finish correctly.", "ایک لازمی انحصار درست طریقے سے مکمل نہیں ہوا۔"),
        ["La ejecución anterior se interrumpió; se comprobará el estado antes de reanudar."] = ("The previous run was interrupted; the state will be checked before resuming.", "پچھلا عمل رک گیا تھا؛ دوبارہ شروع کرنے سے پہلے حالت دیکھی جائے گی۔"),
        ["No se pudo recuperar la operación anterior."] = ("The previous operation couldn't be recovered.", "پچھلا عمل بحال نہیں ہو سکا۔"),
        ["No se pudo comprobar el estado del componente."] = ("The component's state couldn't be checked.", "جزو کی حالت معلوم نہیں ہو سکی۔"),
        ["La verificación posterior no confirmó el componente."] = ("The later verification didn't confirm the component.", "بعد کی جانچ نے جزو کی تصدیق نہیں کی۔"),
        ["La operación se interrumpió y puede reanudarse."] = ("The operation was interrupted and can be resumed.", "عمل رک گیا ہے اور دوبارہ جاری کیا جا سکتا ہے۔"),
        ["La operación falló; el estado se guardó para reparación."] = ("The operation failed; the state was saved for repair.", "عمل ناکام ہوا؛ مرمت کے لیے حالت محفوظ کر لی گئی۔"),
        ["El grafo de aprovisionamiento está vacío."] = ("The provisioning graph is empty.", "تیاری کا گراف خالی ہے۔"),
        ["Cada paso requiere un identificador de 1 a 128 caracteres."] = ("Each step requires an identifier of 1 to 128 characters.", "ہر مرحلے کے لیے 1 سے 128 حروف کی شناخت ضروری ہے۔"),
        ["El paso {0} requiere acción y verificación."] = ("Step {0} requires an action and a verification.", "مرحلہ {0} کے لیے عمل اور جانچ ضروری ہے۔"),
        ["El paso {0} repite dependencias."] = ("Step {0} repeats dependencies.", "مرحلہ {0} میں انحصار دہرائے گئے ہیں۔"),
        ["El paso {0} depende del paso inexistente {1}."] = ("Step {0} depends on the missing step {1}.", "مرحلہ {0} غیر موجود مرحلے {1} پر منحصر ہے۔"),
        ["El grafo de aprovisionamiento contiene un ciclo."] = ("The provisioning graph contains a cycle.", "تیاری کے گراف میں چکر موجود ہے۔"),
        ["El journal de aprovisionamiento está vacío o inválido."] = ("The provisioning journal is empty or invalid.", "تیاری کا روزنامچہ خالی یا غلط ہے۔"),
        ["Versión de journal no compatible: {0}."] = ("Unsupported journal version: {0}.", "روزنامچے کا غیر موافق ورژن: {0}۔"),
        ["El journal contiene estados desconocidos."] = ("The journal contains unknown states.", "روزنامچے میں نامعلوم حالتیں ہیں۔"),
        ["El journal debe tener una carpeta destino."] = ("The journal needs a destination folder.", "روزنامچے کے لیے منزل کا فولڈر ضروری ہے۔"),
        ["No se pudo abrir la lista de programas de inicio de Windows."] = ("The Windows startup programs list couldn't be opened.", "Windows کے خودکار آغاز کے پروگراموں کی فہرست نہیں کھل سکی۔"),
        ["Elige la carpeta donde instalar D.A.R.K."] = ("Choose the folder where D.A.R.K. will be installed.", "وہ فولڈر چنیں جہاں D.A.R.K. نصب کرنا ہے۔"),
        ["la descarga no es la esperada."] = ("the download isn't the expected one.", "ڈاؤن لوڈ شدہ فائل متوقع فائل نہیں ہے۔"),
        ["la huella no coincide con la publicada por VideoLAN."] = ("the fingerprint doesn't match the one published by VideoLAN.", "فنگر پرنٹ VideoLAN کے شائع کردہ سے نہیں ملتا۔"),
        ["no se abrió su instalador."] = ("its installer didn't open.", "اس کا انسٹالر نہیں کھلا۔"),
        ["No se pudo determinar dónde está instalado D.A.R.K.\n\n"] = ("Where D.A.R.K. is installed couldn't be determined.\n\n", "معلوم نہیں ہو سکا کہ D.A.R.K. کہاں نصب ہے۔\n\n"),
        ["No se pudo preparar la reparación"] = ("The repair couldn't be prepared", "مرمت کی تیاری نہیں ہو سکی"),
        ["No se pudo localizar el instalador para configurar la desinstalación."] = ("The installer couldn't be located to set up uninstallation.", "ان انسٹال کی ترتیب کے لیے انسٹالر نہیں ملا۔"),
        ["No se pudo crear el registro de desinstalación por usuario."] = ("The per-user uninstall entry couldn't be created.", "صارف کے لیے ان انسٹال کا اندراج نہیں بن سکا۔"),
        ["No se encontró una instalación registrada de D.A.R.K."] = ("No registered D.A.R.K. installation was found.", "D.A.R.K. کی کوئی رجسٹرڈ انسٹالیشن نہیں ملی۔"),
        ["El registro no contiene una carpeta de instalación válida."] = ("The entry doesn't contain a valid installation folder.", "اندراج میں انسٹالیشن کا درست فولڈر نہیں ہے۔"),
        ["No se encontró el registro de instalación de D.A.R.K."] = ("D.A.R.K.'s installation entry wasn't found.", "D.A.R.K. کی انسٹالیشن کا اندراج نہیں ملا۔"),
        ["El registro de instalación no contiene una ruta válida."] = ("The installation entry doesn't contain a valid path.", "انسٹالیشن کے اندراج میں درست راستہ نہیں ہے۔"),
        ["Se quitarán los archivos de la aplicación D.A.R.K. de esta carpeta:\n\n"] = ("The D.A.R.K. application files will be removed from this folder:\n\n", "D.A.R.K. کی ایپلیکیشن فائلیں اس فولڈر سے ہٹا دی جائیں گی:\n\n"),
        ["\n\nTambién se quitarán estas copias de versiones anteriores:\n"] = ("\n\nThese copies of earlier versions will also be removed:\n", "\n\nپچھلے ورژنز کی یہ نقلیں بھی ہٹا دی جائیں گی:\n"),
        ["\n\nSe conservarán la configuración, las tareas, los modelos y los logs del usuario en %LOCALAPPDATA%\\DARK. Los componentes opcionales instalados por separado, como Ollama, no se desinstalarán. Después de confirmar, esta ventana se cerrará y empezará la limpieza.\n\n¿Continuar?"] = ("\n\nYour settings, tasks, models and logs will be kept in %LOCALAPPDATA%\\DARK. Optional components installed separately, such as Ollama, won't be uninstalled. After you confirm, this window will close and the cleanup will start.\n\nContinue?", "\n\nآپ کی ترتیبات، کام، ماڈلز اور لاگز %LOCALAPPDATA%\\DARK میں محفوظ رہیں گے۔ الگ سے نصب کیے گئے اختیاری اجزا، جیسے Ollama، ان انسٹال نہیں ہوں گے۔ تصدیق کے بعد یہ ونڈو بند ہو جائے گی اور صفائی شروع ہوگی۔\n\nجاری رکھیں؟"),
        ["D.A.R.K. se desinstaló.\n\nSe conservaron tu configuración, tareas, modelos y logs en %LOCALAPPDATA%\\DARK."] = ("D.A.R.K. was uninstalled.\n\nYour settings, tasks, models and logs were kept in %LOCALAPPDATA%\\DARK.", "D.A.R.K. ان انسٹال ہو گیا۔\n\nآپ کی ترتیبات، کام، ماڈلز اور لاگز %LOCALAPPDATA%\\DARK میں محفوظ رکھے گئے۔"),
        ["No se pudo desinstalar D.A.R.K.\n\n"] = ("D.A.R.K. couldn't be uninstalled.\n\n", "D.A.R.K. ان انسٹال نہیں ہو سکا۔\n\n"),
        ["Desinstalación incompleta"] = ("Uninstallation incomplete", "ان انسٹال نامکمل"),
        ["No se pudo determinar la carpeta de instalación."] = ("The installation folder couldn't be determined.", "انسٹالیشن فولڈر معلوم نہیں ہو سکا۔"),
        ["La ruta registrada no es segura para desinstalar."] = ("The registered path isn't safe to uninstall.", "رجسٹرڈ راستہ ان انسٹال کے لیے محفوظ نہیں۔"),
        ["La carpeta registrada no coincide con una instalación válida de D.A.R.K."] = ("The registered folder doesn't match a valid D.A.R.K. installation.", "رجسٹرڈ فولڈر D.A.R.K. کی درست انسٹالیشن سے میل نہیں کھاتا۔"),
        ["No se pudo quitar la carpeta {0}. Cierra cualquier programa que la esté usando (Explorador, terminal) y vuelve a desinstalar desde Aplicaciones instaladas. Detalle: {1}"] = ("Folder {0} couldn't be removed. Close any program that is using it (Explorer, terminal) and uninstall again from Installed apps. Details: {1}", "فولڈر {0} نہیں ہٹایا جا سکا۔ اسے استعمال کرنے والا ہر پروگرام (ایکسپلورر، ٹرمینل) بند کریں اور نصب شدہ ایپس سے دوبارہ ان انسٹال کریں۔ تفصیل: {1}"),
        ["Se encontró un enlace o punto de reanálisis dentro de la carpeta que se iba a quitar; no se borró nada."] = ("A link or reparse point was found inside the folder that was going to be removed; nothing was deleted.", "ہٹائے جانے والے فولڈر میں ایک لنک یا ری پارس پوائنٹ ملا؛ کچھ بھی نہیں مٹایا گیا۔"),
        ["No se pudo iniciar la limpieza final de la aplicación."] = ("The application's final cleanup couldn't be started.", "ایپلیکیشن کی آخری صفائی شروع نہیں ہو سکی۔"),
        ["la ventana del instalador"] = ("the installer window", "انسٹالر کی ونڈو"),
        ["la interfaz de D.A.R.K."] = ("the D.A.R.K. interface", "D.A.R.K. کا انٹرفیس"),
        ["el sonido de la interfaz"] = ("the interface sound", "انٹرفیس کی آواز"),
        ["el dibujo acelerado"] = ("accelerated drawing", "تیز رفتار ڈرائنگ"),
        ["los avisos de escritorio"] = ("desktop notifications", "ڈیسک ٹاپ کی اطلاعات"),
        ["  • {0} — para {1}"] = ("  • {0} — for {1}", "  • {0} — {1} کے لیے"),
        ["Faltan componentes del sistema"] = ("System components are missing", "سسٹم کے اجزا موجود نہیں"),
        ["D.A.R.K. necesita estos componentes y no reconozco el gestor de paquetes de esta distribución:\n\n"] = ("D.A.R.K. needs these components and I don't recognise this distribution's package manager:\n\n", "D.A.R.K. کو ان اجزا کی ضرورت ہے اور میں اس ڈسٹری بیوشن کا پیکج مینیجر نہیں پہچانتا:\n\n"),
        ["\n\nInstálalos con el gestor de tu sistema y vuelve a abrir el instalador."] = ("\n\nInstall them with your system's package manager and open the installer again.", "\n\nانہیں اپنے سسٹم کے مینیجر سے نصب کریں اور انسٹالر دوبارہ کھولیں۔"),
        ["Para funcionar, D.A.R.K. necesita instalar en el sistema:\n\n"] = ("To work, D.A.R.K. needs to install on the system:\n\n", "کام کرنے کے لیے D.A.R.K. کو سسٹم میں یہ نصب کرنا ہوگا:\n\n"),
        ["\n\nD.A.R.K. se instala en tu carpeta personal; solo esto necesita permisos de administrador, y se pedirá la contraseña una vez.\n\n¿Instalarlos ahora?"] = ("\n\nD.A.R.K. installs into your home folder; only this needs administrator rights, and the password will be asked once.\n\nInstall them now?", "\n\nD.A.R.K. آپ کے ذاتی فولڈر میں نصب ہوتا ہے؛ صرف اس کے لیے منتظم کی اجازت چاہیے، اور پاس ورڈ ایک بار پوچھا جائے گا۔\n\nابھی نصب کریں؟"),
        ["Componentes del sistema"] = ("System components", "سسٹم کے اجزا"),
        ["No se puede abrir el instalador"] = ("The installer can't be opened", "انسٹالر نہیں کھولا جا سکتا"),
        ["Sin WebKitGTK 4.1 no se puede mostrar la ventana del instalador."] = ("Without WebKitGTK 4.1 the installer window can't be shown.", "WebKitGTK 4.1 کے بغیر انسٹالر کی ونڈو نہیں دکھائی جا سکتی۔"),
        ["No se instalaron los componentes"] = ("The components weren't installed", "اجزا نصب نہیں ہوئے"),
        ["\n\nPuedes instalarlos a mano con:\n\n  sudo "] = ("\n\nYou can install them by hand with:\n\n  sudo ", "\n\nآپ انہیں خود اس طرح نصب کر سکتے ہیں:\n\n  sudo "),
        ["No hay pkexec (polkit) para pedir permisos de administrador."] = ("pkexec (polkit) isn't available to ask for administrator rights.", "منتظم کی اجازت مانگنے کے لیے pkexec (polkit) موجود نہیں۔"),
        ["No se pudo iniciar "] = ("Couldn't start ", "شروع نہیں ہو سکا "),
        ["No se autorizó la instalación."] = ("The installation wasn't authorised.", "انسٹالیشن کی اجازت نہیں دی گئی۔"),
        ["El gestor de paquetes terminó con el código {0}."] = ("The package manager ended with code {0}.", "پیکج مینیجر کوڈ {0} کے ساتھ ختم ہوا۔"),
        ["El registro de instalación está vacío."] = ("The installation record is empty.", "انسٹالیشن کا ریکارڈ خالی ہے۔"),
        ["Ruta del supervisor no válida."] = ("Invalid supervisor path.", "سپروائزر کا راستہ درست نہیں۔"),
        ["No se pudo abrir D.A.R.K."] = ("D.A.R.K. couldn't be opened.", "D.A.R.K. نہیں کھل سکا۔"),
        ["La ruta registrada no es segura para desinstalar. "] = ("The registered path isn't safe to uninstall. ", "رجسٹرڈ راستہ ان انسٹال کے لیے محفوظ نہیں۔ "),
        ["La carpeta registrada no existe o es un enlace."] = ("The registered folder doesn't exist or is a link.", "رجسٹرڈ فولڈر موجود نہیں یا ایک لنک ہے۔"),
        ["La carpeta registrada no parece una instalación de D.A.R.K."] = ("The registered folder doesn't look like a D.A.R.K. installation.", "رجسٹرڈ فولڈر D.A.R.K. کی انسٹالیشن نہیں لگتا۔"),
        ["No se pudo determinar dónde está instalado D.A.R.K.: "] = ("Where D.A.R.K. is installed couldn't be determined: ", "معلوم نہیں ہو سکا کہ D.A.R.K. کہاں نصب ہے: "),
        ["No se pudo ejecutar xdg-open."] = ("xdg-open couldn't be run.", "xdg-open نہیں چل سکا۔"),
        ["abrir enlaces y archivos"] = ("opening links and files", "لنک اور فائلیں کھولنا"),
        ["Instalar"] = ("Install", "نصب کریں"),
        ["Ahora no"] = ("Not now", "ابھی نہیں"),
        [" [S/n] "] = (" [Y/n] ", " [Y/n] "),
        ["Faltan componentes"] = ("Components are missing", "اجزا موجود نہیں"),
        ["Siguen sin estar:\n\n"] = ("Still missing:\n\n", "اب بھی موجود نہیں:\n\n"),
        ["Falta services.ollama.url en runtime.json."] = ("services.ollama.url is missing from runtime.json.", "runtime.json میں services.ollama.url موجود نہیں۔"),
        ["HardwareProbe requiere Windows o Linux."] = ("HardwareProbe requires Windows or Linux.", "HardwareProbe کے لیے Windows یا Linux ضروری ہے۔"),
        ["D.A.R.K. — Reparar"] = ("D.A.R.K. — Repair", "D.A.R.K. — مرمت"),
        ["D.A.R.K. — Desinstalar"] = ("D.A.R.K. — Uninstall", "D.A.R.K. — ان انسٹال"),
        ["Desinstalar D.A.R.K."] = ("Uninstall D.A.R.K.", "D.A.R.K. ان انسٹال کریں"),
        ["Asistente de escritorio"] = ("Desktop assistant", "ڈیسک ٹاپ معاون"),
        ["desinstalarlo"] = ("uninstalling it", "اسے ان انسٹال کرنے"),
        ["Extraer ZIP"] = ("Extract ZIP", "ZIP نکالنا"),
        ["Ejecutar instalador"] = ("Run installer", "انسٹالر چلانا"),
        ["Guardar archivo"] = ("Save file", "فائل محفوظ کرنا"),
        ["Este paquete no incluye la clave pública de confianza para el manifiesto de lanzamiento."] = ("This package does not include the trusted public key for the release manifest.", "اس پیکیج میں ریلیز مینی فیسٹ کی قابلِ اعتماد عوامی کلید شامل نہیں ہے۔"),
        ["Falta la lista de hosts HTTPS aprobados."] = ("The list of approved HTTPS hosts is missing.", "منظور شدہ HTTPS سرورز کی فہرست موجود نہیں۔"),
        ["Falta la página del instalador."] = ("The installer page is missing.", "انسٹالر کا صفحہ موجود نہیں۔"),
        ["{0} requiere seleccionar también {1}."] = ("{0} also requires selecting {1}.", "{0} کے لیے {1} کو بھی منتخب کرنا ضروری ہے۔"),
        ["El identificador de descargas del manifiesto no es un SHA-256 válido."] = ("The manifest download identifier is not a valid SHA-256.", "مینی فیسٹ کی ڈاؤن لوڈ شناخت درست SHA-256 نہیں ہے۔"),
        ["La ruta de instalación ya está ocupada por un archivo."] = ("A file already occupies the installation path.", "انسٹالیشن کے راستے پر پہلے سے ایک فائل موجود ہے۔"),
        ["La carpeta de instalación es un punto de reanálisis."] = ("The installation folder is a reparse point.", "انسٹالیشن فولڈر ایک ری پارس پوائنٹ (لنک) ہے۔"),
        ["El ZIP no contiene un layout instalable de D.A.R.K."] = ("The ZIP does not contain an installable D.A.R.K. layout.", "ZIP فائل میں D.A.R.K. کی قابلِ انسٹال ساخت موجود نہیں۔"),
        ["La carpeta elegida ya contiene archivos ajenos a DARK; no se sobrescribió."] = ("The chosen folder already has files that are not from DARK; nothing was overwritten.", "منتخب فولڈر میں DARK کے علاوہ فائلیں موجود ہیں؛ کچھ بھی تبدیل نہیں کیا گیا۔"),
        ["La ruta de instalación no es relativa ni segura."] = ("The installation path is not relative or safe.", "انسٹالیشن کا راستہ محفوظ نسبتی راستہ نہیں ہے۔"),
        ["La ruta solicitada sale de la carpeta de instalación."] = ("The requested path leaves the installation folder.", "مطلوبہ راستہ انسٹالیشن فولڈر سے باہر جاتا ہے۔"),
        ["Cierra D.A.R.K. antes de {0}."] = ("Close D.A.R.K. before {0}.", "{0} سے پہلے D.A.R.K. بند کریں۔"),
        ["No se pudo cerrar {0} (PID {1}), que quedó abierto desde la carpeta de D.A.R.K."] = ("Could not close {0} (PID {1}), which was left running from the D.A.R.K. folder.", "{0} (PID {1}) بند نہ ہو سکا، جو D.A.R.K. کے فولڈر سے کھلا رہ گیا تھا۔"),
        ["No se pudo cerrar {0} (PID {1}): {2}"] = ("Could not close {0} (PID {1}): {2}", "{0} (PID {1}) بند نہ ہو سکا: {2}"),
        ["No entendí lo que pidió la pantalla: "] = ("I did not understand what the screen asked for: ", "میں سمجھ نہ سکا کہ اسکرین نے کیا مانگا: "),
        ["Las condiciones actuales siguen en borrador y no pueden aceptarse para una instalación de lanzamiento."] = ("The current terms are still a draft and cannot be accepted for a release installation.", "موجودہ شرائط ابھی مسودہ ہیں اور ریلیز انسٹالیشن کے لیے قبول نہیں کی جا سکتیں۔"),
        ["La versión de condiciones no coincide con la versión incluida en el manifiesto firmado."] = ("The terms version does not match the one in the signed manifest.", "شرائط کا ورژن دستخط شدہ مینی فیسٹ کے ورژن سے نہیں ملتا۔"),
        ["El texto de condiciones no coincide con el SHA-256 firmado en el manifiesto."] = ("The terms text does not match the SHA-256 signed in the manifest.", "شرائط کا متن مینی فیسٹ میں دستخط شدہ SHA-256 سے نہیں ملتا۔"),
        ["El manifiesto verificado no declara componentes descargables."] = ("The verified manifest declares no downloadable components.", "تصدیق شدہ مینی فیسٹ میں کوئی ڈاؤن لوڈ کے قابل جزو درج نہیں۔"),
        ["Este paquete es para {0} y este equipo es {1}."] = ("This package is for {0} and this computer is {1}.", "یہ پیکیج {0} کے لیے ہے جبکہ یہ کمپیوٹر {1} ہے۔"),
        ["El manifiesto principal contiene modelos. Los modelos se eligen y descargan después, durante la configuración inicial."] = ("The main manifest contains models. Models are chosen and downloaded later, during the initial setup.", "مرکزی مینی فیسٹ میں ماڈلز شامل ہیں۔ ماڈلز بعد میں ابتدائی ترتیب کے دوران منتخب اور ڈاؤن لوڈ کیے جاتے ہیں۔"),
        ["El componente «{0}» no existe en el manifiesto."] = ("The component “{0}” does not exist in the manifest.", "جزو «{0}» مینی فیسٹ میں موجود نہیں۔"),
        ["No se pudo abrir el enlace: "] = ("Could not open the link: ", "لنک نہ کھل سکا: "),
        ["No se pudieron abrir los avisos; están en "] = ("Could not open the notices; they are in ", "نوٹس نہ کھل سکے؛ وہ یہاں موجود ہیں: "),
        ["Falta aceptar las condiciones."] = ("The terms have not been accepted.", "شرائط ابھی قبول نہیں کی گئیں۔"),
        ["Elige una carpeta de instalación válida."] = ("Choose a valid installation folder.", "انسٹالیشن کے لیے کوئی درست فولڈر منتخب کریں۔"),
        ["No se pudo confirmar espacio libre suficiente en el destino y en la carpeta de descargas reanudables."] = ("Could not confirm enough free space in the destination and the resumable downloads folder.", "منزل اور ڈاؤن لوڈ فولڈر میں کافی خالی جگہ کی تصدیق نہ ہو سکی۔"),
        ["No se pudo iniciar el instalador {0}."] = ("Could not start the {0} installer.", "{0} کا انسٹالر شروع نہ ہو سکا۔"),
        ["El instalador {0} terminó con código {1}."] = ("The {0} installer ended with code {1}.", "{0} کا انسٹالر کوڈ {1} کے ساتھ ختم ہوا۔"),
        ["No se pudo registrar la desinstalación por usuario. "] = ("Could not register the per-user uninstall. ", "صارف کے لیے ان انسٹال کا اندراج نہ ہو سکا۔ "),
        ["No se pudo crear el acceso en {0}. "] = ("Could not create the shortcut in {0}. ", "{0} میں شارٹ کٹ نہ بن سکا۔ "),
        ["Cancelado. Lo descargado a medias se conserva para reanudar."] = ("Cancelled. Partial downloads are kept so you can resume.", "منسوخ کر دیا گیا۔ ادھورا ڈاؤن لوڈ دوبارہ جاری کرنے کے لیے محفوظ ہے۔"),
        ["VLC no quedó instalado (código {0})."] = ("VLC was not installed (code {0}).", "VLC انسٹال نہ ہو سکا (کوڈ {0})۔"),
        ["Descarga de VLC cancelada."] = ("VLC download cancelled.", "VLC کا ڈاؤن لوڈ منسوخ کر دیا گیا۔"),
        ["No se pudo instalar VLC: "] = ("Could not install VLC: ", "VLC انسٹال نہ ہو سکا: "),
        ["No se pudo desinstalar D.A.R.K.: "] = ("Could not uninstall D.A.R.K.: ", "D.A.R.K. ان انسٹال نہ ہو سکا: "),
        ["actualizar"] = ("updating", "اپ ڈیٹ"),
        ["reparar"] = ("repairing", "مرمت"),
        ["desinstalar"] = ("uninstalling", "ان انسٹال"),
        ["instalar"] = ("installing", "انسٹال"),
    };

    public static string T(string es, params object?[] datos)
    {
        var frase = Tabla.TryGetValue(es, out var otra) && Idioma is "en" or "ur"
            ? Idioma == "en" ? otra.En : "\u200f" + otra.Ur
            : es;
        return datos.Length == 0 ? frase : string.Format(System.Globalization.CultureInfo.InvariantCulture, frase, datos);
    }
}

/// <summary>
/// Procesos que corren desde la carpeta instalada de D.A.R.K.
/// Una sesion activa (Supervisor o Electron) se respeta: se pide cerrarla. Los restos huerfanos
/// (Manager, Node, Python que quedaron vivos tras un cierre abrupto) se terminan, porque si no
/// bloquean los archivos y dejan la actualizacion o desinstalacion a medias.
/// </summary>
public static class ProcesosInstalados
{
    private static readonly string[] SessionProcessNames = ["darksupervisor", "electron"];

    public static void EnsureStopped(string installRoot, string actionDescription)
    {
        var prefix = Path.EndsInDirectorySeparator(installRoot) ? installRoot : installRoot + Path.DirectorySeparatorChar;
        var running = FindUnder(prefix);
        try
        {
            if (running.Any(item => SessionProcessNames.Contains(item.Name, StringComparer.OrdinalIgnoreCase)))
                throw new IOException(Textos.T("Cierra D.A.R.K. antes de {0}.", Textos.T(actionDescription)));

            foreach (var item in running)
            {
                try
                {
                    item.Process.Kill(entireProcessTree: true);
                    if (!item.Process.WaitForExit(8000))
                        throw new IOException(Textos.T("No se pudo cerrar {0} (PID {1}), que quedó abierto desde la carpeta de D.A.R.K.", item.Name, item.Process.Id));
                }
                catch (InvalidOperationException)
                {
                    // El proceso ya terminó.
                }
                catch (Win32Exception error)
                {
                    throw new IOException(Textos.T("No se pudo cerrar {0} (PID {1}): {2}", item.Name, item.Process.Id, error.Message), error);
                }
            }
        }
        finally
        {
            foreach (var item in running) item.Process.Dispose();
        }
    }

    private static List<(Process Process, string Name)> FindUnder(string prefix)
    {
        var found = new List<(Process, string)>();
        foreach (var process in Process.GetProcesses())
        {
            var keep = false;
            try
            {
                var executable = process.MainModule?.FileName;
                if (executable is not null
                    && Path.GetFullPath(executable).StartsWith(prefix, PasosInstalacion.ComparacionRutas))
                {
                    found.Add((process, process.ProcessName));
                    keep = true;
                }
            }
            catch (Exception error) when (error is Win32Exception or InvalidOperationException or NotSupportedException)
            {
                // Proceso del sistema, de otra sesion o ya terminado: no es de esta instalacion.
            }
            finally
            {
                if (!keep) process.Dispose();
            }
        }
        return found;
    }
}

/// <summary>
/// Cómo se reparte la aplicación en partes que la página dibuja como nodos. Es solo una agrupación por carpeta del
/// mismo ZIP firmado: no cambia lo que se descarga ni lo que se verifica.
/// </summary>
public static class PartesApp
{
    public sealed record Parte(string Id);

    /// <summary>En el orden en que se extraen y se encienden.</summary>
    public static readonly IReadOnlyList<Parte> Todas =
        [new("nucleo"), new("interfaz"), new("gestor"), new("voz"), new("motor"), new("avisos")];

    public static int IndiceDe(string ruta)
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
    public static long[] Totales(string zip)
    {
        var totales = new long[Todas.Count];
        using var archivo = System.IO.Compression.ZipFile.OpenRead(zip);
        foreach (var entrada in archivo.Entries)
            if (!entrada.FullName.EndsWith('/')) totales[IndiceDe(entrada.FullName)] += entrada.Length;
        return totales;
    }
}
