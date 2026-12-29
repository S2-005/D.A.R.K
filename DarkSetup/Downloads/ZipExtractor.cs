using DarkSetup.Instalacion;
using System.IO.Compression;

namespace DarkSetup.Downloads;

public static class ZipExtractor
{
    /// <param name="ordenDeEntrada">Si se da, las entradas se extraen por esa clave (estable): sirve para extraer por partes.</param>
    /// <param name="alExtraer">Se llama tras cada archivo con su ruta relativa y su tamaño, para mostrar el avance.</param>
    public static void ExtractSafely(string archivePath, string destinationRoot, long maximumExpandedBytes,
        Func<string, int>? ordenDeEntrada = null, Action<string, long>? alExtraer = null)
    {
        var destination = Path.GetFullPath(destinationRoot);
        var parent = Path.GetDirectoryName(destination) ?? throw new InvalidDataException(Textos.T("Destino ZIP inválido."));
        EnsureNoReparseAncestors(parent);
        Directory.CreateDirectory(parent);
        var temporary = destination + ".extracting-" + Guid.NewGuid().ToString("N");
        try
        {
            using var archive = ZipFile.OpenRead(archivePath);
            if (archive.Entries.Count > 100_000) throw new InvalidDataException(Textos.T("El ZIP supera el límite de archivos admitido."));
            Directory.CreateDirectory(temporary);
            long copied = 0;
            var entradas = ordenDeEntrada is null
                ? archive.Entries.AsEnumerable()
                : archive.Entries.OrderBy(e => ordenDeEntrada(e.FullName.Replace("\\", "/")));
            foreach (var entry in entradas)
            {
                var normalized = entry.FullName.Replace('\\', '/');
                if (normalized.StartsWith('/') || normalized.Contains(':')
                    || normalized.Split('/').Any(segment => segment is ".." or "."))
                    throw new InvalidDataException(Textos.T("El ZIP contiene una ruta absoluta o fuera del destino permitido."));
                if (((entry.ExternalAttributes >> 16) & 0xF000) == 0xA000)
                    throw new InvalidDataException(Textos.T("El ZIP contiene un enlace simbólico no admitido."));
                var relative = normalized.TrimEnd('/');
                if (relative.Length == 0) continue;
                var outputPath = Path.GetFullPath(Path.Combine(temporary, relative.Replace('/', Path.DirectorySeparatorChar)));
                if (!outputPath.StartsWith(temporary + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException(Textos.T("La ruta ZIP sale del destino permitido."));
                if (normalized.EndsWith('/')) { Directory.CreateDirectory(outputPath); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
                using (var input = entry.Open())
                using (var output = new FileStream(outputPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    CopyBounded(input, output, maximumExpandedBytes, ref copied);
                if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(outputPath, ModoUnix(entry.ExternalAttributes));
                alExtraer?.Invoke(relative, entry.Length);
            }
            if (Directory.Exists(destination) || File.Exists(destination))
                throw new IOException(Textos.T("La carpeta de extracción ya existe."));
            Directory.Move(temporary, destination);
        }
        catch
        {
            if (Directory.Exists(temporary)) Directory.Delete(temporary, recursive: true);
            throw;
        }
    }

    /// <summary>
    /// En Linux solo se respeta si el archivo es ejecutable (el payload marca así el Supervisor, python3, node,
    /// electron…): 0755 o 0644. Nunca setuid/setgid ni permisos de escritura para otros, venga lo que venga en el ZIP.
    /// </summary>
    public static UnixFileMode ModoUnix(int atributosExternos)
    {
        var ejecutable = ((atributosExternos >> 16) & 0b001_001_001) != 0;
        var lectura = UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.GroupRead | UnixFileMode.OtherRead;
        return ejecutable
            ? lectura | UnixFileMode.UserExecute | UnixFileMode.GroupExecute | UnixFileMode.OtherExecute
            : lectura;
    }

    public static void CopyBounded(Stream input, Stream output, long maximumBytes, ref long copiedBytes)
    {
        var buffer = new byte[81920];
        int read;
        while ((read = input.Read(buffer, 0, buffer.Length)) > 0)
        {
            copiedBytes = checked(copiedBytes + read);
            if (copiedBytes > maximumBytes)
                throw new InvalidDataException(Textos.T("El contenido real del ZIP supera el tamaño estimado del manifiesto."));
            output.Write(buffer, 0, read);
        }
    }

    private static void EnsureNoReparseAncestors(string path)
    {
        var current = Path.GetFullPath(path);
        while (!string.IsNullOrEmpty(current))
        {
            if (Directory.Exists(current) && (File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidDataException(Textos.T("La ruta de extracción atraviesa un punto de reanálisis."));
            var next = Path.GetDirectoryName(current);
            if (next == current) break;
            current = next ?? "";
        }
    }
}
