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
                    throw new InvalidDataException($"{artifact.DisplayName} requiere seleccionar también {dependencyId}.");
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
            throw new InvalidDataException("El identificador de descargas del manifiesto no es un SHA-256 válido.");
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
                reason = "No se puede instalar DARK en la raíz de una unidad.";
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
                    reason = "Elige una carpeta dentro de tu carpeta personal, no la carpeta personal ni una que la contenga.";
                    return false;
                }
            }
            foreach (var protectedPath in protectedPaths.Select(p => Path.TrimEndingDirectorySeparator(Path.GetFullPath(p))))
            {
                if (PathsOverlap(fullTarget, protectedPath))
                {
                    reason = "Elige una carpeta fuera de las rutas de datos compartidos y temporales de DARK. "
                        + "La aplicación y sus datos deben permanecer separados para que actualizar o desinstalar no borre tus archivos.";
                    return false;
                }
            }

            reason = string.Empty;
            return true;
        }
        catch (Exception error) when (error is ArgumentException or IOException or UnauthorizedAccessException or NotSupportedException)
        {
            reason = "La ruta de instalación no es válida: " + error.Message;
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
            throw new IOException("La ruta de instalación ya está ocupada por un archivo.");
        if (Directory.Exists(fullDestination) && (File.GetAttributes(fullDestination) & FileAttributes.ReparsePoint) != 0)
            throw new InvalidDataException("La carpeta de instalación es un punto de reanálisis.");

        ZipExtractor.ExtractSafely(archivePath, staging, maximumExpandedBytes, ordenDeEntrada, alExtraer);
        var extractedRoot = staging;
        if (isAppRoot && (!File.Exists(Path.Combine(extractedRoot, NombreSupervisor))
            || !File.Exists(Path.Combine(extractedRoot, "config", "runtime.json"))))
        {
            Directory.Delete(staging, recursive: true);
            throw new InvalidDataException("El ZIP no contiene un layout instalable de D.A.R.K.");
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
                throw new IOException("La carpeta elegida ya contiene archivos ajenos a DARK; no se sobrescribió.");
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
            throw new InvalidDataException("La ruta de instalación no es relativa ni segura.");
        var fullRoot = Path.GetFullPath(root);
        var target = Path.GetFullPath(Path.Combine(fullRoot, relative.Replace('/', Path.DirectorySeparatorChar)));
        if (string.Equals(target, fullRoot, ComparacionRutas)) return target;
        var prefix = Path.EndsInDirectorySeparator(fullRoot) ? fullRoot : fullRoot + Path.DirectorySeparatorChar;
        if (!target.StartsWith(prefix, ComparacionRutas))
            throw new InvalidDataException("La ruta solicitada sale de la carpeta de instalación.");
        return target;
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
                throw new IOException($"Cierra D.A.R.K. antes de {actionDescription}.");

            foreach (var item in running)
            {
                try
                {
                    item.Process.Kill(entireProcessTree: true);
                    if (!item.Process.WaitForExit(8000))
                        throw new IOException($"No se pudo cerrar {item.Name} (PID {item.Process.Id}), que quedó abierto desde la carpeta de D.A.R.K.");
                }
                catch (InvalidOperationException)
                {
                    // El proceso ya terminó.
                }
                catch (Win32Exception error)
                {
                    throw new IOException($"No se pudo cerrar {item.Name} (PID {item.Process.Id}): {error.Message}", error);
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
