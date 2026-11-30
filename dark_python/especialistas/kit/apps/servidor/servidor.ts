// Servidor local genérico de las apps de D.A.R.K. (bloque F1).
//
// No conoce la app: lee su app.json y aplica las mismas reglas que el navegador
// (`datos.ts`), así que servidor y navegador no pueden contradecirse. El navegador
// manda operaciones, nunca el almacén entero; el servidor comprueba que la app las
// permite, las aplica y las guarda en SQLite. Cada visitante tiene su sesión (cookie
// httpOnly) con su carrito; las credenciales nunca salen del servidor.
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { randomBytes } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import { existsSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { dirname, extname, join, normalize, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import {
  aplicarOperacion,
  cargarAlmacen,
  guardarAlmacen,
  iniciarSesionLocal,
  registrarUsuarioLocal,
  fusionarCarritos,
  vistaParaSesion,
  type ContextoOperacion,
  type AccionApp,
  type AlmacenDatos,
  type AppDatos,
  type LineaCarrito,
  type Operacion,
  type SesionLocal,
} from "../datos.ts";

const CLAVE_CARRITO = "__dark_carrito__";
const COOKIE = "dark_sesion";
const DURACION_SESION_MS = 30 * 24 * 3600 * 1000;
const MAX_CUERPO = 1024 * 1024;
const MAX_FALLOS_LOGIN = 5;
const BLOQUEO_LOGIN_MS = 60 * 1000;

const TIPOS: Record<string, string> = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
  ".webp": "image/webp", ".woff2": "font/woff2", ".woff": "font/woff", ".ico": "image/x-icon",
  ".txt": "text/plain; charset=utf-8",
};

export interface OpcionesServidor {
  app: AppDatos;
  /** Ruta del archivo SQLite, o ":memory:" para pruebas y revisiones. */
  rutaDb: string;
  /** Carpeta `dist` compilada; sin ella el servidor solo atiende la API. */
  dist?: string;
}

interface FilaSesion { token: string; sesion: SesionLocal | null; carrito: LineaCarrito[] }

class ErrorPeticion extends Error {
  estado: number;
  constructor(estado: number, mensaje: string) {
    super(mensaje);
    this.estado = estado;
  }
}

function abrirDb(ruta: string): DatabaseSync {
  if (ruta !== ":memory:") mkdirSync(dirname(ruta), { recursive: true });
  const db = new DatabaseSync(ruta);
  db.exec(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS almacen (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS administradores (registro TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS carritos (registro TEXT PRIMARY KEY, carrito TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sesiones (
      token TEXT PRIMARY KEY,
      expira INTEGER NOT NULL,
      sesion TEXT,
      carrito TEXT NOT NULL DEFAULT '[]'
    );
  `);
  return db;
}

function leerCookie(peticion: IncomingMessage): string {
  for (const parte of String(peticion.headers.cookie ?? "").split(";")) {
    const [nombre, ...valor] = parte.trim().split("=");
    if (nombre === COOKIE) return valor.join("=");
  }
  return "";
}

function responder(respuesta: ServerResponse, estado: number, cuerpo: unknown, cabeceras: Record<string, string> = {}) {
  respuesta.writeHead(estado, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    ...cabeceras,
  });
  respuesta.end(JSON.stringify(cuerpo));
}

async function leerJson(peticion: IncomingMessage): Promise<Record<string, unknown>> {
  if (!String(peticion.headers["content-type"] ?? "").includes("application/json")) {
    throw new ErrorPeticion(415, "La petición debe ser JSON.");
  }
  const partes: Buffer[] = [];
  let total = 0;
  for await (const parte of peticion) {
    total += (parte as Buffer).length;
    if (total > MAX_CUERPO) throw new ErrorPeticion(413, "La petición es demasiado grande.");
    partes.push(parte as Buffer);
  }
  try {
    const cuerpo = JSON.parse(Buffer.concat(partes).toString("utf-8") || "{}");
    if (!cuerpo || typeof cuerpo !== "object" || Array.isArray(cuerpo)) throw new Error();
    return cuerpo as Record<string, unknown>;
  } catch {
    throw new ErrorPeticion(400, "El cuerpo de la petición no es JSON válido.");
  }
}

export function crearServidor({ app, rutaDb, dist }: OpcionesServidor) {
  const appServidor: AppDatos = { ...app, persistencia: true };
  const db = abrirDb(rutaDb);
  // El almacén compartido (registros y credenciales) va en una fila, con las mismas
  // funciones de carga y guardado que el navegador: semillas, validación al cargar y
  // datos incompatibles se tratan igual. El carrito no: es de cada sesión.
  const adaptador = {
    getItem: (clave: string) =>
      (db.prepare("SELECT valor FROM almacen WHERE clave = ?").get(clave) as { valor?: string } | undefined)?.valor ?? null,
    setItem: (clave: string, valor: string) => {
      db.prepare("INSERT INTO almacen (clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor")
        .run(clave, valor);
    },
  };
  let almacen: AlmacenDatos = sinCarrito(cargarAlmacen(appServidor, adaptador).datos);
  const fallosLogin = new Map<string, { fallos: number; hasta: number }>();
  let cola: Promise<unknown> = Promise.resolve();

  function sinCarrito(datos: AlmacenDatos): AlmacenDatos {
    const { [CLAVE_CARRITO]: _carrito, ...resto } = datos;
    return resto as AlmacenDatos;
  }

  function guardar(datos: AlmacenDatos) {
    const error = guardarAlmacen(appServidor, sinCarrito(datos), adaptador);
    if (error) throw new Error(error);
    almacen = sinCarrito(datos);
  }

  function carritoVigente(carrito: LineaCarrito[]): LineaCarrito[] {
    const productos = new Set((app.acciones ?? []).filter((accion) => accion.tipo === "carrito")
      .flatMap((accion) => almacen[accion.modelo ?? ""] ?? []).map((registro) => registro.id));
    return carrito.filter((linea) => productos.has(linea.productoId));
  }

  function sesionDe(peticion: IncomingMessage, crear: boolean): { fila: FilaSesion | null; cookie?: string } {
    const token = leerCookie(peticion);
    const ahora = Date.now();
    if (token) {
      const fila = db.prepare("SELECT token, expira, sesion, carrito FROM sesiones WHERE token = ?").get(token) as
        { token: string; expira: number; sesion: string | null; carrito: string } | undefined;
      if (fila && fila.expira > ahora) {
        db.prepare("UPDATE sesiones SET expira = ? WHERE token = ?").run(ahora + DURACION_SESION_MS, token);
        return { fila: { token, sesion: fila.sesion ? JSON.parse(fila.sesion) : null,
          carrito: carritoVigente(JSON.parse(fila.carrito)) } };
      }
      if (fila) db.prepare("DELETE FROM sesiones WHERE token = ?").run(token);
    }
    if (!crear) return { fila: null };
    const nuevo = randomBytes(32).toString("base64url");
    db.prepare("INSERT INTO sesiones (token, expira) VALUES (?, ?)").run(nuevo, ahora + DURACION_SESION_MS);
    return {
      fila: { token: nuevo, sesion: null, carrito: [] },
      cookie: `${COOKIE}=${nuevo}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${DURACION_SESION_MS / 1000}`,
    };
  }

  function guardarSesion(fila: FilaSesion) {
    db.prepare("UPDATE sesiones SET sesion = ?, carrito = ? WHERE token = ?")
      .run(fila.sesion ? JSON.stringify(fila.sesion) : null, JSON.stringify(fila.carrito), fila.token);
    // Con sesión, el carrito también es de la cuenta: sigue ahí desde otro navegador.
    if (fila.sesion) {
      db.prepare("INSERT INTO carritos (registro, carrito) VALUES (?, ?) "
        + "ON CONFLICT(registro) DO UPDATE SET carrito = excluded.carrito")
        .run(fila.sesion.registroId, JSON.stringify(fila.carrito));
    }
  }

  function carritoDeCuenta(registroId: string): LineaCarrito[] {
    const fila = db.prepare("SELECT carrito FROM carritos WHERE registro = ?").get(registroId) as
      { carrito?: string } | undefined;
    try {
      return fila?.carrito ? JSON.parse(fila.carrito) : [];
    } catch {
      return [];
    }
  }

  function contexto(fila: FilaSesion | null): ContextoOperacion {
    return { usuario: fila?.sesion?.usuario, admin: Boolean(fila?.sesion?.admin) };
  }

  function estado(fila: FilaSesion | null) {
    return {
      datos: vistaParaSesion(app, { ...almacen, [CLAVE_CARRITO]: fila?.carrito ?? [] }, contexto(fila)),
      sesion: fila?.sesion ?? null,
    };
  }

  function esAdmin(registroId: string): boolean {
    return Boolean(db.prepare("SELECT 1 AS si FROM administradores WHERE registro = ?").get(registroId));
  }

  function accionDeAcceso(id: unknown): AccionApp {
    const accion = app.acciones?.find((candidata) => candidata.id === id && candidata.tipo === "acceso-local");
    const modelo = app.modelos.find((candidato) => candidato.id === accion?.modelo);
    if (!accion || !modelo) throw new ErrorPeticion(400, "La acción de acceso no está declarada en la app.");
    // Como en el navegador: sin «campos», el formulario usa los del modelo.
    return { ...accion, campos: accion.campos ?? modelo.campos.map((campo) => campo.id) };
  }

  // Las modificaciones se atienden de una en una: el registro hace una espera
  // (derivar la contraseña) y nada debe colarse entre leer y guardar el almacén.
  function enCola<T>(trabajo: () => Promise<T>): Promise<T> {
    const siguiente = cola.then(trabajo, trabajo);
    cola = siguiente.catch(() => undefined);
    return siguiente;
  }

  async function api(peticion: IncomingMessage, respuesta: ServerResponse, ruta: string) {
    const metodo = peticion.method ?? "GET";
    if (metodo === "GET" && ruta === "/api/estado") {
      const { fila, cookie } = sesionDe(peticion, true);
      return responder(respuesta, 200, estado(fila), cookie ? { "Set-Cookie": cookie } : {});
    }
    if (metodo !== "POST") throw new ErrorPeticion(405, "Método no permitido.");
    const origen = peticion.headers.origin;
    if (origen && origen !== `http://${peticion.headers.host}`) {
      throw new ErrorPeticion(403, "Origen no permitido.");
    }
    const cuerpo = await leerJson(peticion);
    return enCola(async () => {
      const { fila, cookie } = sesionDe(peticion, true);
      const cabeceras: Record<string, string> = cookie ? { "Set-Cookie": cookie } : {};
      const sesion = fila!;
      if (ruta === "/api/operacion") {
        const siguiente = aplicarOperacion(appServidor,
          { ...almacen, [CLAVE_CARRITO]: sesion.carrito }, cuerpo.operacion as Operacion,
          new Date(), contexto(sesion));
        sesion.carrito = (siguiente[CLAVE_CARRITO] ?? []) as LineaCarrito[];
        guardar(siguiente);
        guardarSesion(sesion);
        return responder(respuesta, 200, estado(sesion), cabeceras);
      }
      if (ruta === "/api/registro") {
        const accion = accionDeAcceso(cuerpo.accion);
        const resultado = await registrarUsuarioLocal(appServidor, almacen, accion,
          (cuerpo.valores ?? {}) as Record<string, unknown>, String(cuerpo.contrasena ?? ""), () => almacen);
        if (resultado.error) throw new ErrorPeticion(400, resultado.error);
        const anteriores = new Set((almacen[accion.modelo!] ?? []).map((registro) => registro.id));
        guardar(resultado.datos);
        // La primera cuenta administra la app si así lo declara.
        const nueva = (almacen[accion.modelo!] ?? []).find((registro) => !anteriores.has(registro.id));
        const hayAdmin = db.prepare("SELECT 1 AS si FROM administradores LIMIT 1").get();
        if (app.servidor?.admin === "primer_usuario" && nueva && !hayAdmin) {
          db.prepare("INSERT INTO administradores (registro) VALUES (?)").run(nueva.id);
        }
        return responder(respuesta, 200, estado(sesion), cabeceras);
      }
      if (ruta === "/api/login") {
        const accion = accionDeAcceso(cuerpo.accion);
        const usuario = String(cuerpo.usuario ?? "").trim().toLowerCase();
        const bloqueo = fallosLogin.get(usuario);
        if (bloqueo && bloqueo.hasta > Date.now()) {
          throw new ErrorPeticion(429, "Demasiados intentos. Espera un minuto y vuelve a probar.");
        }
        const resultado = await iniciarSesionLocal(appServidor, almacen, accion,
          String(cuerpo.usuario ?? ""), String(cuerpo.contrasena ?? ""));
        if (resultado.error || !resultado.sesion) {
          const fallos = (bloqueo?.fallos ?? 0) + 1;
          fallosLogin.set(usuario, { fallos, hasta: fallos >= MAX_FALLOS_LOGIN ? Date.now() + BLOQUEO_LOGIN_MS : 0 });
          throw new ErrorPeticion(401, resultado.error || "El usuario o la contraseña no son válidos.");
        }
        fallosLogin.delete(usuario);
        sesion.sesion = { ...resultado.sesion, admin: esAdmin(resultado.sesion.registroId) };
        // El carrito de invitado se une al que la cuenta ya tenía (F3).
        sesion.carrito = fusionarCarritos(appServidor, almacen,
          carritoDeCuenta(resultado.sesion.registroId), sesion.carrito);
        // Token nuevo al iniciar sesión: una cookie anterior no sirve para la cuenta.
        const nuevo = randomBytes(32).toString("base64url");
        db.prepare("UPDATE sesiones SET token = ? WHERE token = ?").run(nuevo, sesion.token);
        sesion.token = nuevo;
        guardarSesion(sesion);
        return responder(respuesta, 200, estado(sesion), {
          "Set-Cookie": `${COOKIE}=${nuevo}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${DURACION_SESION_MS / 1000}`,
        });
      }
      if (ruta === "/api/logout") {
        // El carrito queda guardado en la cuenta; el invitado empieza vacío.
        sesion.sesion = null;
        sesion.carrito = [];
        guardarSesion(sesion);
        return responder(respuesta, 200, estado(sesion), cabeceras);
      }
      throw new ErrorPeticion(404, "Ruta no encontrada.");
    });
  }

  function estatico(respuesta: ServerResponse, ruta: string) {
    if (!dist) return responder(respuesta, 404, { error: "Ruta no encontrada." });
    const base = resolve(dist);
    let decodificada: string;
    try {
      decodificada = decodeURIComponent(ruta);
    } catch {
      return responder(respuesta, 400, { error: "Ruta no válida." });
    }
    let archivo = resolve(base, "." + normalize(decodificada).replace(/^([/\\])+/, sep));
    if (archivo !== base && !archivo.startsWith(base + sep)) {
      return responder(respuesta, 403, { error: "Ruta no permitida." });
    }
    if (!existsSync(archivo) || statSync(archivo).isDirectory()) archivo = join(base, "index.html");
    if (!existsSync(archivo)) return responder(respuesta, 404, { error: "La app no está compilada." });
    respuesta.writeHead(200, {
      "Content-Type": TIPOS[extname(archivo).toLowerCase()] ?? "application/octet-stream",
      "X-Content-Type-Options": "nosniff",
    });
    respuesta.end(readFileSync(archivo));
  }

  const servidor = createServer(async (peticion, respuesta) => {
    const ruta = new URL(peticion.url ?? "/", "http://localhost").pathname;
    try {
      if (ruta.startsWith("/api/")) return await api(peticion, respuesta, ruta);
      return estatico(respuesta, ruta);
    } catch (error) {
      const estadoHttp = error instanceof ErrorPeticion ? error.estado
        : error instanceof Error && error.name === "ErrorNegocio" ? 400 : 500;
      const mensaje = estadoHttp === 500 ? "Error interno del servidor."
        : (error as Error).message;
      if (estadoHttp === 500) console.error(error);
      if (!respuesta.headersSent) responder(respuesta, estadoHttp, { error: mensaje });
      else respuesta.end();
    }
  });
  servidor.on("close", () => db.close());
  return servidor;
}

/** Arranque desde la carpeta del proyecto: `node servidor/servidor.ts --puerto 4173`. */
export function arrancar(raiz: string, argumentos: string[]) {
  const indice = argumentos.indexOf("--puerto");
  const puerto = indice >= 0 ? Number(argumentos[indice + 1]) : Number(process.env.PORT ?? 4173);
  const app = JSON.parse(readFileSync(join(raiz, "src", "app.json"), "utf-8")) as AppDatos;
  const rutaDb = process.env.DARK_APP_DB || join(raiz, "datos", "app.db");
  const servidor = crearServidor({ app, rutaDb, dist: join(raiz, "dist") });
  servidor.listen(puerto, "127.0.0.1", () => {
    console.log(`Servidor de ${app.titulo} en http://127.0.0.1:${puerto}/`);
  });
  return servidor;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  arrancar(resolve(dirname(process.argv[1]), ".."), process.argv.slice(2));
}
