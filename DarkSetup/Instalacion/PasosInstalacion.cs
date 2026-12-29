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
