using System.Diagnostics;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using DarkSetup.Instalacion;

namespace DarkSetup.Hardware;

public sealed record CpuInfo(string? Name, int? PhysicalCores, int? LogicalProcessors);
public sealed record MemoryInfo(ulong? TotalBytes, ulong? AvailableBytes);
public sealed record GpuInfo(string Name, uint? VendorId, uint? DeviceId, ulong? DedicatedMemoryBytes, string? DriverVersion);
public sealed record OperatingSystemInfo(string? Name, string? Version, string? Build, string Architecture, bool IsWindows11OrNewer);
public sealed record StorageInfo(string TargetPath, string? DriveRoot, long? AvailableBytes);
public sealed record HardwareProbeResult(
    int SchemaVersion,
    DateTimeOffset ObservedAtUtc,
    OperatingSystemInfo OperatingSystem,
    CpuInfo Cpu,
    MemoryInfo Memory,
    IReadOnlyList<GpuInfo> Gpus,
    StorageInfo TargetStorage,
    string Profile,
    IReadOnlyList<string> Warnings);

public static class HardwareProbe
{
    private const ulong GiB = 1024UL * 1024 * 1024;

    public static HardwareProbeResult Collect(string? targetDirectory = null)
    {
        if (!OperatingSystem.IsWindows() && !OperatingSystem.IsLinux())
            throw new PlatformNotSupportedException(Textos.T("HardwareProbe requiere Windows o Linux."));

        var warnings = new List<string>();
        var target = Path.GetFullPath(string.IsNullOrWhiteSpace(targetDirectory)
            ? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData)
            : targetDirectory);
        OperatingSystemInfo operatingSystem;
        CpuInfo cpu;
        MemoryInfo memory;
        IReadOnlyList<GpuInfo> gpus;
        if (OperatingSystem.IsWindows())
        {
            operatingSystem = ReadOperatingSystem();
            cpu = ReadCpu(warnings);
            memory = ReadMemory(warnings);
            gpus = ReadGpus(warnings);
        }
        else
        {
            operatingSystem = Linux.ReadOperatingSystem();
            cpu = Linux.ReadCpu(warnings);
            memory = Linux.ReadMemory(warnings);
            gpus = Linux.ReadGpus(warnings);
        }
        var storage = ReadStorage(target, warnings);
        var maxVram = gpus.Where(gpu => gpu.DedicatedMemoryBytes.HasValue)
            .Select(gpu => gpu.DedicatedMemoryBytes!.Value).DefaultIfEmpty().Max();
        ulong? knownVram = gpus.Any(gpu => gpu.DedicatedMemoryBytes.HasValue) ? maxVram : null;

        return new HardwareProbeResult(1, DateTimeOffset.UtcNow, operatingSystem,
            cpu, memory, gpus, storage, Classify(memory.TotalBytes, knownVram), warnings);
    }

    public static string Classify(ulong? totalMemoryBytes, ulong? dedicatedVramBytes)
    {
        var ram = totalMemoryBytes ?? 0;
        var vram = dedicatedVramBytes ?? 0;
        if (ram >= 64 * GiB && vram >= 24 * GiB) return "station";
        if (ram >= 32 * GiB || vram >= 8 * GiB) return "high";
        if (ram >= 12 * GiB) return "standard";
        return "limited";
    }

    private static OperatingSystemInfo ReadOperatingSystem()
    {
        var version = Environment.OSVersion.Version;
        return new OperatingSystemInfo("Microsoft Windows", version.ToString(), version.Build.ToString(),
            RuntimeInformation.OSArchitecture.ToString(), version.Build >= 22000);
    }

    [SupportedOSPlatform("windows")]
    private static CpuInfo ReadCpu(List<string> warnings)
    {
        var processorCount = GetActiveProcessorCount(ushort.MaxValue);
        if (processorCount == 0) processorCount = (uint)Environment.ProcessorCount;
        var physicalCores = TryCountPhysicalCores();
        if (physicalCores is null) warnings.Add(Textos.T("No se pudo determinar el número de núcleos físicos."));
        var name = Environment.GetEnvironmentVariable("PROCESSOR_IDENTIFIER");
        if (string.IsNullOrWhiteSpace(name)) warnings.Add(Textos.T("El identificador de CPU no está disponible."));
        return new CpuInfo(string.IsNullOrWhiteSpace(name) ? null : name.Trim(), physicalCores,
            processorCount > 0 ? checked((int)processorCount) : null);
    }

    [SupportedOSPlatform("windows")]
    private static int? TryCountPhysicalCores()
    {
        uint bufferSize = 0;
        _ = GetLogicalProcessorInformationEx(0, IntPtr.Zero, ref bufferSize);
        if (Marshal.GetLastWin32Error() != 122 || bufferSize == 0) return null;
        var buffer = Marshal.AllocHGlobal(checked((int)bufferSize));
        try
        {
            if (!GetLogicalProcessorInformationEx(0, buffer, ref bufferSize)) return null;
            var count = 0;
            var offset = 0;
            while (offset + 8 <= bufferSize)
            {
                var relationship = Marshal.ReadInt32(buffer, offset);
                var size = Marshal.ReadInt32(buffer, offset + 4);
                if (size < 8 || offset + size > checked((int)bufferSize)) return null;
                if (relationship == 0) count++; // RelationProcessorCore
                offset += size;
            }
            return count > 0 ? count : null;
        }
        finally { Marshal.FreeHGlobal(buffer); }
    }

    [SupportedOSPlatform("windows")]
    private static MemoryInfo ReadMemory(List<string> warnings)
    {
        var status = new MemoryStatusEx { Length = (uint)Marshal.SizeOf<MemoryStatusEx>() };
        if (!GlobalMemoryStatusEx(ref status))
        {
            warnings.Add(Textos.T("Windows no devolvió la memoria física disponible."));
            return new MemoryInfo(null, null);
        }
        return new MemoryInfo(status.TotalPhysical, status.AvailablePhysical);
    }

    [SupportedOSPlatform("windows")]
    private static IReadOnlyList<GpuInfo> ReadGpus(List<string> warnings)
    {
        try
        {
            var adapters = EnumerateDxgiAdapters();
            if (adapters.Count == 0) warnings.Add(Textos.T("DXGI no detectó adaptadores gráficos físicos."));
            warnings.Add(Textos.T("La versión del controlador gráfico no se expone mediante DXGI y queda sin determinar."));
            return adapters.Select(adapter => new GpuInfo(adapter.Name, adapter.VendorId,
                adapter.DeviceId, adapter.DedicatedMemoryBytes, null)).ToArray();
        }
        catch (Exception error)
        {
            warnings.Add(Textos.T("No se pudo consultar GPU/VRAM mediante DXGI: {0}.", error.GetType().Name));
            return [];
        }
    }

    private static StorageInfo ReadStorage(string target, List<string> warnings)
    {
        try
        {
            // En Linux la «unidad» es el punto de montaje que contiene la ruta (no siempre «/»).
            var root = OperatingSystem.IsWindows() ? Path.GetPathRoot(target) : PasosInstalacion.VolumenDe(target);
            if (string.IsNullOrWhiteSpace(root)) throw new IOException(Textos.T("La ruta no tiene una unidad raíz."));
            var drive = new DriveInfo(root);
            if (!drive.IsReady) throw new IOException(Textos.T("La unidad no está disponible."));
            return new StorageInfo(target, root, drive.AvailableFreeSpace);
        }
        catch (Exception error)
        {
            warnings.Add(Textos.T("No se pudo consultar el espacio de destino: {0}.", error.GetType().Name));
            return new StorageInfo(target, null, null);
        }
    }

    /// <summary>
    /// El mismo sondeo en Linux, sin privilegios: /etc/os-release, /proc/cpuinfo y /proc/meminfo, y las GPU de
    /// /sys/class/drm (la VRAM la da amdgpu en <c>mem_info_vram_total</c>; para NVIDIA se pregunta a nvidia-smi
    /// si está). Lo que no se puede leer queda en null con su aviso, como en Windows.
    /// </summary>
    internal static class Linux
    {
        public static OperatingSystemInfo ReadOperatingSystem()
        {
            string? nombre = null, version = null;
            try
            {
                foreach (var linea in File.ReadLines("/etc/os-release"))
                {
                    var (clave, valor) = ParClaveValor(linea, '=');
                    if (clave == "PRETTY_NAME") nombre = valor.Trim('"');
                    else if (clave == "VERSION_ID") version = valor.Trim('"');
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
            return new OperatingSystemInfo(nombre ?? "Linux", version, Environment.OSVersion.Version.ToString(),
                RuntimeInformation.OSArchitecture.ToString(), false);
        }

        public static CpuInfo ReadCpu(List<string> warnings, string cpuinfo = "/proc/cpuinfo")
        {
            string? nombre = null;
            var nucleos = new HashSet<string>(StringComparer.Ordinal);
            string fisico = "0";
            try
            {
                foreach (var linea in File.ReadLines(cpuinfo))
                {
                    var (clave, valor) = ParClaveValor(linea, ':');
                    if (clave == "model name" && nombre is null) nombre = valor;
                    else if (clave == "physical id") fisico = valor;
                    else if (clave == "core id") nucleos.Add(fisico + "/" + valor);
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                warnings.Add(Textos.T("No se pudo leer /proc/cpuinfo."));
            }
            if (nombre is null) warnings.Add(Textos.T("El identificador de CPU no está disponible."));
            if (nucleos.Count == 0) warnings.Add(Textos.T("No se pudo determinar el número de núcleos físicos."));
            return new CpuInfo(nombre, nucleos.Count > 0 ? nucleos.Count : null, Environment.ProcessorCount);
        }

        public static MemoryInfo ReadMemory(List<string> warnings, string meminfo = "/proc/meminfo")
        {
            ulong? total = null, disponible = null;
            try
            {
                foreach (var linea in File.ReadLines(meminfo))
                {
                    var (clave, valor) = ParClaveValor(linea, ':');
                    if (clave == "MemTotal") total = KilobytesABytes(valor);
                    else if (clave == "MemAvailable") disponible = KilobytesABytes(valor);
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
            if (total is null) warnings.Add(Textos.T("Linux no devolvió la memoria física disponible."));
            return new MemoryInfo(total, disponible);
        }

        public static IReadOnlyList<GpuInfo> ReadGpus(List<string> warnings, string drm = "/sys/class/drm")
        {
            var gpus = new List<GpuInfo>();
            var vistas = new HashSet<string>(StringComparer.Ordinal);
            try
            {
                if (Directory.Exists(drm))
                {
                    foreach (var tarjeta in Directory.EnumerateDirectories(drm, "card*").Order(StringComparer.Ordinal))
                    {
                        // card0-HDMI-A-1 y similares son salidas de la misma tarjeta.
                        if (Path.GetFileName(tarjeta).Contains('-')) continue;
                        var dispositivo = Path.Combine(tarjeta, "device");
                        var ranura = LeerTexto(Path.Combine(dispositivo, "uevent"))?.Split('\n')
                            .Select(l => ParClaveValor(l, '=')).FirstOrDefault(p => p.Clave == "PCI_SLOT_NAME").Valor;
                        if (!vistas.Add(ranura ?? tarjeta)) continue;
                        var vendor = LeerHex(Path.Combine(dispositivo, "vendor"));
                        var device = LeerHex(Path.Combine(dispositivo, "device"));
                        if (vendor is null) continue;
                        var vram = LeerTexto(Path.Combine(dispositivo, "mem_info_vram_total")) is { } v
                                   && ulong.TryParse(v, NumberStyles.None, CultureInfo.InvariantCulture, out var b) ? b : (ulong?)null;
                        gpus.Add(new GpuInfo(NombreFabricante(vendor.Value) + (device is null ? "" : $" [{device:x4}]"),
                            vendor, device, vram, null));
                    }
                }
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                warnings.Add(Textos.T("No se pudo recorrer {0}: {1}.", drm, error.GetType().Name));
            }
            // NVIDIA (driver propietario) no publica la VRAM en sysfs: nvidia-smi da nombre y memoria.
            var nvidia = LeerNvidiaSmi();
            if (nvidia.Count > 0)
            {
                gpus.RemoveAll(g => g.VendorId == 0x10de);
                gpus.AddRange(nvidia);
            }
            if (gpus.Count == 0) warnings.Add(Textos.T("No se detectaron adaptadores gráficos en /sys/class/drm."));
            warnings.Add(Textos.T("La versión del controlador gráfico no se consulta en Linux y queda sin determinar."));
            return gpus;
        }

        internal static IReadOnlyList<GpuInfo> InterpretarNvidiaSmi(string salida) => salida
            .Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Select(linea => linea.Split(',', StringSplitOptions.TrimEntries))
            .Where(partes => partes.Length >= 2 && partes[0].Length > 0)
            .Select(partes => new GpuInfo(partes[0], 0x10de, null,
                ulong.TryParse(partes[1], NumberStyles.None, CultureInfo.InvariantCulture, out var mib) ? mib * 1024 * 1024 : null,
                partes.Length >= 3 && partes[2].Length > 0 ? partes[2] : null))
            .ToArray();

        private static IReadOnlyList<GpuInfo> LeerNvidiaSmi()
        {
            try
            {
                using var proceso = Process.Start(new ProcessStartInfo("nvidia-smi",
                    ["--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"])
                {
                    RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false,
                });
                if (proceso is null) return [];
                var salida = proceso.StandardOutput.ReadToEndAsync();
                if (!proceso.WaitForExit(5000)) { try { proceso.Kill(); } catch (InvalidOperationException) { } return []; }
                return proceso.ExitCode == 0 ? InterpretarNvidiaSmi(salida.Result) : [];
            }
            catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
            {
                return [];   // Sin nvidia-smi no hay NVIDIA con driver propietario.
            }
        }

        private static string NombreFabricante(uint vendor) => vendor switch
        {
            0x1002 => "AMD Radeon",
            0x10de => "NVIDIA",
            0x8086 => "Intel Graphics",
            0x1af4 => "Virtio GPU",
            0x15ad => "VMware SVGA",
            _ => $"GPU {vendor:x4}",
        };

        private static (string Clave, string Valor) ParClaveValor(string linea, char separador)
        {
            var i = linea.IndexOf(separador);
            return i < 0 ? (linea.Trim(), "") : (linea[..i].Trim(), linea[(i + 1)..].Trim());
        }

        private static ulong? KilobytesABytes(string valor)
        {
            var numero = valor.Split(' ', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault();
            return ulong.TryParse(numero, NumberStyles.None, CultureInfo.InvariantCulture, out var kb) ? kb * 1024 : null;
        }

        private static string? LeerTexto(string ruta)
        {
            try { return File.Exists(ruta) ? File.ReadAllText(ruta).Trim() : null; }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException) { return null; }
        }

        private static uint? LeerHex(string ruta) => LeerTexto(ruta) is { } texto
            && uint.TryParse(texto.StartsWith("0x", StringComparison.OrdinalIgnoreCase) ? texto[2..] : texto,
                NumberStyles.HexNumber, CultureInfo.InvariantCulture, out var valor) ? valor : null;
    }

    private static IReadOnlyList<DxgiAdapter> EnumerateDxgiAdapters()
    {
        var factoryId = new Guid("770aae78-f26f-4dba-a829-253c83d1b387");
        Marshal.ThrowExceptionForHR(CreateDXGIFactory1(ref factoryId, out var factory));
        try
        {
            var vtable = Marshal.ReadIntPtr(factory);
            var enumerate = Marshal.GetDelegateForFunctionPointer<EnumAdapters1Delegate>(
                Marshal.ReadIntPtr(vtable, 12 * IntPtr.Size));
            var adapters = new List<DxgiAdapter>();
            for (uint index = 0; ; index++)
            {
                var result = enumerate(factory, index, out var adapter);
                if (result == unchecked((int)0x887A0002)) break; // DXGI_ERROR_NOT_FOUND
                Marshal.ThrowExceptionForHR(result);
                try
                {
                    var adapterVtable = Marshal.ReadIntPtr(adapter);
                    var getDescription = Marshal.GetDelegateForFunctionPointer<GetDesc1Delegate>(
                        Marshal.ReadIntPtr(adapterVtable, 10 * IntPtr.Size));
                    Marshal.ThrowExceptionForHR(getDescription(adapter, out var description));
                    if ((description.Flags & 2) == 0 && !string.IsNullOrWhiteSpace(description.Description))
                        adapters.Add(new DxgiAdapter(description.Description.TrimEnd('\0'), description.VendorId,
                            description.DeviceId, description.DedicatedVideoMemory));
                }
                finally { Marshal.Release(adapter); }
            }
            return adapters;
        }
        finally { Marshal.Release(factory); }
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GlobalMemoryStatusEx(ref MemoryStatusEx status);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetLogicalProcessorInformationEx(int relationship, IntPtr buffer, ref uint returnedLength);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint GetActiveProcessorCount(ushort groupNumber);

    [DllImport("dxgi.dll", ExactSpelling = true)]
    private static extern int CreateDXGIFactory1(ref Guid interfaceId, out IntPtr factory);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
    private struct MemoryStatusEx
    {
        public uint Length;
        public uint MemoryLoad;
        public ulong TotalPhysical;
        public ulong AvailablePhysical;
        public ulong TotalPageFile;
        public ulong AvailablePageFile;
        public ulong TotalVirtual;
        public ulong AvailableVirtual;
        public ulong AvailableExtendedVirtual;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct DxgiAdapterDesc1
    {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string Description;
        public uint VendorId;
        public uint DeviceId;
        public uint SubSysId;
        public uint Revision;
        public nuint DedicatedVideoMemory;
        public nuint DedicatedSystemMemory;
        public nuint SharedSystemMemory;
        public long AdapterLuid;
        public uint Flags;
    }

    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    private delegate int EnumAdapters1Delegate(IntPtr factory, uint index, out IntPtr adapter);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    private delegate int GetDesc1Delegate(IntPtr adapter, out DxgiAdapterDesc1 description);

    private sealed record DxgiAdapter(string Name, uint VendorId, uint DeviceId, ulong DedicatedMemoryBytes);
}
