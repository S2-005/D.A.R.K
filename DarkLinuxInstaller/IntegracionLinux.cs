using System.Diagnostics;
using System.Text;
using System.Text.Json;
using DarkSetup.Instalacion;

namespace DarkLinuxInstaller;

/// <summary>
/// Lo propio de Linux alrededor de la carpeta instalada, todo dentro de la cuenta del usuario y sin root:
/// <list type="bullet">
/// <item>la app en <c>$XDG_DATA_HOME/dark-app/app</c>, separada de los datos (<c>$XDG_DATA_HOME/dark</c>);</item>
/// <item>una copia del instalador y el registro de la instalación en <c>$XDG_DATA_HOME/dark-app/instalador</c>
/// (el equivalente de «Aplicaciones instaladas»);</item>
/// <item>la entrada <c>dark.desktop</c> del menú de aplicaciones, con la acción «Desinstalar»;</item>
/// <item>el arranque con la sesión, con el mismo servicio systemd de usuario que escribe el Núcleo
/// (<c>plataforma/linux.py</c>, <c>InicioLinux</c>).</item>
/// </list>
/// </summary>
[System.Runtime.Versioning.SupportedOSPlatform("linux")]
internal sealed class IntegracionLinux : IIntegracionSistema
{
    private const string Servicio = "dark.service";
    private const string Objetivo = "graphical-session.target";
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { WriteIndented = true };

    internal sealed record Registro(string Raiz, string Version, DateTimeOffset Fecha);

    private static string DatosXdg => Environment.GetEnvironmentVariable("XDG_DATA_HOME") is { Length: > 0 } xdg && Path.IsPathRooted(xdg)
        ? xdg
        : Path.Combine(Personal, ".local", "share");
    private static string ConfigXdg => Environment.GetEnvironmentVariable("XDG_CONFIG_HOME") is { Length: > 0 } xdg && Path.IsPathRooted(xdg)
        ? xdg
        : Path.Combine(Personal, ".config");
    private static string Personal => Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);

    private static string CarpetaInstalador => Path.Combine(DatosXdg, "dark-app", "instalador");
    private static string ArchivoRegistro => Path.Combine(CarpetaInstalador, "instalacion.json");
    private static string EntradaMenu => Path.Combine(DatosXdg, "applications", "dark.desktop");
    private static string Unidad => Path.Combine(ConfigXdg, "systemd", "user", Servicio);
    private static string EnlaceUnidad => Path.Combine(ConfigXdg, "systemd", "user", Objetivo + ".wants", Servicio);
    private static string AutoarranqueAnterior => Path.Combine(ConfigXdg, "autostart", "dark.desktop");

    public string CarpetaPorDefecto => Path.Combine(DatosXdg, "dark-app", "app");
    public string NombreMenu => "el menú de aplicaciones";
    public string NombreInicio => "Inicio con la sesión";

    // ------------------------------------------------------------------ registro
    public void Registrar(string raizApp, string version)
    {
        var ejecutable = Environment.ProcessPath;
        if (string.IsNullOrWhiteSpace(ejecutable) || !File.Exists(ejecutable))
            throw new FileNotFoundException(Textos.T("No se pudo localizar el instalador para configurar la desinstalación."));
        Directory.CreateDirectory(CarpetaInstalador);
        var copia = Path.Combine(CarpetaInstalador, "DarkLinuxInstaller");
        if (!string.Equals(Path.GetFullPath(ejecutable), copia, StringComparison.Ordinal))
            File.Copy(ejecutable, copia, overwrite: true);
        File.SetUnixFileMode(copia, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute
                                    | UnixFileMode.GroupRead | UnixFileMode.GroupExecute | UnixFileMode.OtherRead | UnixFileMode.OtherExecute);
        // Como en Windows: el manifiesto y los hosts sueltos viajan con la copia para poder reparar después.
        foreach (var suelto in new[] { "release-manifest.signed.json", "release-source-hosts.txt" })
        {
            var origen = Path.Combine(AppContext.BaseDirectory, suelto);
            var destino = Path.Combine(CarpetaInstalador, suelto);
            if (File.Exists(origen)) File.Copy(origen, destino, overwrite: true);
            else File.Delete(destino);
        }
        EscribirAtomico(ArchivoRegistro, JsonSerializer.Serialize(new Registro(Path.GetFullPath(raizApp), version, DateTimeOffset.Now), Json));
    }

    internal static Registro LeerRegistro()
    {
        if (!File.Exists(ArchivoRegistro)) throw new InvalidOperationException(Textos.T("No se encontró una instalación registrada de D.A.R.K."));
        var registro = JsonSerializer.Deserialize<Registro>(File.ReadAllText(ArchivoRegistro), Json)
            ?? throw new InvalidDataException(Textos.T("El registro de instalación está vacío."));
        if (string.IsNullOrWhiteSpace(registro.Raiz) || !Path.IsPathRooted(registro.Raiz))
            throw new InvalidDataException(Textos.T("El registro no contiene una carpeta de instalación válida."));
        return registro with { Raiz = Path.GetFullPath(registro.Raiz) };
    }

    // ------------------------------------------------------------------ menú de aplicaciones
    public void CrearAcceso(string supervisor)
    {
        var raiz = Path.GetDirectoryName(supervisor) ?? throw new InvalidDataException(Textos.T("Ruta del supervisor no válida."));
        var icono = new[] { Path.Combine(raiz, "ui", "favicon.png"), Path.Combine(raiz, "electron", "icon.png") }
            .FirstOrDefault(File.Exists) ?? "utilities-terminal";
        var desinstalador = Path.Combine(CarpetaInstalador, "DarkLinuxInstaller");
        var texto = new StringBuilder()
            .Append("[Desktop Entry]\n")
            .Append("Type=Application\n")
            .Append("Name=D.A.R.K.\n")
            .Append("Comment=" + Textos.T("Asistente de escritorio") + "\n")
            .Append("Exec=").Append(CitarExec(supervisor)).Append('\n')
            .Append("Path=").Append(raiz).Append('\n')
            .Append("Icon=").Append(icono).Append('\n')
            .Append("Terminal=false\n")
            .Append("Categories=Utility;\n")
            .Append("StartupWMClass=D.A.R.K.\n")
            .Append("Actions=desinstalar;\n")
            .Append('\n')
            .Append("[Desktop Action desinstalar]\n")
            .Append("Name=" + Textos.T("Desinstalar D.A.R.K.") + "\n")
            .Append("Exec=").Append(CitarExec(desinstalador)).Append(" --uninstall\n")
            .ToString();
        EscribirAtomico(EntradaMenu, texto);
        Ejecutar("update-desktop-database", Path.GetDirectoryName(EntradaMenu)!);
    }

    /// <summary>Exec de la especificación de entradas de escritorio: entre comillas, con \ " ` $ escapados y % doblado.</summary>
    internal static string CitarExec(string ruta)
    {
        var escapada = new StringBuilder();
        foreach (var c in ruta)
        {
            if (c is '\\' or '"' or '`' or '$') escapada.Append('\\');
            escapada.Append(c == '%' ? "%%" : c.ToString());
        }
        return "\"" + escapada + "\"";
    }

    // ------------------------------------------------------------------ inicio con la sesión
    /// <summary>
    /// Igual que <c>InicioLinux.fijar</c> del Núcleo (mismo texto de unidad), para que los dos reconozcan lo que
    /// escribe el otro. Si cambia uno, cambia el otro.
    /// </summary>
    public void FijarInicio(string supervisor, bool activo)
    {
        // El enlace se rehace siempre (puede venir de una instalación anterior o del Núcleo).
        foreach (var archivo in activo ? new[] { AutoarranqueAnterior, EnlaceUnidad } : [EnlaceUnidad, Unidad, AutoarranqueAnterior])
            if (File.Exists(archivo) || new FileInfo(archivo).LinkTarget is not null) File.Delete(archivo);
        if (activo)
        {
            EscribirAtomico(Unidad, TextoUnidad(supervisor));
            Directory.CreateDirectory(Path.GetDirectoryName(EnlaceUnidad)!);
            File.CreateSymbolicLink(EnlaceUnidad, Path.Combine("..", Servicio));
        }
        Ejecutar("systemctl", "--user", "daemon-reload");
    }

    internal static string TextoUnidad(string supervisor)
    {
        var ruta = supervisor.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("%", "%%").Replace("$", "$$");
        return "[Unit]\n"
            + "Description=D.A.R.K.\n"
            + $"PartOf={Objetivo}\n"
            + $"After={Objetivo}\n"
            + "StartLimitIntervalSec=120\n"
            + "StartLimitBurst=3\n"
            + "\n"
            + "[Service]\n"
            + "Type=simple\n"
            + $"ExecStart=\"{ruta}\"\n"
            + "KillMode=mixed\n"
            + "TimeoutStopSec=20\n"
            + "Restart=on-failure\n"
            + "RestartSec=5\n"
            + "\n"
            + "[Install]\n"
            + $"WantedBy={Objetivo}\n";
    }

    public void AbrirDark(string supervisor, string raizApp)
    {
        // Con el servicio activo lo arranca systemd (así lo vigila y lo reinicia); si no, se abre sin más.
        if (File.Exists(EnlaceUnidad) && Ejecutar("systemctl", "--user", "start", Servicio) == 0) return;
        using var proceso = Process.Start(new ProcessStartInfo(supervisor) { UseShellExecute = false, WorkingDirectory = raizApp })
            ?? throw new InvalidOperationException(Textos.T("No se pudo abrir D.A.R.K."));
    }

    // ------------------------------------------------------------------ desinstalar
    public PlanDesinstalacion PrepararDesinstalacion()
    {
        var raiz = LeerRegistro().Raiz;
        ValidarRaiz(raiz);
        return new PlanDesinstalacion(raiz, BuscarAnteriores(raiz));
    }

    public void EjecutarDesinstalacion(PlanDesinstalacion plan, Action<string, string> paso)
    {
        void Tramo(string id, Action accion) { paso(id, "haciendo"); accion(); paso(id, "listo"); }
        Tramo("cerrar", () =>
        {
            if (File.Exists(Unidad)) Ejecutar("systemctl", "--user", "stop", Servicio);
            ProcesosInstalados.EnsureStopped(plan.InstallRoot, "desinstalar");
            foreach (var anterior in plan.Anteriores) ProcesosInstalados.EnsureStopped(anterior, "desinstalar");
        });
        // Que no intente abrirse al iniciar la sesión una aplicación que ya no existe.
        Tramo("inicio", () => FijarInicio(Path.Combine(plan.InstallRoot, PasosInstalacion.NombreSupervisor), activo: false));
        Tramo("aplicacion", () => BorrarCarpeta(plan.InstallRoot));
        Tramo("anteriores", () => { foreach (var anterior in plan.Anteriores) BorrarCarpeta(anterior); });
        Tramo("limpieza", () =>
        {
            if (File.Exists(EntradaMenu)) File.Delete(EntradaMenu);
            Ejecutar("update-desktop-database", Path.GetDirectoryName(EntradaMenu)!);
            // En Linux se puede borrar el ejecutable en uso: la copia del instalador se va también.
            if (Directory.Exists(CarpetaInstalador)) Directory.Delete(CarpetaInstalador, recursive: true);
            var padre = Path.GetDirectoryName(CarpetaInstalador)!;
            if (Directory.Exists(padre) && !Directory.EnumerateFileSystemEntries(padre).Any()) Directory.Delete(padre);
        });
    }

    private static void ValidarRaiz(string raiz)
    {
        if (!PasosInstalacion.IsSafeInstallTarget(raiz, out var motivo)
            || PasosInstalacion.PathsOverlap(raiz, CarpetaInstalador))
            throw new InvalidDataException(Textos.T("La ruta registrada no es segura para desinstalar. ") + motivo);
        if (!Directory.Exists(raiz) || new DirectoryInfo(raiz).LinkTarget is not null)
            throw new InvalidDataException(Textos.T("La carpeta registrada no existe o es un enlace."));
        if (!File.Exists(Path.Combine(raiz, PasosInstalacion.NombreSupervisor))
            || !File.Exists(Path.Combine(raiz, "config", "runtime.json")))
            throw new InvalidDataException(Textos.T("La carpeta registrada no parece una instalación de D.A.R.K."));
    }

    private static IReadOnlyList<string> BuscarAnteriores(string raiz)
    {
        var padre = Path.GetDirectoryName(raiz) ?? throw new InvalidDataException(Textos.T("No se pudo determinar la carpeta de instalación."));
        return Directory.EnumerateDirectories(padre, Path.GetFileName(raiz) + ".previous-*", SearchOption.TopDirectoryOnly)
            .Where(ruta => new DirectoryInfo(ruta).LinkTarget is null
                           && File.Exists(Path.Combine(ruta, PasosInstalacion.NombreSupervisor))
                           && File.Exists(Path.Combine(ruta, "config", "runtime.json")))
            .Select(Path.GetFullPath)
            .ToArray();
    }

    /// <summary>Borra la carpeta sin seguir enlaces: un enlace dentro se quita, lo que apunta se queda.</summary>
    private static void BorrarCarpeta(string carpeta)
    {
        if (!Directory.Exists(carpeta)) return;
        foreach (var entrada in new DirectoryInfo(carpeta).EnumerateFileSystemInfos())
        {
            if (entrada.LinkTarget is not null || entrada is FileInfo) entrada.Delete();
            else BorrarCarpeta(entrada.FullName);
        }
        Directory.Delete(carpeta);
    }

    // ------------------------------------------------------------------ utilidades
    private static void EscribirAtomico(string ruta, string texto)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(ruta)!);
        var temporal = ruta + ".tmp";
        File.WriteAllText(temporal, texto, new UTF8Encoding(false));
        File.Move(temporal, ruta, overwrite: true);
    }

    /// <summary>Ejecuta una herramienta del escritorio si existe; su ausencia no es un error.</summary>
    [System.Runtime.InteropServices.DllImport("libc")]
    private static extern uint geteuid();

    private static int Ejecutar(string programa, params string[] argumentos)
    {
        if (DependenciasSistema.BuscarPrograma(programa) is not { } ruta) return -1;
        try
        {
            var inicio = new ProcessStartInfo(ruta, argumentos)
            {
                UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
            };
            // systemctl --user necesita el bus de la sesión; abierto fuera de ella (su, ssh) se busca en /run/user/<uid>.
            if (programa == "systemctl" && string.IsNullOrEmpty(Environment.GetEnvironmentVariable("XDG_RUNTIME_DIR"))
                && Directory.Exists($"/run/user/{geteuid()}"))
                inicio.Environment["XDG_RUNTIME_DIR"] = $"/run/user/{geteuid()}";
            using var proceso = Process.Start(inicio);
            if (proceso is null) return -1;
            var salida = proceso.StandardOutput.ReadToEndAsync();
            var errores = proceso.StandardError.ReadToEndAsync();
            // Parar el servicio puede llevar hasta TimeoutStopSec (20 s).
            if (!proceso.WaitForExit(30000)) { proceso.Kill(); return -1; }
            Task.WaitAll(salida, errores);
            return proceso.ExitCode;
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            return -1;
        }
    }
}
