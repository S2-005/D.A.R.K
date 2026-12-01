<p align="center">
  <img src="docs/img/instalador-instalando.png" alt="D.A.R.K. instalándose: cada pieza que llega energiza un vértice del núcleo" width="100%" />
</p>

# D.A.R.K.

**D.A.R.K.** es un asistente de escritorio para Windows que se maneja con la voz y el teclado. Vive en una esquina de la pantalla como un pequeño núcleo (el *centinela*), se despierta cuando le dices «Dark» o pulsas el centinela, abre aplicaciones, lee y redacta tu correo, consulta tu agenda, recuerda cosas por ti y piensa con modelos que corren en tu propio equipo o en la nube, como prefieras.

Todo lo importante pasa en tu equipo: la voz, la cámara y tus archivos no salen de él sin que tú lo elijas.

---

## Instalar D.A.R.K.

Solo necesitas un archivo: **`DarkInstaller.exe`**.

1. Descarga `DarkInstaller.exe` desde la sección **[Releases](../../releases)** de este repositorio.
2. Ejecútalo. Se instala solo para tu usuario, en `%LOCALAPPDATA%\Programs\DARK`, sin permisos de administrador (un componente externo opcional, como Ollama, puede pedirlos con su propio instalador).
3. El instalador se encarga del resto: mide tu equipo, propone qué instalar, descarga lo que falta, comprueba que cada pieza está intacta y la coloca en su sitio.
4. Al terminar pulsa **Abrir D.A.R.K.** Empieza el [primer arranque](#primer-arranque), donde D.A.R.K. se presenta y se deja listo contigo.

<table>
  <tr>
    <td width="33%"><img src="docs/img/instalador-equipo.png" alt="El instalador lee tu equipo y propone qué instalar" /></td>
    <td width="33%"><img src="docs/img/instalador-instalando.png" alt="Cada componente descargado energiza el núcleo" /></td>
    <td width="33%"><img src="docs/img/instalador-listo.png" alt="D.A.R.K. completo, listo para abrirse" /></td>
  </tr>
  <tr>
    <td align="center"><sub><b>1.</b> Lee tu equipo (RAM, gráfica, disco) y propone la instalación.</sub></td>
    <td align="center"><sub><b>2.</b> Cada pieza que llega se une al núcleo y lo enciende.</sub></td>
    <td align="center"><sub><b>3.</b> Completo: abrir D.A.R.K. y, si quieres, que arranque con Windows.</sub></td>
  </tr>
</table>

**Qué hace por dentro (para que sepas qué estás ejecutando):**

- Verifica un manifiesto firmado y la huella SHA-256 de cada descarga antes de instalar nada; solo se descarga desde los orígenes que el propio manifiesto lista.
- Muestra las condiciones y los avisos de licencias de cada componente en **Ver detalles**, donde también puedes quitar los componentes opcionales.
- Si se corta la conexión, lo explica en pantalla y puedes **Reintentar**: lo ya descargado se conserva.
- Los modelos de IA no vienen en el instalador: se eligen y se descargan después, durante el primer arranque.

**Requisitos:** Windows 10 u 11 de 64 bits, conexión a internet para la instalación y espacio libre en disco (el instalador te dice cuánto). La interfaz del instalador usa WebView2, que ya incluye Windows; si faltara, se abre automáticamente el instalador clásico.

**Reparar, actualizar y desinstalar**

- **Reparar o actualizar:** vuelve a ejecutar `DarkInstaller.exe` sobre la misma carpeta; la versión anterior se conserva como copia al lado.
- **Desinstalar:** *Configuración de Windows → Aplicaciones instaladas → D.A.R.K.* El desinstalador te explica qué quita (la aplicación y su inicio con Windows) y qué conserva (tu configuración, tareas, modelos y registros, en `%LOCALAPPDATA%\DARK`). Lo instalado aparte, como Ollama, no se toca.

---

## Primer arranque

La primera vez, D.A.R.K. no te enseña una pantalla de ajustes: **se presenta y te guía paso a paso**. El núcleo se aparta a un lado, lo que dice se escribe y se dice a la vez, y cada menú se construye ante ti. Puedes omitir lo que quieras: todo se cambia después desde el Centro de configuración.

<table>
  <tr>
    <td width="50%"><img src="docs/img/primer-arranque-ruta.png" alt="Elegir entre la ruta rápida y la personalizada" /></td>
    <td width="50%"><img src="docs/img/primer-arranque-voz.png" alt="Elegir la voz de Piper escuchando una muestra de cada una" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Ruta <b>rápida</b> (un preset y listo) o <b>personalizada</b> (menú por menú).</sub></td>
    <td align="center"><sub>Elige tu voz: pulsa <i>Escuchar</i> en cada voz de Piper antes de decidir.</sub></td>
  </tr>
</table>

El recorrido pasa por lo siguiente (Claves, Voz, Trato y Gestos son los menús de la ruta personalizada; la rápida aplica un preset):

| Paso | Qué decides |
|---|---|
| **Bienvenida** | Ver las condiciones que aceptaste al instalar. |
| **Tu equipo** | D.A.R.K. lee tu hardware y sugiere con qué modelos pensar sin saturar tu máquina. |
| **Ruta** | Rápida (presets) o personalizada. |
| **Claves y modelos** | Con qué piensa D.A.R.K.: modelos locales con Ollama, en la nube con tus propias claves, o ambos. Las claves van al almacén seguro de Windows y nunca se muestran. |
| **Voz de salida** | Cómo suena: voces locales de Piper (Davefx, Sharvard, Carlfm), voces de Windows o de proveedores en la nube. |
| **Trato** | Cómo te llama: *señor*, *señora*, tu nombre (por ejemplo «Andy») o ningún trato. Siempre te habla de usted. |
| **Gestos** | Si activas el *espejo de gestos* (ver abajo). Apagado por defecto. |
| **Prueba y resumen** | Comprueba que te oye y que lo oyes, y te dice qué puede hacer y qué le falta. |

---

## Atajos de teclado

Estos atajos funcionan en cualquier momento, estés donde estés en Windows:

| Atajo | Qué hace |
|---|---|
| **`Ctrl` + `Shift` + `J`** | **Escribirle a D.A.R.K.** Abre la caja de texto; escribe y pulsa `Enter` (`Shift`+`Enter` para salto de línea, `Esc` para cerrarla). Útil cuando no puedes hablar. |
| **`Ctrl` + `I`** | **Cambiar de interfaz.** Abre el carrusel con las cinco interfaces de D.A.R.K. alrededor del núcleo. |
| **`Ctrl` + `Alt` + `C`** | **Centro de configuración.** Voces, modelos, claves, trato, gestos, memoria, privacidad y estado del sistema. `Esc` lo cierra. |
| `Ctrl` + `Shift` + `F` | Abre el selector de archivos para pasárselos a D.A.R.K. |

Además de los atajos:

- Di **«Dark»** para despertarlo con la voz, o **pulsa el centinela** de la esquina inferior derecha: se encoge en una chispa, salta al centro y D.A.R.K. empieza a escucharte.
- Acércale el cursor al centinela y te enseña la hora, el estado del equipo y sus avisos pendientes.

### El carrusel de interfaces (`Ctrl` + `I`)

<p align="center">
  <img src="docs/img/carrusel-interfaces.png" alt="El carrusel de interfaces: cinco constelaciones alrededor del núcleo" width="80%" />
</p>

| Gesto | Qué hace |
|---|---|
| `←` `→` (o `↑` `↓`) | Gira el anillo, una interfaz por pulsación. |
| Rueda del ratón o panel táctil | Gira **una** posición por gesto, por largo que sea el desplazamiento. |
| `Enter` o clic en una pieza | Activa la interfaz que está delante. |
| `Esc` o `Ctrl` + `I` otra vez | Cierra el carrusel sin cambiar nada. |

Al activar una, la constelación del núcleo se desarma en sus puntos, que viajan y se reconectan formando la nueva interfaz: **Hipercubo Tesseract**, **Orbe Cuántico**, **Reactor Cibernético**, **Nebulosa** y **Jarvis**.

### El Centro de configuración (`Ctrl` + `Alt` + `C`)

Es el mismo recorrido del primer arranque, pero con todas las secciones a mano para cambiarlas cuando quieras: **Estado**, **Modelos de pensamiento**, **Voces**, **Claves**, **Voz de entrada**, **Cámara y biometría**, **Trato**, **Gestos**, **Memoria**, **Privacidad** y **Sistema**.

---

## Gestos con la mano

D.A.R.K. puede seguir tus manos con la cámara para que muevas, amplíes y gires los objetos de la pantalla. Como coordinar la mano con el objeto cuesta al principio, hay un **espejo de gestos** (Centro → *Gestos*): muestra detrás de la interfaz lo que ve la cámara, muy tenue y en espejo, con tu mano marcada en puntos y líneas.

<p align="center">
  <img src="docs/img/espejo-gestos.png" alt="El espejo de gestos: la mano marcada junto al núcleo" width="80%" />
</p>

| Modo | Cuándo se ve |
|---|---|
| **Apagado** (por defecto) | Nunca; los gestos funcionan igual. |
| **Al aparecer las manos** | Cuando la cámara ve una mano; se va solo poco después de que desaparezca. |
| **Siempre** | A la vista mientras los gestos estén activos. |

La imagen de la cámara no sale de tu equipo ni se guarda.

---

## Así arranca

<p align="center">
  <img src="docs/img/ignicion.png" alt="La ignición del arranque: el núcleo se construye punto a punto mientras se verifican los sistemas" width="80%" />
</p>

Al encender D.A.R.K. el núcleo se construye punto a punto mientras se comprueba cada sistema (núcleo, puente de interfaz, voz, modelos, visión). Es la misma lengua visual del instalador, del primer arranque y del cambio de interfaz.

---

## Para desarrolladores

D.A.R.K. es modular: el Núcleo Python procesa voz y texto, interpreta intenciones y coordina especialistas y herramientas; la interfaz React/TanStack se comunica con él por un bridge local; Electron presenta el overlay; y los servicios .NET administran modelos, tareas y, en instalaciones empaquetadas, el ciclo de vida del runtime.

### Componentes

- `dark_python/`: Núcleo, voz, memoria, intérprete, especialistas, herramientas, módulos Hive y adaptadores de modelos.
- `dark_frontend/`: interfaz React/TypeScript (overlay, primer arranque, carrusel de interfaces, espejo de gestos).
- `dark_electron/`: ventana de escritorio, overlay, **atajos globales** (`main.cjs`) y puente IPC.
- `DarkManager/`: Supervisor, DarkManager y DarkTaskManager (.NET 10).
- `DarkSetup/` y `DarkInstaller/`: detección de hardware, provisión de componentes y aplicación de instalación, reparación y desinstalación. La pantalla del instalador es una página web embebida con WebView2 (`DarkInstaller/ui/instalador.html`); el instalador clásico de Windows Forms queda como respaldo (`--clasico`).
- `config/runtime.json`: rutas, servicios, modelos y tiempos compartidos; `config/runtime.schema.json` define su esquema.
- `prototipos/`: los prototipos aprobados de cada experiencia visual (ignición, despertar, transformación, primer arranque, instalador). Son páginas HTML autónomas con datos simulados; sirve la carpeta con cualquier servidor estático (`python -m http.server --directory prototipos`).
- `docs/`: arquitectura, contratos, instalación y diseño. El índice y orden de autoridad están en [`docs/README.md`](docs/README.md).

### Ejecución en desarrollo

Prepara Python con `dark_python/requirements.txt`, instala las dependencias de la UI con `npm ci` dentro de `dark_frontend/` y las de Electron con `npm ci` dentro de `dark_electron/`.

```bash
# Núcleo (desde dark_python/)
python -m nucleo.dark_nucleo

# Hive
python -m modulos.hive.coordinador --host 0.0.0.0 --port 8766

# Interfaz (desde dark_frontend/): http://localhost:8080
npm run dev

# Escritorio (desde dark_electron/)
npm start
```

Los scripts `start_nucleo.bat` y `start_hive.bat` son lanzadores locales y requieren `.venv` en la raíz. Para probar el primer arranque sin el Núcleo, `?ignicion=1` fuerza la ignición y `?ignicion=despertar` anima el despertar del centinela.

### Instalador

```bash
dotnet build DarkInstaller/DarkInstaller.csproj                # desarrollo
dotnet run --project DarkInstaller -- --clasico                # el instalador clásico
python tools/installer/prepare_public_release.py --help        # prepara la publicación (manifiesto firmado + ZIP)
```

La compilación de **Release** se niega a construirse sin la clave pública del manifiesto de lanzamiento: es una salvaguarda, no un fallo. Las condiciones y el proceso de publicación están en [`docs/installer/`](docs/installer/).

### Pruebas

```bash
python -m unittest discover -s tests                           # suite del Núcleo (desde la raíz)
python -m pytest dark_python/herramientas/tests                # herramientas
node --test dark_frontend/src/lib/presencia/*.test.mjs         # lógica pura de la UI (también interfaces, gestos…)
dotnet run --project tests/DarkSetup.Validation                # validaciones de DarkSetup
```

### Configuración y secretos

Los servicios, puertos, modelos y rutas por defecto están en `config/runtime.json`; Python permite seleccionar otro archivo con `DARK_RUNTIME_CONFIG`. **No agregues claves privadas al runtime ni al repositorio.** `config/online_coder.example.json` es la plantilla para las credenciales del proveedor online; el archivo privado `config/online_coder.json` se mantiene fuera de Git. En un equipo instalado las claves van al Administrador de credenciales de Windows.

### Documentación

Empieza por [`docs/README.md`](docs/README.md) y [`docs/DARK_ARQUITECTURA_MAESTRA.md`](docs/DARK_ARQUITECTURA_MAESTRA.md). Manda el código: algunos documentos conservan partes históricas.
