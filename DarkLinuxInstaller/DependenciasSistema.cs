using DarkSetup.Instalacion;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace DarkLinuxInstaller;

/// <summary>
/// Lo que D.A.R.K. necesita del sistema y no puede traer en su carpeta: la ventana del instalador (WebKitGTK 4.1),
/// lo que pide Electron (NSS, ALSA, GBM), los avisos de escritorio (libnotify) y xdg-open. D.A.R.K. se instala en la
/// carpeta del usuario sin root; solo esto va al sistema, con el gestor de paquetes de la distro. Se muestra la
/// lista y se pide la contraseña una sola vez con pkexec (o sudo si el instalador se abrió desde una terminal).
/// </summary>
internal static class DependenciasSistema
{
    internal enum Gestor { Pacman, Apt, Dnf, Zypper }

    /// <summary>Una dependencia: cómo saber si está (biblioteca o programa) y cómo se llama en cada distro.</summary>
    internal sealed record Dependencia(string Para, string? Biblioteca, string? Programa,
        string Pacman, string Apt, string Dnf, string Zypper, bool Imprescindible = false)
    {
        public string Paquete(Gestor gestor) => gestor switch
        {
            Gestor.Pacman => Pacman,
            Gestor.Apt => Apt,
            Gestor.Dnf => Dnf,
            _ => Zypper,
        };
    }

    internal static readonly IReadOnlyList<Dependencia> Todas =
    [
        new("la ventana del instalador", "libwebkit2gtk-4.1.so.0", null,
            "webkit2gtk-4.1", "libwebkit2gtk-4.1-0", "webkit2gtk4.1", "libwebkit2gtk-4_1-0", Imprescindible: true),
        new("la interfaz de D.A.R.K.", "libnss3.so", null, "nss", "libnss3", "nss", "mozilla-nss"),
        new("el sonido de la interfaz", "libasound.so.2", null, "alsa-lib", "libasound2", "alsa-lib", "libasound2"),
        new("el dibujo acelerado", "libgbm.so.1", null, "mesa", "libgbm1", "mesa-libgbm", "libgbm1"),
        new("los avisos de escritorio", null, "notify-send", "libnotify", "libnotify-bin", "libnotify", "libnotify-tools"),
        new("abrir enlaces y archivos", null, "xdg-open", "xdg-utils", "xdg-utils", "xdg-utils", "xdg-utils"),
    ];

    /// <summary>
    /// Antes de abrir la ventana: si falta algo, muestra la lista y ofrece instalarlo. Devuelve false solo si la
    /// ventana no puede abrirse (falta WebKitGTK y no se instaló); lo demás se puede completar después.
    /// </summary>
    public static bool PrepararVentana()
    {
        var faltan = Todas.Where(d => !Presente(d)).ToList();
        if (faltan.Count == 0) return true;

        var gestor = DetectarGestor();
        var lista = string.Join("\n", faltan.Select(d => Textos.T("  • {0} — para {1}", (gestor is { } g ? d.Paquete(g) : d.Biblioteca ?? d.Programa), Textos.T(d.Para))));
        var imprescindible = faltan.Any(d => d.Imprescindible);
        if (gestor is null)
        {
            Avisar(Textos.T("Faltan componentes del sistema"),
                Textos.T("D.A.R.K. necesita estos componentes y no reconozco el gestor de paquetes de esta distribución:\n\n")
                + lista + Textos.T("\n\nInstálalos con el gestor de tu sistema y vuelve a abrir el instalador."));
            return !imprescindible;
        }

        var paquetes = faltan.Select(d => d.Paquete(gestor.Value)).Distinct().ToArray();
        var pregunta = Textos.T("Para funcionar, D.A.R.K. necesita instalar en el sistema:\n\n") + lista
            + Textos.T("\n\nD.A.R.K. se instala en tu carpeta personal; solo esto necesita permisos de administrador, y se pedirá la contraseña una vez.\n\n¿Instalarlos ahora?");
        if (!Preguntar(Textos.T("Componentes del sistema"), pregunta))
        {
            if (imprescindible)
                Avisar(Textos.T("No se puede abrir el instalador"), Textos.T("Sin WebKitGTK 4.1 no se puede mostrar la ventana del instalador."));
            return !imprescindible;
        }

        var (programa, argumentos) = OrdenInstalar(gestor.Value, paquetes);
        if (!EjecutarComoAdministrador(programa, argumentos, out var error))
        {
            Avisar(Textos.T("No se instalaron los componentes"), error + Textos.T("\n\nPuedes instalarlos a mano con:\n\n  sudo ")
                + programa + " " + string.Join(' ', argumentos));
            return !imprescindible || Todas.Where(d => d.Imprescindible).All(Presente);
        }
        var siguen = Todas.Where(d => !Presente(d)).ToList();
        if (siguen.Count > 0)
            Avisar(Textos.T("Faltan componentes"), Textos.T("Siguen sin estar:\n\n") + string.Join("\n", siguen.Select(d => "  • " + d.Paquete(gestor.Value))));
        return siguen.All(d => !d.Imprescindible);
    }

    internal static (string Programa, string[] Argumentos) OrdenInstalar(Gestor gestor, IReadOnlyList<string> paquetes) => gestor switch
    {
        Gestor.Pacman => ("pacman", ["-S", "--needed", "--noconfirm", .. paquetes]),
        Gestor.Apt => ("apt-get", ["install", "-y", "--no-install-recommends", .. paquetes]),
        Gestor.Dnf => ("dnf", ["install", "-y", .. paquetes]),
        _ => ("zypper", ["--non-interactive", "install", .. paquetes]),
    };

    internal static Gestor? DetectarGestor(Func<string, bool>? existe = null)
    {
        existe ??= p => BuscarPrograma(p) is not null;
        if (existe("pacman")) return Gestor.Pacman;
        if (existe("apt-get")) return Gestor.Apt;
        if (existe("dnf")) return Gestor.Dnf;
        if (existe("zypper")) return Gestor.Zypper;
        return null;
    }

    private static bool Presente(Dependencia dependencia)
    {
        if (dependencia.Programa is { } programa) return BuscarPrograma(programa) is not null;
        if (dependencia.Biblioteca is not { } biblioteca) return true;
        if (!NativeLibrary.TryLoad(biblioteca, out var manejador)) return false;
        NativeLibrary.Free(manejador);
        return true;
    }

    internal static string? BuscarPrograma(string nombre) =>
        (Environment.GetEnvironmentVariable("PATH") ?? "/usr/local/bin:/usr/bin:/bin")
            .Split(':', StringSplitOptions.RemoveEmptyEntries)
            .Select(carpeta => Path.Combine(carpeta, nombre))
            .FirstOrDefault(File.Exists);

    private static bool DesdeTerminal => !Console.IsInputRedirected && !Console.IsOutputRedirected;

    /// <summary>pkexec pide la contraseña con el diálogo del escritorio; desde una terminal sin él, sudo.</summary>
    private static bool EjecutarComoAdministrador(string programa, string[] argumentos, out string error)
    {
        var ruta = BuscarPrograma(programa) ?? programa;
        string lanzador;
        if (Environment.UserName == "root") lanzador = "";   // Ya somos administrador (p. ej. al preparar la ISO).
        else if (BuscarPrograma("pkexec") is { } pkexec) lanzador = pkexec;
        else if (DesdeTerminal && BuscarPrograma("sudo") is { } sudo) lanzador = sudo;
        else
        {
            error = Textos.T("No hay pkexec (polkit) para pedir permisos de administrador.");
            return false;
        }
        var inicio = new ProcessStartInfo(lanzador.Length > 0 ? lanzador : ruta) { UseShellExecute = false };
        // apt no debe abrir preguntas interactivas: pkexec limpia el entorno, así que va como argumento.
        if (programa == "apt-get") inicio.Environment["DEBIAN_FRONTEND"] = "noninteractive";
        if (programa == "apt-get" && lanzador.Length > 0) { inicio.ArgumentList.Add("env"); inicio.ArgumentList.Add("DEBIAN_FRONTEND=noninteractive"); }
        if (lanzador.Length > 0) inicio.ArgumentList.Add(ruta);
        foreach (var argumento in argumentos) inicio.ArgumentList.Add(argumento);
        try
        {
            using var proceso = Process.Start(inicio) ?? throw new InvalidOperationException(Textos.T("No se pudo iniciar ") + inicio.FileName);
            proceso.WaitForExit();
            // pkexec devuelve 126 si se cancela el diálogo y 127 si no se autoriza.
            error = proceso.ExitCode switch
            {
                0 => "",
                126 or 127 => Textos.T("No se autorizó la instalación."),
                var codigo => Textos.T("El gestor de paquetes terminó con el código {0}.", codigo),
            };
            return proceso.ExitCode == 0;
        }
        catch (Exception fallo) when (fallo is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            error = fallo.Message;
            return false;
        }
    }

    // ------------------------------------------------------------------ diálogos antes de la ventana
    // Aún no hay WebKit: se pregunta con zenity o kdialog si están, y si no, en la terminal.
    private static bool Preguntar(string titulo, string texto)
    {
        if (BuscarPrograma("zenity") is { } zenity)
            return Dialogo(zenity, "--question", "--title=" + titulo, "--text=" + texto, "--ok-label=" + Textos.T("Instalar"), "--cancel-label=" + Textos.T("Ahora no")) == 0;
        if (BuscarPrograma("kdialog") is { } kdialog)
            return Dialogo(kdialog, "--title", titulo, "--yesno", texto) == 0;
        if (DesdeTerminal)
        {
            Console.WriteLine(texto + Textos.T(" [S/n] "));
            var respuesta = Console.ReadLine()?.Trim().ToLowerInvariant();
            return respuesta is null or "" or "s" or "si" or "sí" or "y" or "yes";
        }
        // Sin diálogos ni terminal, el propio diálogo de pkexec muestra la orden con los paquetes.
        return true;
    }

    private static void Avisar(string titulo, string texto)
    {
        Console.Error.WriteLine(titulo + "\n" + texto);
        if (BuscarPrograma("zenity") is { } zenity) Dialogo(zenity, "--warning", "--title=" + titulo, "--text=" + texto);
        else if (BuscarPrograma("kdialog") is { } kdialog) Dialogo(kdialog, "--title", titulo, "--sorry", texto);
        else if (BuscarPrograma("notify-send") is { } notify) Dialogo(notify, titulo, texto);
    }

    private static int Dialogo(string programa, params string[] argumentos)
    {
        try
        {
            using var proceso = Process.Start(new ProcessStartInfo(programa, argumentos) { UseShellExecute = false });
            if (proceso is null) return -1;
            proceso.WaitForExit();
            return proceso.ExitCode;
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            return -1;
        }
    }
}
