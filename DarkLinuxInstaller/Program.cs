using System.Diagnostics;
using DarkSetup.Instalacion;
using Photino.NET;

// Este ejecutable solo existe para linux-x64.
[assembly: System.Runtime.Versioning.SupportedOSPlatform("linux")]

namespace DarkLinuxInstaller;

/// <summary>
/// Entrada del instalador de Linux. Sin argumentos instala; <c>--repair</c> repara la instalación registrada y
/// <c>--uninstall</c> la quita (es lo que ejecuta la acción «Desinstalar» del menú de aplicaciones).
/// </summary>
internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        // Herramienta de prueba (Development/Tester): recorre el protocolo de la página sin ventana.
        //   --prueba-sin-ventana <carpeta>   instala ahí, con inicio con la sesión activado
        //   --prueba-sin-ventana --uninstall desinstala
        if (args is ["--prueba-sin-ventana", var objetivo] && !new PaqueteInstalador(typeof(Program).Assembly).EsRelease)
            return AnfitrionConsola.Ejecutar(objetivo).GetAwaiter().GetResult();

        var modo = ModoInstalador.Instalar;
        string? rutaReparacion = null;
        if (args is ["--uninstall"]) modo = ModoInstalador.Desinstalar;
        else if (args is ["--repair"])
        {
            modo = ModoInstalador.Reparar;
            try { rutaReparacion = IntegracionLinux.LeerRegistro().Raiz; }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or InvalidOperationException
                                          or InvalidDataException or System.Text.Json.JsonException)
            {
                Console.Error.WriteLine(Textos.T("No se pudo determinar dónde está instalado D.A.R.K.: ") + error.Message);
                return 1;
            }
        }
        else if (args.Length > 0)
        {
            Console.Error.WriteLine("Uso: DarkLinuxInstaller [--repair | --uninstall]");
            return 2;
        }

        // La ventana necesita WebKitGTK 4.1; si falta, se ofrece instalarla antes de abrirla.
        if (!DependenciasSistema.PrepararVentana()) return 1;

        var ventana = new VentanaLinux(modo, rutaReparacion);
        ventana.Mostrar();
        return 0;
    }
}

/// <summary>Anfitrión de consola para <c>--prueba-sin-ventana</c>: imprime lo que la página recibiría.</summary>
internal sealed class AnfitrionConsola : IAnfitrionInstalador
{
    private readonly TaskCompletionSource<bool> fin = new(TaskCreationOptions.RunContinuationsAsynchronously);

    public static async Task<int> Ejecutar(string objetivo)
    {
        var desinstalar = objetivo == "--uninstall";
        var anfitrion = new AnfitrionConsola();
        var sesion = new SesionInstalador(anfitrion, new IntegracionLinux(), new PaqueteInstalador(typeof(Program).Assembly),
            desinstalar ? ModoInstalador.Desinstalar : ModoInstalador.Instalar);
        await sesion.AlRecibirAsync("""{"op":"listo"}""");
        if (desinstalar) await sesion.AlRecibirAsync("""{"op":"desinstalar"}""");
        else await sesion.AlRecibirAsync(System.Text.Json.JsonSerializer.Serialize(new { op = "instalar", acepto = true, destino = objetivo }));
        var ok = await anfitrion.fin.Task;
        if (ok && !desinstalar) await sesion.AlRecibirAsync("""{"op":"cerrar","inicio":true}""");
        return ok ? 0 : 1;
    }

    public void Enviar(string json)
    {
        using var doc = System.Text.Json.JsonDocument.Parse(json);
        var tipo = doc.RootElement.TryGetProperty("tipo", out var t) ? t.GetString() : null;
        // El estado lleva el texto completo de las condiciones: se resume.
        Console.WriteLine(tipo == "estado" ? "estado: " + Resumir(doc.RootElement) : json);
        if (tipo == "fin") fin.TrySetResult(!doc.RootElement.TryGetProperty("ok", out var ok) || ok.ValueKind != System.Text.Json.JsonValueKind.False);
        if (tipo == "error") fin.TrySetResult(false);   // sin nadie que corrija, cualquier error termina la prueba
    }

    private static string Resumir(System.Text.Json.JsonElement estado) =>
        $"manifiesto={estado.GetProperty("manifiesto")} equipo={estado.GetProperty("equipo")} "
        + $"artefactos={estado.GetProperty("artefactos").GetArrayLength()} destino={estado.GetProperty("destino")} "
        + $"desinstalacion={estado.GetProperty("desinstalacion")}";

    public string? ElegirCarpeta(string inicial) => null;
    public void AbrirExterno(string destino) => Console.WriteLine("abrir: " + destino);
    public void Avisar(string titulo, string mensaje) => Console.Error.WriteLine($"aviso: {titulo}: {mensaje}");
    public void Cerrar() => Console.WriteLine("cerrar");
}

/// <summary>
/// La ventana de Linux: Photino (GTK + WebKitGTK) muestra <c>instalador.html</c> y <see cref="SesionInstalador"/>
/// hace todo lo demás, igual que en Windows. La página habla el idioma de WebView2
/// (<c>window.chrome.webview</c>); un pequeño puente lo traduce al de Photino (<c>window.external</c>).
/// </summary>
internal sealed class VentanaLinux : IAnfitrionInstalador
{
    /// <summary>
    /// Se inserta al principio de la página: si no hay WebView2, <c>chrome.webview</c> se apoya en
    /// <c>window.external</c> de Photino. Los objetos viajan como JSON en los dos sentidos, como en WebView2.
    /// </summary>
    private const string Puente = """
        <script>
        (function () {
          if (window.chrome && window.chrome.webview) return;
          if (!window.external || typeof window.external.sendMessage !== "function") return;
          var oyentes = [];
          window.external.receiveMessage(function (texto) {
            var datos; try { datos = JSON.parse(texto); } catch (e) { return; }
            oyentes.forEach(function (f) { f({ data: datos }); });
          });
          window.chrome = window.chrome || {};
          window.chrome.webview = {
            postMessage: function (o) { window.external.sendMessage(JSON.stringify(o)); },
            addEventListener: function (tipo, f) { if (tipo === "message") oyentes.push(f); },
          };
        })();
        </script>
        """;

    private readonly PaqueteInstalador paquete = new(typeof(VentanaLinux).Assembly);
    private readonly SesionInstalador sesion;
    private readonly PhotinoWindow ventana;
    private bool cerrada;

    public VentanaLinux(ModoInstalador modo, string? rutaReparacion)
    {
        sesion = new SesionInstalador(this, new IntegracionLinux(), paquete, modo, rutaReparacion);
        ventana = new PhotinoWindow()
            .SetLogVerbosity(paquete.EsDesarrollo ? 1 : 0)   // Photino registra cada mensaje (con rutas) en la salida.
            .SetTitle(SesionInstalador.Titulo(modo))
            .SetUseOsDefaultSize(false)
            .SetSize(1180, 780)
            .SetMinSize(900, 640)
            .Center()
            .SetDevToolsEnabled(paquete.EsDesarrollo)
            .SetContextMenuEnabled(false)
            .RegisterWebMessageReceivedHandler(async (_, mensaje) => await sesion.AlRecibirAsync(mensaje))
            // Mientras se instala, cerrar cancela (lo descargado a medias se conserva para reanudar).
            .RegisterWindowClosingHandler((_, _) => !sesion.PuedeCerrar());
    }

    public void Mostrar()
    {
        var pagina = paquete.LeerPagina();
        var cabeza = pagina.IndexOf("<head>", StringComparison.OrdinalIgnoreCase);
        pagina = cabeza < 0 ? Puente + pagina : pagina.Insert(cabeza + "<head>".Length, Puente);
        ventana.LoadRawString(pagina);
        ventana.WaitForClose();
        cerrada = true;
    }

    // ------------------------------------------------------------------ IAnfitrionInstalador
    public void Enviar(string json)
    {
        if (cerrada) return;
        // Photino lleva el mensaje al hilo de GTK y espera a que salga, así que llegan en orden.
        ventana.SendWebMessage(json);
    }

    public string? ElegirCarpeta(string inicial)
    {
        var elegidas = ventana.ShowOpenFolder(Textos.T("Elige la carpeta donde instalar D.A.R.K."), inicial, false);
        return elegidas is { Length: > 0 } && !string.IsNullOrWhiteSpace(elegidas[0]) ? elegidas[0] : null;
    }

    public void AbrirExterno(string destino)
    {
        // xdg-open abre la URL o el archivo con la aplicación que el usuario tenga para ello.
        using var proceso = Process.Start(new ProcessStartInfo("xdg-open", [destino]) { UseShellExecute = false })
            ?? throw new InvalidOperationException(Textos.T("No se pudo ejecutar xdg-open."));
    }

    public void Avisar(string titulo, string mensaje) =>
        ventana.ShowMessage(titulo, mensaje, PhotinoDialogButtons.Ok, PhotinoDialogIcon.Warning);

    public void Cerrar()
    {
        if (!cerrada) ventana.Close();
    }
}
