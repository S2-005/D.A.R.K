using System.Reflection;
using System.Security.Cryptography;
using System.Text;

namespace DarkSetup.Instalacion;

/// <summary>
/// Lo que viaja dentro del ejecutable del instalador (de Windows o de Linux): la clave pública de confianza,
/// el manifiesto firmado, la lista de hosts HTTPS aprobados, el texto de las condiciones y la página. Los dos
/// instaladores los incrustan con los mismos nombres lógicos (<c>DarkInstaller.*</c>); junto al ejecutable, un
/// manifiesto o una lista de hosts sueltos tienen prioridad (así se prueba un manifiesto nuevo sin recompilar).
/// </summary>
public sealed class PaqueteInstalador
{
    private const string Prefijo = "DarkInstaller.";
    private readonly Assembly ensamblado;

    public PaqueteInstalador(Assembly ensamblado)
    {
        this.ensamblado = ensamblado;
        TermsVersion = LeerMetadato("InstallerTermsVersion") ?? "0.1-draft";
        TermsBytes = LeerRecursoBytes("terms.md",
            Textos.T("Este paquete no incluye el texto de condiciones que se debe mostrar antes de aceptar."));
        Terms = new UTF8Encoding(false, true).GetString(TermsBytes).TrimStart('﻿');
        TermsSha256 = Convert.ToHexString(SHA256.HashData(TermsBytes)).ToLowerInvariant();
    }

    public string TermsVersion { get; }
    public byte[] TermsBytes { get; }
    public string Terms { get; }
    public string TermsSha256 { get; }

    public string? LeerMetadato(string clave) => ensamblado
        .GetCustomAttributes<AssemblyMetadataAttribute>()
        .SingleOrDefault(atributo => atributo.Key == clave)?.Value;

    public bool EsDesarrollo => string.Equals(LeerMetadato("InstallerDistributionChannel"), "Development",
        StringComparison.OrdinalIgnoreCase);

    /// <summary>El canal público (Release); Development y Tester admiten herramientas de prueba.</summary>
    public bool EsRelease => string.Equals(LeerMetadato("InstallerDistributionChannel"), "Release",
        StringComparison.OrdinalIgnoreCase);

    public string LeerClavePublica()
    {
        using var flujo = ensamblado.GetManifestResourceStream(Prefijo + "release-manifest-public.pem")
            ?? throw new FileNotFoundException(Textos.T("Este paquete no incluye la clave pública de confianza para el manifiesto de lanzamiento."));
        using var lector = new StreamReader(flujo);
        return lector.ReadToEnd();
    }

    public byte[] LeerManifiesto()
    {
        var suelto = Path.Combine(AppContext.BaseDirectory, "release-manifest.signed.json");
        if (File.Exists(suelto)) return File.ReadAllBytes(suelto);
        return LeerRecursoBytes("release-manifest.signed.json", Textos.T("Este paquete no incluye un manifiesto de lanzamiento firmado."));
    }

    public string[] LeerHostsPermitidos()
    {
        var suelto = Path.Combine(AppContext.BaseDirectory, "release-source-hosts.txt");
        if (File.Exists(suelto)) return File.ReadAllLines(suelto);
        using var flujo = ensamblado.GetManifestResourceStream(Prefijo + "release-source-hosts.txt")
            ?? throw new FileNotFoundException(Textos.T("Falta la lista de hosts HTTPS aprobados."));
        using var lector = new StreamReader(flujo, Encoding.UTF8, detectEncodingFromByteOrderMarks: true);
        return lector.ReadToEnd().Split(["\r\n", "\n"], StringSplitOptions.None);
    }

    /// <summary>La página del instalador (<c>instalador.html</c>), la misma en los dos sistemas.</summary>
    public string LeerPagina()
    {
        using var flujo = ensamblado.GetManifestResourceStream(Prefijo + "ui.html")
            ?? throw new InvalidDataException(Textos.T("Falta la página del instalador."));
        using var lector = new StreamReader(flujo, Encoding.UTF8);
        return lector.ReadToEnd();
    }

    private byte[] LeerRecursoBytes(string nombre, string siFalta)
    {
        using var flujo = ensamblado.GetManifestResourceStream(Prefijo + nombre) ?? throw new FileNotFoundException(siFalta);
        using var memoria = new MemoryStream();
        flujo.CopyTo(memoria);
        return memoria.ToArray();
    }
}
