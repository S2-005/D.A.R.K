export type TipoCampo = "texto" | "area" | "numero" | "fecha" | "seleccion" | "referencia";
export type ValorCampo = string | number | null;

export interface CampoModelo {
  id: string;
  etiqueta: string;
  tipo: TipoCampo;
  obligatorio: boolean;
  opciones?: string[];
  min?: number;
  max?: number;
  modelo?: string;
  entero?: boolean;
  decimales?: number;
}

export interface RegistroInicial {
  origen: "plan";
  valores: Record<string, string | number>;
}

export interface ModeloDatos {
  id: string;
  titulo: string;
  campos: CampoModelo[];
  registros: RegistroInicial[];
}

export interface RegistroDatos {
  id: string;
  valores: Record<string, ValorCampo>;
}

export interface LineaCarrito {
  productoId: string;
  cantidad: number;
}

export interface CredencialLocal {
  hash: string;
  iteraciones: number;
  sal: string;
}

export type CredencialesLocales = Record<string, CredencialLocal>;
export type SemillasEliminadas = Record<string, Record<string, string>>;

export type AlmacenDatos = Record<string, RegistroDatos[]> & {
  "__dark_carrito__"?: LineaCarrito[];
  "__dark_credenciales__"?: CredencialesLocales;
  "__dark_semillas_eliminadas__"?: SemillasEliminadas;
};

export interface Calculo {
  operacion: "suma" | "conteo" | "promedio" | "minimo" | "maximo";
  modelo: string;
  campo?: string;
}

export interface PaletaVisual {
  fondo: string;
  texto: string;
  acento: string;
  linea: string;
  muted: string;
  negativo: string;
  acento_fg: string;
}

export interface DireccionVisual {
  densidad: "compacta" | "equilibrada" | "amplia";
  cabecera: "marca" | "centro" | "division";
  forma: "angular" | "suave";
  paleta: PaletaVisual;
}

export interface Chip { etiqueta: string; valor: string }
export interface Indicador {
  etiqueta: string;
  formato: "numero" | "moneda" | "porcentaje";
  moneda?: string;
  calculo: Calculo;
}
export interface ItemLista { titulo: string; detalle: string; nota: string }
export interface Columna { id: string; titulo: string; valor?: string }
export interface FilaTabla { [columna: string]: string }
export interface PuntoGrafico { etiqueta: string; valor: number }
export interface EventoAgenda { fecha: string; hora: string; titulo: string; detalle: string }
export interface TarjetaKanban { id: string; titulo: string; detalle: string; columna: string }

export interface Objeto3D {
  id: string;
  tipo: "cpu" | "gpu" | "ram";
  posicion: [number, number, number];
  escala: number;
  seleccionable: boolean;
}

export type Bloque =
  | { tipo: "estadisticas"; chips?: Chip[]; indicadores?: Indicador[]; origen?: "plan" }
  | {
      tipo: "lista"; items: ItemLista[]; vacio: string; modelo?: string;
      campo_titulo?: string; campo_detalle?: string; campo_nota?: string; origen?: "plan";
    }
  | { tipo: "formulario"; modelo: string; campos: string[]; boton_abrir: string }
  | { tipo: "texto"; texto: string; origen: "plan" }
  | {
      tipo: "tabla"; modelo?: string; columnas: Columna[]; filas?: FilaTabla[];
      datos?: RegistroDatos[]; vacio: string; origen?: "plan";
    }
  | {
      tipo: "grafico"; visualizacion: "barras" | "linea" | "anillo"; titulo: string;
      datos: PuntoGrafico[]; modelo?: string; eje_x?: string; agrupacion?: "dia" | "mes" | "anio";
      acumulado?: boolean; calculo?: Calculo; origen?: "plan";
    }
  | {
      tipo: "progreso"; etiqueta: string; unidad: string; modelo?: string;
      valor?: number; total?: number; calculo?: Calculo; total_calculo?: Calculo; origen?: "plan";
    }
  | {
      tipo: "agenda"; eventos: EventoAgenda[]; vacio: string; modelo?: string;
      campo_titulo?: string; campo_fecha?: string; campo_hora?: string;
      campo_detalle?: string; origen?: "plan";
    }
  | {
      tipo: "kanban"; columnas: Columna[]; tarjetas: TarjetaKanban[]; modelo?: string;
      campo_titulo?: string; campo_columna?: string; campo_detalle?: string; origen?: "plan";
    }
  | { tipo: "panel3d"; objeto: string; accion: string; origen?: "plan" };

export interface Seccion { id: string; titulo: string; bloques: Bloque[] }

export interface AccionApp {
  id: string;
  tipo: "crud" | "busqueda" | "carrito" | "checkout" | "acceso-local" | "mensajes_locales" | "enlace";
  pantalla: string;
  modelo?: string;
  carrito?: string;
  modelo_lineas?: string;
  campo_titulo?: string;
  campo_detalle?: string;
  campo_precio?: string;
  campo_stock?: string;
  campo_total?: string;
  campo_fecha?: string;
  campos_linea?: {
    producto?: string;
    pedido?: string;
    cantidad?: string;
    precio?: string;
    subtotal?: string;
  };
  campo_usuario?: string;
  campos?: string[];
  permitir_editar?: boolean;
  permitir_eliminar?: boolean;
  solo_admin?: boolean;
  estados?: boolean;
  campo_estado?: string;
  campo_cliente?: string;
  boton_abrir?: string;
  aviso?: string;
  texto?: string;
  url?: string;
  origen?: "plan";
}

export interface SesionLocal {
  admin?: boolean;
  usuario: string;
  registroId: string;
  accionId: string;
  modeloId: string;
}

/** Servidor local opcional: con él, los datos viven en SQLite y no en el navegador. */
export interface ServidorApp {
  activo: boolean;
  /** «primer_usuario»: la primera cuenta que se registra administra la app. */
  admin?: "primer_usuario";
}

/** Estados de un pedido con `estados`: los gestiona el kit, no el modelo. */
export const ESTADOS_PEDIDO = ["Pendiente de pago", "Pagado", "Enviado", "Cancelado"] as const;

/** Quién hace la operación. Solo cuenta con servidor: en el navegador no hay cuentas reales. */
export interface ContextoOperacion {
  usuario?: string;
  admin?: boolean;
}

export interface AppDatos {
  servidor?: ServidorApp;
  titulo: string;
  descripcion: string;
  idioma: string;
  personalidad: string;
  navegacion: "lateral" | "superior";
  fondo3d: boolean;
  objetos3d: Objeto3D[];
  persistencia: boolean;
  clave_almacenamiento: string;
  direccion_visual: DireccionVisual;
  modelos: ModeloDatos[];
  secciones: Seccion[];
  acciones?: AccionApp[];
}

export interface EstadoCarga {
  datos: AlmacenDatos;
  error: string;
}

type AlmacenNavegador = Pick<Storage, "getItem" | "setItem">;

const CLAVE_CARRITO = "__dark_carrito__";
const CLAVE_CREDENCIALES = "__dark_credenciales__";
const CLAVE_SESION = "__dark_sesion__";
const CLAVE_SEMILLAS = "__dark_semillas__";
const CLAVE_SEMILLAS_ELIMINADAS = "__dark_semillas_eliminadas__";
const ITERACIONES_PBKDF2 = 100_000;
let sesionLocal: SesionLocal | null = null;

class ErrorNegocio extends Error {
  constructor(mensaje: string) {
    super(mensaje);
    this.name = "ErrorNegocio";
  }
}

function mensajeError(error: unknown, alternativa: string): string {
  return error instanceof ErrorNegocio ? error.message : alternativa;
}

export function esquemaSegunFondo(fondo: string): "light" | "dark" {
  const canales = [1, 3, 5].map((inicio) => {
    const valor = parseInt(fondo.slice(inicio, inicio + 2), 16) / 255;
    return valor <= 0.03928 ? valor / 12.92 : ((valor + 0.055) / 1.055) ** 2.4;
  });
  const luminancia = 0.2126 * canales[0] + 0.7152 * canales[1] + 0.0722 * canales[2];
  return luminancia > 0.4 ? "light" : "dark";
}

export function fechaValida(valor: unknown): valor is string {
  if (typeof valor !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(valor)) return false;
  const [anio, mes, dia] = valor.split("-").map(Number);
  if (anio < 1 || mes < 1 || mes > 12) return false;
  const dias = [31, anio % 4 === 0 && (anio % 100 !== 0 || anio % 400 === 0) ? 29 : 28,
    31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return dia >= 1 && dia <= dias[mes - 1];
}

function esObjeto(valor: unknown): valor is Record<string, unknown> {
  return !!valor && typeof valor === "object" && !Array.isArray(valor);
}

function esVacio(valor: unknown): boolean {
  return valor === null || valor === undefined || (typeof valor === "string" && !valor.trim());
}

function convertirValor(campo: CampoModelo, valor: unknown): { ok: boolean; valor: ValorCampo } {
  if (esVacio(valor)) return { ok: !campo.obligatorio, valor: null };
  if (campo.tipo === "numero") {
    if (typeof valor === "boolean" || (typeof valor !== "number" && typeof valor !== "string")) {
      return { ok: false, valor: null };
    }
    const numero = Number(valor);
    if (!Number.isFinite(numero) || (campo.min !== undefined && numero < campo.min)
        || (campo.max !== undefined && numero > campo.max)) return { ok: false, valor: null };
    return { ok: true, valor: numero };
  }
  if (typeof valor !== "string") return { ok: false, valor: null };
  if (campo.tipo === "fecha" && !fechaValida(valor)) return { ok: false, valor: null };
  if (campo.tipo === "seleccion" && !campo.opciones?.includes(valor)) return { ok: false, valor: null };
  if (valor.length > 160) return { ok: false, valor: null };
  return { ok: true, valor: campo.tipo === "texto" || campo.tipo === "area" ? valor.trim() : valor };
}

function contarDecimales(numero: number): number {
  const texto = numero.toString().toLowerCase();
  if (!texto.includes("e")) return texto.split(".")[1]?.length ?? 0;
  const [coeficiente, exponente] = texto.split("e");
  const decimales = coeficiente.split(".")[1]?.length ?? 0;
  return Math.max(0, decimales - Number(exponente));
}

function errorConversion(campo: CampoModelo): string {
  if (campo.tipo === "numero") return `${campo.etiqueta} debe ser un número finito dentro de sus límites.`;
  if (campo.tipo === "fecha") return `${campo.etiqueta} debe ser una fecha real.`;
  if (campo.tipo === "seleccion") return `${campo.etiqueta} debe usar una opción declarada.`;
  if (campo.tipo === "referencia") return `${campo.etiqueta} debe contener una referencia válida.`;
  return `${campo.etiqueta} es obligatorio y debe tener texto válido.`;
}

export function validarValores(
  modelo: ModeloDatos,
  valores: Record<string, unknown>,
  datos?: AlmacenDatos,
): string | null {
  if (!esObjeto(valores)) return "Los valores del formulario no son válidos.";
  const ids = new Set(modelo.campos.map((campo) => campo.id));
  for (const id of Object.keys(valores)) {
    if (!ids.has(id)) return `El campo «${id}» no pertenece al modelo.`;
  }
  const normales = new Map<string, ValorCampo>();
  for (const campo of modelo.campos) {
    if (!Object.hasOwn(valores, campo.id)) {
      if (campo.obligatorio) return `${campo.etiqueta} es obligatorio.`;
      continue;
    }
    if (esVacio(valores[campo.id]) && campo.obligatorio) return `${campo.etiqueta} es obligatorio.`;
    const conversion = convertirValor(campo, valores[campo.id]);
    if (!conversion.ok) return errorConversion(campo);
    normales.set(campo.id, conversion.valor);
  }
  for (const campo of modelo.campos) {
    const valor = normales.get(campo.id);
    if (campo.entero === true && typeof valor === "number" && !Number.isInteger(valor)) {
      return `${campo.etiqueta} debe ser un número entero.`;
    }
  }
  for (const campo of modelo.campos) {
    const valor = normales.get(campo.id);
    if (campo.decimales !== undefined && typeof valor === "number") {
      if (!Number.isSafeInteger(campo.decimales) || campo.decimales < 0) {
        return `${campo.etiqueta} tiene una precisión decimal no válida.`;
      }
      if (contarDecimales(valor) > campo.decimales) {
        return `${campo.etiqueta} admite como máximo ${campo.decimales} decimales.`;
      }
    }
  }
  for (const campo of modelo.campos) {
    if (campo.tipo !== "referencia") continue;
    const valor = normales.get(campo.id);
    if (valor === null || valor === undefined) continue;
    if (!campo.modelo) return `${campo.etiqueta} debe declarar un modelo de referencia.`;
    if (datos === undefined) continue;
    const registros = datos[campo.modelo];
    if (!Array.isArray(registros) || typeof valor !== "string"
        || !registros.some((registro) => registro.id === valor)) {
      return `${campo.etiqueta} debe referenciar un registro existente de «${campo.modelo}».`;
    }
  }
  return null;
}

function normalizarRegistro(
  modelo: ModeloDatos,
  id: string,
  valores: Record<string, unknown>,
): RegistroDatos {
  const normales: Record<string, ValorCampo> = {};
  for (const campo of modelo.campos) {
    normales[campo.id] = Object.hasOwn(valores, campo.id)
      ? convertirValor(campo, valores[campo.id]).valor : null;
  }
  return { id, valores: normales };
}

function registroDesdeValores(
  modelo: ModeloDatos,
  id: string,
  valores: Record<string, unknown>,
  datos?: AlmacenDatos,
): RegistroDatos | null {
  if (validarValores(modelo, valores, datos)) return null;
  return normalizarRegistro(modelo, id, valores);
}

function nuevoId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  return `registro-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function almacenDisponible(indicado?: AlmacenNavegador): AlmacenNavegador | null {
  if (indicado) return indicado;
  try {
    return globalThis.localStorage;
  } catch {
    return null;
  }
}

function firmaSemillas(modelo: ModeloDatos): string {
  return JSON.stringify(modelo.registros);
}

function firmaSemilla(modelo: ModeloDatos, indice: number): string {
  return JSON.stringify(modelo.registros[indice].valores);
}

function copiarSemillasEliminadas(valor: unknown): SemillasEliminadas | null {
  if (!esObjeto(valor)) return null;
  const modelos: SemillasEliminadas = {};
  for (const [modeloId, firmas] of Object.entries(valor)) {
    if (!esObjeto(firmas)) return null;
    const copia: Record<string, string> = {};
    for (const [semillaId, firma] of Object.entries(firmas)) {
      if (typeof firma !== "string") return null;
      copia[semillaId] = firma;
    }
    modelos[modeloId] = copia;
  }
  return modelos;
}

function codificarBase64(bytes: Uint8Array): string {
  let binario = "";
  for (const byte of bytes) binario += String.fromCharCode(byte);
  return btoa(binario);
}

function decodificarBase64(valor: string): Uint8Array | null {
  try {
    return Uint8Array.from(atob(valor), (caracter) => caracter.charCodeAt(0));
  } catch {
    return null;
  }
}

function base64Valida(valor: unknown, longitud: number): valor is string {
  if (typeof valor !== "string" || !/^[A-Za-z0-9+/]+={0,2}$/.test(valor)) return false;
  const bytes = decodificarBase64(valor);
  return bytes?.length === longitud && codificarBase64(bytes) === valor;
}

function copiarCarrito(valor: unknown): LineaCarrito[] | null {
  if (!Array.isArray(valor)) return null;
  const lineas: LineaCarrito[] = [];
  const productos = new Set<string>();
  for (const linea of valor) {
    if (!esObjeto(linea) || typeof linea.productoId !== "string" || !linea.productoId.trim()
        || !Number.isSafeInteger(linea.cantidad) || (linea.cantidad as number) <= 0
        || productos.has(linea.productoId)) return null;
    productos.add(linea.productoId);
    lineas.push({ productoId: linea.productoId, cantidad: linea.cantidad as number });
  }
  return lineas;
}

function copiarCredenciales(valor: unknown): CredencialesLocales | null {
  if (!esObjeto(valor)) return null;
  const entradas: [string, CredencialLocal][] = [];
  for (const [clave, credencial] of Object.entries(valor)) {
    if (!clave || !esObjeto(credencial) || !base64Valida(credencial.hash, 32)
        || !base64Valida(credencial.sal, 16) || !Number.isSafeInteger(credencial.iteraciones)
        || (credencial.iteraciones as number) < ITERACIONES_PBKDF2) return null;
    entradas.push([clave, {
      hash: credencial.hash,
      iteraciones: credencial.iteraciones as number,
      sal: credencial.sal,
    }]);
  }
  return Object.fromEntries(entradas);
}

export function cargarAlmacen(app: AppDatos, indicado?: AlmacenNavegador): EstadoCarga {
  const inicial: AlmacenDatos = {};
  for (const modelo of app.modelos) {
    inicial[modelo.id] = modelo.registros.flatMap((registro, indice) => {
      const normal = registroDesdeValores(modelo, `inicial-${modelo.id}-${indice + 1}`, registro.valores);
      return normal ? [normal] : [];
    });
  }
  if (!app.persistencia) return { datos: inicial, error: "" };
  const almacen = almacenDisponible(indicado);
  if (!almacen) return { datos: inicial, error: "El navegador no permite guardar los datos." };
  let crudo: string | null;
  try {
    crudo = almacen.getItem(app.clave_almacenamiento);
  } catch {
    return { datos: inicial, error: "No se pudieron leer los datos guardados." };
  }
  if (!crudo) return { datos: inicial, error: "" };
  let guardado: unknown;
  try {
    guardado = JSON.parse(crudo);
  } catch {
    return { datos: inicial, error: "Los datos guardados están dañados; empecé con los registros del plan." };
  }
  if (!guardado || typeof guardado !== "object" || Array.isArray(guardado)) {
    return { datos: inicial, error: "Los datos guardados tienen un formato incompatible." };
  }
  const contenido = guardado as Record<string, unknown>;
  const carritoGuardado = contenido[CLAVE_CARRITO];
  const credencialesGuardadas = contenido[CLAVE_CREDENCIALES];
  const eliminadasGuardadas = contenido[CLAVE_SEMILLAS_ELIMINADAS];
  const carrito = carritoGuardado === undefined ? undefined : copiarCarrito(carritoGuardado);
  const credenciales = credencialesGuardadas === undefined ? undefined : copiarCredenciales(credencialesGuardadas);
  const semillasEliminadas = eliminadasGuardadas === undefined
    ? undefined : copiarSemillasEliminadas(eliminadasGuardadas);
  if ((carritoGuardado !== undefined && carrito === null)
      || (credencialesGuardadas !== undefined && credenciales === null)
      || (eliminadasGuardadas !== undefined && semillasEliminadas === null)) {
    return { datos: inicial, error: "Los datos guardados están dañados; empecé con los registros del plan." };
  }
  const datos: AlmacenDatos = {};
  const metadatos = contenido[CLAVE_SEMILLAS];
  const firmas = metadatos && typeof metadatos === "object" && !Array.isArray(metadatos)
    ? metadatos as Record<string, unknown> : {};
  let incompatibles = 0;
  for (const modelo of app.modelos) {
    const eliminadasModelo = semillasEliminadas?.[modelo.id] ?? {};
    const firmasPorSemilla = new Map(modelo.registros.map((_registro, indice) => [
      `inicial-${modelo.id}-${indice + 1}`, firmaSemilla(modelo, indice),
    ]));
    const inicialVigente = inicial[modelo.id].filter((semilla) =>
      eliminadasModelo[semilla.id] !== firmasPorSemilla.get(semilla.id));
    const lista = (guardado as Record<string, unknown>)[modelo.id];
    if (!Array.isArray(lista)) {
      datos[modelo.id] = inicialVigente;
      continue;
    }
    const conservarSemillas = firmas[modelo.id] === firmaSemillas(modelo);
    const prefijoSemilla = `inicial-${modelo.id}-`;
    const ids = new Set<string>();
    const semillasGuardadas = new Map<string, RegistroDatos>();
    const usuarios: RegistroDatos[] = [];
    for (const crudoRegistro of lista) {
      if (!crudoRegistro || typeof crudoRegistro !== "object" || Array.isArray(crudoRegistro)) {
        incompatibles++;
        continue;
      }
      const registro = crudoRegistro as { id?: unknown; valores?: unknown };
      if (typeof registro.id !== "string" || !registro.id || ids.has(registro.id)
          || !registro.valores || typeof registro.valores !== "object" || Array.isArray(registro.valores)) {
        incompatibles++;
        continue;
      }
      const esSemilla = registro.id.startsWith(prefijoSemilla);
      if (esSemilla && !conservarSemillas) continue;
      const normal = registroDesdeValores(modelo, registro.id, registro.valores as Record<string, unknown>);
      if (!normal) {
        incompatibles++;
        continue;
      }
      ids.add(normal.id);
      if (esSemilla) semillasGuardadas.set(normal.id, normal);
      else usuarios.push(normal);
    }
    datos[modelo.id] = [
      ...inicialVigente.map((semilla) => semillasGuardadas.get(semilla.id) ?? semilla),
      ...usuarios,
    ];
  }
  if (semillasEliminadas !== undefined && semillasEliminadas !== null) {
    datos[CLAVE_SEMILLAS_ELIMINADAS] = semillasEliminadas;
  }
  if (carrito !== undefined && carrito !== null) {
    const productos = new Set((app.acciones ?? [])
      .filter((accion) => accion.tipo === "carrito")
      .flatMap((accion) => datos[accion.modelo ?? ""] ?? [])
      .map((registro) => registro.id));
    const lineasValidas = carrito.filter((linea) => productos.has(linea.productoId));
    if (lineasValidas.length !== carrito.length) incompatibles++;
    datos[CLAVE_CARRITO] = lineasValidas;
  }
  if (credenciales !== undefined && credenciales !== null) datos[CLAVE_CREDENCIALES] = credenciales;
  let huboReferenciasRotas = true;
  while (huboReferenciasRotas) {
    huboReferenciasRotas = false;
    for (const modelo of app.modelos) {
      const validos = datos[modelo.id].filter((registro) => {
        if (validarValores(modelo, registro.valores, datos) === null) return true;
        incompatibles++;
        huboReferenciasRotas = true;
        return false;
      });
      datos[modelo.id] = validos;
    }
  }
  return { datos, error: incompatibles ? "Se ignoraron registros guardados incompatibles." : "" };
}

export function guardarAlmacen(app: AppDatos, datos: AlmacenDatos, indicado?: AlmacenNavegador): string {
  if (!app.persistencia) return "La app no tiene la persistencia activada.";
  const almacen = almacenDisponible(indicado);
  if (!almacen) return "El navegador no permite guardar los datos.";
  try {
    const carrito = datos[CLAVE_CARRITO];
    const credenciales = datos[CLAVE_CREDENCIALES];
    const eliminadas = datos[CLAVE_SEMILLAS_ELIMINADAS];
    const carritoCopia = carrito === undefined ? undefined : copiarCarrito(carrito);
    const credencialesCopia = credenciales === undefined ? undefined : copiarCredenciales(credenciales);
    const eliminadasCopia = eliminadas === undefined ? undefined : copiarSemillasEliminadas(eliminadas);
    if ((carrito !== undefined && carritoCopia === null)
        || (credenciales !== undefined && credencialesCopia === null)
        || (eliminadas !== undefined && eliminadasCopia === null)) {
      return "Los metadatos reservados que se quieren guardar no son válidos.";
    }
    const firmas = Object.fromEntries(app.modelos.map((modelo) => [modelo.id, firmaSemillas(modelo)]));
    const reservadas = new Set([
      CLAVE_CARRITO, CLAVE_CREDENCIALES, CLAVE_SESION, CLAVE_SEMILLAS, CLAVE_SEMILLAS_ELIMINADAS,
    ]);
    const contenido: Record<string, unknown> = Object.fromEntries(
      Object.entries(datos).filter(([clave]) => !reservadas.has(clave)),
    );
    if (carritoCopia !== undefined) contenido[CLAVE_CARRITO] = carritoCopia;
    if (credencialesCopia !== undefined) contenido[CLAVE_CREDENCIALES] = credencialesCopia;
    if (eliminadasCopia !== undefined) contenido[CLAVE_SEMILLAS_ELIMINADAS] = eliminadasCopia;
    contenido[CLAVE_SEMILLAS] = firmas;
    almacen.setItem(app.clave_almacenamiento, JSON.stringify(contenido));
    return "";
  } catch {
    return "No se pudieron guardar los datos en este navegador.";
  }
}

export function agregarRegistro(
  datos: AlmacenDatos,
  modelo: ModeloDatos,
  valores: Record<string, unknown>,
): RegistroDatos[] {
  const error = validarValores(modelo, valores, datos);
  if (error) throw new ErrorNegocio(error);
  const registro = normalizarRegistro(modelo, nuevoId(), valores);
  return [registro, ...(datos[modelo.id] ?? [])];
}

export function editarRegistro(
  datos: AlmacenDatos,
  modelo: ModeloDatos,
  registroId: string,
  valores: Record<string, unknown>,
): RegistroDatos[] {
  const registro = (datos[modelo.id] ?? []).find((candidato) => candidato.id === registroId);
  if (!registro) throw new ErrorNegocio("No se encontró el registro que se quiere editar.");
  if (!esObjeto(valores)) throw new ErrorNegocio("Los valores del formulario no son válidos.");
  const completos = { ...registro.valores, ...valores };
  const error = validarValores(modelo, completos, datos);
  if (error) throw new ErrorNegocio(error);
  const editado = { ...registro, valores: normalizarRegistro(modelo, registro.id, completos).valores };
  return (datos[modelo.id] ?? []).map((candidato) => candidato.id === registroId ? editado : candidato);
}

export function editarRegistroConCredenciales(
  app: AppDatos,
  datos: AlmacenDatos,
  modelo: ModeloDatos,
  registroId: string,
  valores: Record<string, unknown>,
): AlmacenDatos {
  if (!app.modelos.some((declarado) => declarado.id === modelo.id)) {
    throw new ErrorNegocio(`El modelo «${modelo.id}» no pertenece a la app.`);
  }
  const original = listaModelo(datos, modelo.id).find((registro) => registro.id === registroId);
  if (!original) throw new ErrorNegocio("No se encontró el registro que se quiere editar.");
  const editados = editarRegistro(datos, modelo, registroId, valores);
  const editado = editados.find((registro) => registro.id === registroId)!;
  const acciones = (app.acciones ?? []).filter((accion) =>
    accion.tipo === "acceso-local" && accion.modelo === modelo.id);
  if (!acciones.length) return { ...datos, [modelo.id]: editados };
  const credenciales: CredencialesLocales = datos[CLAVE_CREDENCIALES] === undefined
    ? {} : credencialesLocales(datos);
  let conservarCredenciales = datos[CLAVE_CREDENCIALES] !== undefined;
  for (const accion of acciones) {
    const campo = campoUsuario(accion, modelo);
    const anterior = usuarioDeRegistro(original, campo.id);
    const actual = usuarioDeRegistro(editado, campo.id);
    if (actual !== null && editados.some((registro) => registro.id !== registroId
      && normalizarTexto(usuarioDeRegistro(registro, campo.id) ?? "") === normalizarTexto(actual))) {
      throw new ErrorNegocio("Ya existe un usuario con ese identificador.");
    }
    const claveAnterior = anterior === null ? null : claveCredencial(accion, modelo, anterior);
    const claveActual = actual === null ? null : claveCredencial(accion, modelo, actual);
    const credencial = claveAnterior === null ? undefined : credenciales[claveAnterior];
    if (claveAnterior !== null && claveAnterior !== claveActual) {
      delete credenciales[claveAnterior];
      conservarCredenciales = true;
    }
    if (actual !== null && credencial !== undefined) {
      credenciales[claveActual!] = credencial;
      conservarCredenciales = true;
    }
  }
  const siguiente: AlmacenDatos = { ...datos, [modelo.id]: editados };
  if (conservarCredenciales) siguiente[CLAVE_CREDENCIALES] = credenciales;
  return siguiente;
}

export function eliminarRegistro(
  app: AppDatos,
  datos: AlmacenDatos,
  modeloId: string,
  registroId: string,
): AlmacenDatos {
  const modelo = app.modelos.find((candidato) => candidato.id === modeloId);
  if (!modelo) throw new ErrorNegocio(`El modelo «${modeloId}» no existe.`);
  if (!listaModelo(datos, modeloId).some((registro) => registro.id === registroId)) {
    throw new ErrorNegocio("No se encontró el registro que se quiere eliminar.");
  }
  for (const dependiente of app.modelos) {
    for (const campo of dependiente.campos) {
      if (campo.tipo !== "referencia" || campo.modelo !== modeloId) continue;
      if ((datos[dependiente.id] ?? []).some((registro) => registro.valores[campo.id] === registroId)) {
        throw new ErrorNegocio(
          `No se puede eliminar: el registro es usado por la referencia «${campo.id}» `
          + `del modelo «${dependiente.id}».`,
        );
      }
    }
  }
  let siguiente: AlmacenDatos = {
    ...datos,
    [modeloId]: (datos[modeloId] ?? []).filter((registro) => registro.id !== registroId),
  };
  const indiceSemilla = modelo.registros.findIndex((_registro, indice) =>
    `inicial-${modeloId}-${indice + 1}` === registroId);
  if (indiceSemilla >= 0) {
    const eliminadas = { ...(datos[CLAVE_SEMILLAS_ELIMINADAS] ?? {}) };
    eliminadas[modeloId] = {
      ...(eliminadas[modeloId] ?? {}),
      [registroId]: firmaSemilla(modelo, indiceSemilla),
    };
    siguiente[CLAVE_SEMILLAS_ELIMINADAS] = eliminadas;
  }
  if (datos[CLAVE_CARRITO] !== undefined) {
    siguiente[CLAVE_CARRITO] = carritoActual(datos).filter((linea) => linea.productoId !== registroId);
  }
  if (datos[CLAVE_CREDENCIALES] !== undefined) {
    const credenciales = credencialesLocales(datos);
    for (const accion of app.acciones ?? []) {
      if (accion.tipo !== "acceso-local" || accion.modelo !== modeloId) continue;
      const campo = modelo.campos.find((candidato) => candidato.id === accion.campo_usuario);
      const usuario = campo ? usuarioDeRegistro(
        listaModelo(datos, modeloId).find((registro) => registro.id === registroId)!, campo.id,
      ) : null;
      if (usuario !== null) delete credenciales[claveCredencial(accion, modelo, usuario)];
    }
    siguiente[CLAVE_CREDENCIALES] = credenciales;
  }
  return siguiente;
}

function normalizarTexto(valor: string): string {
  return valor.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

export function filtrarRegistros(
  datos: AlmacenDatos,
  modelo: ModeloDatos,
  consulta: string,
  campos: string[],
): RegistroDatos[] {
  const registros = datos[modelo.id] ?? [];
  const busqueda = normalizarTexto(consulta.trim());
  if (!busqueda) return registros;
  return registros.filter((registro) => campos.some((campo) => {
    const valor = registro.valores[campo];
    return valor !== null && valor !== undefined && normalizarTexto(String(valor)).includes(busqueda);
  }));
}

/**
 * Una modificación del almacén expresada como intención, no como el almacén resultante.
 *
 * El navegador sin servidor la aplica en local; con servidor la envía y el servidor
 * la aplica con esta misma función sobre sus datos: un cliente no puede sobrescribir
 * el almacén ni saltarse las reglas (permisos de la acción, stock, validación).
 */
export type Operacion =
  | { tipo: "agregar"; modelo: string; valores: Record<string, unknown>; accion?: string }
  | { tipo: "editar"; accion: string; registro: string; valores: Record<string, unknown> }
  | { tipo: "eliminar"; accion: string; registro: string }
  | { tipo: "mover"; modelo: string; registro: string; valor: string }
  | { tipo: "carrito-agregar"; accion: string; producto: string; cantidad: number }
  | { tipo: "carrito-cambiar"; accion: string; producto: string; cantidad: number }
  | { tipo: "carrito-quitar"; accion: string; producto: string }
  | { tipo: "checkout"; accion: string }
  | { tipo: "pedido-estado"; accion: string; pedido: string; estado: string }
  | { tipo: "mensaje"; accion: string; valores: Record<string, unknown> };

/** Los modelos gestionados por un crud solo para la cuenta administradora. */
function exigeAdmin(app: AppDatos, modeloId: string | undefined, crud?: AccionApp): boolean {
  if (!app.servidor?.activo) return false;
  if (crud) return Boolean(crud.solo_admin);
  return (app.acciones ?? []).some((accion) =>
    accion.tipo === "crud" && accion.solo_admin && accion.modelo === modeloId);
}

function comprobarAdmin(contexto: ContextoOperacion): void {
  if (!contexto.admin) throw new ErrorNegocio("Solo la cuenta administradora puede hacerlo.");
}

/** Cambia el estado de un pedido; cancelarlo devuelve las existencias de sus líneas. */
function cambiarEstadoPedido(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  pedidoId: string,
  estado: string,
): AlmacenDatos {
  if (!accion.estados || !accion.campo_estado) throw new ErrorNegocio("Este checkout no gestiona estados.");
  if (!(ESTADOS_PEDIDO as readonly string[]).includes(estado)) throw new ErrorNegocio("El estado no es válido.");
  const modeloPedido = modeloDeAccion(app, accion, "checkout");
  const pedido = listaModelo(datos, modeloPedido.id).find((registro) => registro.id === pedidoId);
  if (!pedido) throw new ErrorNegocio("No se encontró el pedido.");
  const actual = pedido.valores[accion.campo_estado];
  if (actual === estado) return datos;
  if (actual === "Cancelado") throw new ErrorNegocio("Un pedido cancelado no cambia de estado.");
  let siguiente: AlmacenDatos = {
    ...datos,
    [modeloPedido.id]: listaModelo(datos, modeloPedido.id).map((registro) => registro.id === pedidoId
      ? { ...registro, valores: { ...registro.valores, [accion.campo_estado!]: estado } } : registro),
  };
  const carrito = app.acciones?.find((declarada) => declarada.id === accion.carrito && declarada.tipo === "carrito");
  const lineas = accion.modelo_lineas && accion.campos_linea;
  if (estado === "Cancelado" && carrito?.campo_stock && lineas) {
    const { producto, pedido: campoPedido, cantidad } = accion.campos_linea!;
    const devueltas = new Map<string, number>();
    for (const linea of listaModelo(datos, accion.modelo_lineas!)) {
      if (linea.valores[campoPedido!] !== pedidoId) continue;
      const productoId = String(linea.valores[producto!]);
      devueltas.set(productoId, (devueltas.get(productoId) ?? 0) + (numeroReal(linea.valores[cantidad!]) ?? 0));
    }
    siguiente = {
      ...siguiente,
      [carrito.modelo!]: listaModelo(siguiente, carrito.modelo!).map((registro) => {
        const cantidadDevuelta = devueltas.get(registro.id);
        if (!cantidadDevuelta) return registro;
        const stock = numeroReal(registro.valores[carrito.campo_stock!]) ?? 0;
        return { ...registro, valores: { ...registro.valores, [carrito.campo_stock!]: stock + cantidadDevuelta } };
      }),
    };
  }
  return siguiente;
}

/**
 * Lo que una sesión puede ver: nunca las credenciales y, en un checkout con estados,
 * solo sus pedidos (la cuenta administradora los ve todos).
 */
export function vistaParaSesion(app: AppDatos, datos: AlmacenDatos, contexto: ContextoOperacion): AlmacenDatos {
  const visible = vistaPublica(datos);
  if (contexto.admin) return visible;
  for (const accion of app.acciones ?? []) {
    if (accion.tipo !== "checkout" || !accion.estados || !accion.campo_cliente || !accion.modelo) continue;
    const propios = (visible[accion.modelo] ?? []).filter((pedido) =>
      contexto.usuario !== undefined && pedido.valores[accion.campo_cliente!] === contexto.usuario);
    const ids = new Set(propios.map((pedido) => pedido.id));
    visible[accion.modelo] = propios;
    if (accion.modelo_lineas && accion.campos_linea?.pedido) {
      visible[accion.modelo_lineas] = (visible[accion.modelo_lineas] ?? []).filter((linea) =>
        ids.has(String(linea.valores[accion.campos_linea!.pedido!])));
    }
  }
  return visible;
}

function accionDeclarada(app: AppDatos, id: unknown, tipo: AccionApp["tipo"]): AccionApp {
  const accion = app.acciones?.find((declarada) => declarada.id === id && declarada.tipo === tipo);
  if (!accion) throw new ErrorNegocio("La acción indicada no está declarada en la app.");
  return accion;
}

function modeloDeclarado(app: AppDatos, id: unknown): ModeloDatos {
  const modelo = app.modelos.find((candidato) => candidato.id === id);
  if (!modelo) throw new ErrorNegocio("El modelo indicado no existe.");
  return modelo;
}

function bloquesDeTipo<T extends Bloque["tipo"]>(app: AppDatos, tipo: T): Extract<Bloque, { tipo: T }>[] {
  return app.secciones.flatMap((seccion) => seccion.bloques)
    .filter((bloque): bloque is Extract<Bloque, { tipo: T }> => bloque.tipo === tipo);
}

/** Aplica una operación permitida por la app; lanza un error legible si no lo es. */
export function aplicarOperacion(
  app: AppDatos,
  datos: AlmacenDatos,
  operacion: Operacion,
  ahora: Date = new Date(),
  contexto: ContextoOperacion = {},
): AlmacenDatos {
  if (!esObjeto(operacion)) throw new ErrorNegocio("La operación no es válida.");
  switch (operacion.tipo) {
    case "agregar": {
      const modelo = modeloDeclarado(app, operacion.modelo);
      const crud = operacion.accion === undefined ? undefined
        : accionDeclarada(app, operacion.accion, "crud");
      if (crud ? crud.modelo !== modelo.id
        : !bloquesDeTipo(app, "formulario").some((bloque) => bloque.modelo === modelo.id)) {
        throw new ErrorNegocio("Esta app no permite crear registros de ese modelo.");
      }
      if (exigeAdmin(app, modelo.id, crud)) comprobarAdmin(contexto);
      const valores = crud ? valoresSeleccionados(crud, modelo, operacion.valores) : operacion.valores;
      return { ...datos, [modelo.id]: agregarRegistro(datos, modelo, valores) };
    }
    case "editar": {
      const crud = accionDeclarada(app, operacion.accion, "crud");
      if (!crud.permitir_editar) throw new ErrorNegocio("Esta acción no permite editar.");
      if (exigeAdmin(app, crud.modelo, crud)) comprobarAdmin(contexto);
      const modelo = modeloDeclarado(app, crud.modelo);
      return editarRegistroConCredenciales(app, datos, modelo, operacion.registro,
        valoresSeleccionados(crud, modelo, operacion.valores));
    }
    case "eliminar": {
      const crud = accionDeclarada(app, operacion.accion, "crud");
      if (!crud.permitir_eliminar) throw new ErrorNegocio("Esta acción no permite eliminar.");
      if (exigeAdmin(app, crud.modelo, crud)) comprobarAdmin(contexto);
      return eliminarRegistro(app, datos, crud.modelo ?? "", operacion.registro);
    }
    case "mover": {
      const modelo = modeloDeclarado(app, operacion.modelo);
      const tablero = bloquesDeTipo(app, "kanban").find((bloque) => bloque.modelo === modelo.id);
      if (!tablero?.campo_columna) throw new ErrorNegocio("Esta app no tiene un tablero de ese modelo.");
      if (exigeAdmin(app, modelo.id)) comprobarAdmin(contexto);
      const registro = listaModelo(datos, modelo.id).find((candidato) => candidato.id === operacion.registro);
      if (!registro) throw new ErrorNegocio("No se encontró el registro que se quiere mover.");
      const error = validarValores(modelo, { ...registro.valores, [tablero.campo_columna]: operacion.valor }, datos);
      if (error) throw new ErrorNegocio(error);
      return moverRegistro(datos, modelo.id, registro.id, tablero.campo_columna, operacion.valor);
    }
    case "carrito-agregar":
      return agregarAlCarrito(app, datos, accionDeclarada(app, operacion.accion, "carrito"),
        operacion.producto, operacion.cantidad);
    case "carrito-cambiar":
      return cambiarCantidadCarrito(app, datos, accionDeclarada(app, operacion.accion, "carrito"),
        operacion.producto, operacion.cantidad);
    case "carrito-quitar":
      return quitarDelCarrito(app, datos, accionDeclarada(app, operacion.accion, "carrito"),
        operacion.producto);
    case "checkout": {
      const accion = accionDeclarada(app, operacion.accion, "checkout");
      const extra: Record<string, unknown> = {};
      if (accion.estados && app.servidor?.activo) {
        if (!contexto.usuario) throw new ErrorNegocio("Inicia sesión para confirmar el pedido.");
        if (accion.campo_estado) extra[accion.campo_estado] = ESTADOS_PEDIDO[0];
        if (accion.campo_cliente) extra[accion.campo_cliente] = contexto.usuario;
      }
      const resultado = checkoutAtomico(app, datos, accion, ahora, extra);
      if (resultado.error) throw new ErrorNegocio(resultado.error);
      return resultado.datos;
    }
    case "pedido-estado":
      comprobarAdmin(contexto);
      return cambiarEstadoPedido(app, datos, accionDeclarada(app, operacion.accion, "checkout"),
        operacion.pedido, operacion.estado);
    case "mensaje":
      return guardarMensajeLocal(app, datos, accionDeclarada(app, operacion.accion, "mensajes_locales"),
        operacion.valores);
    default:
      throw new ErrorNegocio("La operación no es válida.");
  }
}

/** Lo que un navegador puede ver del almacén: nunca las credenciales. */
export function vistaPublica(datos: AlmacenDatos): AlmacenDatos {
  const { [CLAVE_CREDENCIALES]: _credenciales, ...visible } = datos;
  return visible as AlmacenDatos;
}

export function moverRegistro(
  datos: AlmacenDatos,
  modeloId: string,
  registroId: string,
  campoId: string,
  valor: string,
): AlmacenDatos {
  return {
    ...datos,
    [modeloId]: (datos[modeloId] ?? []).map((registro) =>
      registro.id === registroId ? { ...registro, valores: { ...registro.valores, [campoId]: valor } } : registro),
  };
}

function modeloDeAccion(app: AppDatos, accion: AccionApp, tipo: AccionApp["tipo"]): ModeloDatos {
  if (!accion || typeof accion.id !== "string" || !accion.id.trim() || accion.tipo !== tipo) {
    throw new ErrorNegocio("La acción indicada no es válida.");
  }
  if (!app.acciones?.some((declarada) => declarada.id === accion.id && declarada.tipo === tipo)) {
    throw new ErrorNegocio(`La acción «${accion.id}» no está declarada en la app.`);
  }
  const modelo = app.modelos.find((candidato) => candidato.id === accion.modelo);
  if (!modelo) throw new ErrorNegocio(`La acción «${accion.id}» no declara un modelo válido.`);
  return modelo;
}

function listaModelo(datos: AlmacenDatos, modeloId: string): RegistroDatos[] {
  const registros = datos[modeloId];
  if (!Array.isArray(registros)) throw new ErrorNegocio(`Los datos del modelo «${modeloId}» no son válidos.`);
  return registros;
}

function campoDeModelo(modelo: ModeloDatos, id: unknown, descripcion: string): CampoModelo {
  const campo = modelo.campos.find((candidato) => candidato.id === id);
  if (typeof id !== "string" || !id || !campo) {
    throw new ErrorNegocio(`El campo de ${descripcion} no está declarado en el modelo «${modelo.id}».`);
  }
  return campo;
}

function contextoCarrito(app: AppDatos, datos: AlmacenDatos, accion: AccionApp): {
  modelo: ModeloDatos;
  accion: AccionApp;
} {
  const modelo = modeloDeAccion(app, accion, "carrito");
  campoDeModelo(modelo, accion.campo_precio, "precio");
  if (accion.campo_stock !== undefined) campoDeModelo(modelo, accion.campo_stock, "stock");
  // Se comprueba el almacén real antes de usar sus productos.
  listaModelo(datos, modelo.id);
  return { modelo, accion };
}

function carritoActual(datos: AlmacenDatos): LineaCarrito[] {
  const valor = datos[CLAVE_CARRITO] === undefined ? [] : datos[CLAVE_CARRITO];
  const carrito = copiarCarrito(valor);
  if (!carrito) throw new ErrorNegocio("El carrito contiene líneas o cantidades enteras no válidas.");
  return carrito;
}

function productoReal(modelo: ModeloDatos, datos: AlmacenDatos, productoId: string): RegistroDatos {
  if (typeof productoId !== "string" || !productoId) {
    throw new ErrorNegocio("El producto del carrito no es válido.");
  }
  const producto = listaModelo(datos, modelo.id).find((registro) => registro.id === productoId);
  if (!producto) throw new ErrorNegocio(`El producto «${productoId}» no existe en el almacén.`);
  return producto;
}

function numeroReal(valor: unknown): number | null {
  if (typeof valor === "boolean" || (typeof valor !== "number" && typeof valor !== "string")) return null;
  if (typeof valor === "string" && !valor.trim()) return null;
  const numero = Number(valor);
  return Number.isFinite(numero) ? numero : null;
}

function precioReal(producto: RegistroDatos, accion: AccionApp): number {
  const precio = numeroReal(producto.valores[accion.campo_precio!]);
  if (precio === null || precio < 0) throw new ErrorNegocio("El precio del producto no es válido.");
  return precio;
}

function comprobarCantidad(cantidad: number): void {
  if (!Number.isSafeInteger(cantidad) || cantidad <= 0) {
    throw new ErrorNegocio("La cantidad debe ser un número entero positivo.");
  }
}

function comprobarStock(producto: RegistroDatos, accion: AccionApp, cantidad: number): void {
  if (accion.campo_stock === undefined) return;
  const stock = numeroReal(producto.valores[accion.campo_stock]);
  if (stock === null || !Number.isSafeInteger(stock) || stock < 0) {
    throw new ErrorNegocio("El stock del producto no es un entero positivo válido.");
  }
  if (stock < cantidad) throw new ErrorNegocio("No hay stock suficiente para la cantidad indicada.");
}

export function productoDisponibleParaCarrito(producto: RegistroDatos, accion: AccionApp): boolean {
  const precio = numeroReal(producto.valores[accion.campo_precio!]);
  if (precio === null || precio < 0) return false;
  if (accion.campo_stock === undefined) return true;
  const stock = numeroReal(producto.valores[accion.campo_stock]);
  return stock !== null && Number.isSafeInteger(stock) && stock >= 1;
}

export function agregarAlCarrito(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  productoId: string,
  cantidad: number,
): AlmacenDatos {
  comprobarCantidad(cantidad);
  const { modelo } = contextoCarrito(app, datos, accion);
  const producto = productoReal(modelo, datos, productoId);
  precioReal(producto, accion);
  const lineas = carritoActual(datos);
  const existente = lineas.find((linea) => linea.productoId === productoId);
  const siguienteCantidad = (existente?.cantidad ?? 0) + cantidad;
  comprobarCantidad(siguienteCantidad);
  comprobarStock(producto, accion, siguienteCantidad);
  const actualizadas = existente
    ? lineas.map((linea) => linea.productoId === productoId
      ? { productoId, cantidad: siguienteCantidad } : linea)
    : [{ productoId, cantidad }, ...lineas];
  return Object.assign({}, datos, { [CLAVE_CARRITO]: actualizadas });
}

export function cambiarCantidadCarrito(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  productoId: string,
  cantidad: number,
): AlmacenDatos {
  comprobarCantidad(cantidad);
  const { modelo } = contextoCarrito(app, datos, accion);
  const producto = productoReal(modelo, datos, productoId);
  precioReal(producto, accion);
  const lineas = carritoActual(datos);
  if (!lineas.some((linea) => linea.productoId === productoId)) {
    throw new ErrorNegocio("El producto no está en el carrito.");
  }
  comprobarStock(producto, accion, cantidad);
  const actualizadas = lineas.map((linea) => linea.productoId === productoId
    ? { productoId, cantidad } : linea);
  return Object.assign({}, datos, { [CLAVE_CARRITO]: actualizadas });
}

export function quitarDelCarrito(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  productoId: string,
): AlmacenDatos {
  contextoCarrito(app, datos, accion);
  const lineas = carritoActual(datos);
  return Object.assign({}, datos, {
    [CLAVE_CARRITO]: lineas.filter((linea) => linea.productoId !== productoId),
  });
}

/**
 * Une el carrito de invitado con el guardado en la cuenta: suma cantidades por producto,
 * sin pasar del stock, y descarta productos que ya no existen o no se pueden comprar.
 */
export function fusionarCarritos(
  app: AppDatos,
  datos: AlmacenDatos,
  ...carritos: LineaCarrito[][]
): LineaCarrito[] {
  const accion = app.acciones?.find((declarada) => declarada.tipo === "carrito");
  if (!accion?.modelo) return [];
  const productos = new Map((datos[accion.modelo] ?? []).map((registro) => [registro.id, registro]));
  const cantidades = new Map<string, number>();
  for (const carrito of carritos) {
    for (const linea of copiarCarrito(carrito) ?? []) {
      cantidades.set(linea.productoId, (cantidades.get(linea.productoId) ?? 0) + linea.cantidad);
    }
  }
  const resultado: LineaCarrito[] = [];
  for (const [productoId, cantidad] of cantidades) {
    const producto = productos.get(productoId);
    if (!producto || !productoDisponibleParaCarrito(producto, accion)) continue;
    const stock = accion.campo_stock === undefined ? cantidad
      : numeroReal(producto.valores[accion.campo_stock]) ?? 0;
    const tope = Math.min(cantidad, stock);
    if (tope >= 1) resultado.push({ productoId, cantidad: tope });
  }
  return resultado;
}

export function totalCarrito(app: AppDatos, datos: AlmacenDatos, accion: AccionApp): number {
  const { modelo } = contextoCarrito(app, datos, accion);
  let total = 0;
  for (const linea of carritoActual(datos)) {
    const producto = productoReal(modelo, datos, linea.productoId);
    total += precioReal(producto, accion) * linea.cantidad;
  }
  if (!Number.isFinite(total)) throw new ErrorNegocio("El total del carrito no es válido.");
  return total;
}

function corregirPrecision(numero: number, decimales: number): number {
  if (!Number.isFinite(numero) || !Number.isSafeInteger(decimales) || decimales < 0 || decimales > 15) {
    return numero;
  }
  const factor = 10 ** decimales;
  const corregido = Math.round(numero * factor) / factor;
  return Number.isFinite(corregido) ? corregido : numero;
}

export function checkoutAtomico(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  ahora: Date,
  extra: Record<string, unknown> = {},
): { datos: AlmacenDatos; total: number; error: string } {
  try {
    const modeloPedido = modeloDeAccion(app, accion, "checkout");
    if (typeof accion.carrito !== "string" || !accion.carrito) {
      throw new ErrorNegocio("El checkout no declara una acción de carrito válida.");
    }
    const accionCarrito = app.acciones?.find((declarada) =>
      declarada.id === accion.carrito && declarada.tipo === "carrito");
    if (!accionCarrito) throw new ErrorNegocio("El checkout no tiene un carrito declarado en la app.");
    const { modelo: modeloProductos } = contextoCarrito(app, datos, accionCarrito);
    const modeloLineas = app.modelos.find((modelo) => modelo.id === accion.modelo_lineas);
    if (!modeloLineas || modeloLineas.id === modeloPedido.id) {
      throw new ErrorNegocio("El checkout no declara un modelo de líneas válido.");
    }
    const idTotal = campoDeModelo(modeloPedido, accion.campo_total, "total del pedido").id;
    const idFecha = campoDeModelo(modeloPedido, accion.campo_fecha, "fecha del pedido").id;
    if (idTotal === idFecha) throw new ErrorNegocio("El total y la fecha del pedido deben usar campos distintos.");
    if (!accion.campos_linea || !esObjeto(accion.campos_linea)) {
      throw new ErrorNegocio("El checkout no declara los campos de las líneas.");
    }
    const mapeo = {
      producto: campoDeModelo(modeloLineas, accion.campos_linea.producto, "producto de la línea").id,
      pedido: campoDeModelo(modeloLineas, accion.campos_linea.pedido, "pedido de la línea").id,
      cantidad: campoDeModelo(modeloLineas, accion.campos_linea.cantidad, "cantidad de la línea").id,
      precio: campoDeModelo(modeloLineas, accion.campos_linea.precio, "precio de la línea").id,
      subtotal: accion.campos_linea.subtotal === undefined ? undefined
        : campoDeModelo(modeloLineas, accion.campos_linea.subtotal, "subtotal de la línea").id,
    };
    const idsLinea = Object.values(mapeo).filter((id): id is string => typeof id === "string");
    if (new Set(idsLinea).size !== idsLinea.length) {
      throw new ErrorNegocio("Los campos de las líneas del pedido deben ser distintos.");
    }
    const lineas = carritoActual(datos);
    if (!lineas.length) throw new ErrorNegocio("El carrito está vacío.");
    if (!(ahora instanceof Date) || !Number.isFinite(ahora.getTime())) {
      throw new ErrorNegocio("La fecha del pedido no es válida.");
    }
    const fecha = ahora.toISOString().slice(0, 10);
    const pendientes = lineas.map((linea) => {
      comprobarCantidad(linea.cantidad);
      const producto = productoReal(modeloProductos, datos, linea.productoId);
      const precio = precioReal(producto, accionCarrito);
      comprobarStock(producto, accionCarrito, linea.cantidad);
      const subtotal = corregirPrecision(precio * linea.cantidad, contarDecimales(precio));
      if (!Number.isFinite(subtotal)) throw new ErrorNegocio("El subtotal de una línea no es válido.");
      return { productoId: linea.productoId, cantidad: linea.cantidad, precio, subtotal };
    });
    const total = corregirPrecision(
      pendientes.reduce((suma, linea) => suma + linea.subtotal, 0),
      Math.max(...pendientes.map((linea) => contarDecimales(linea.subtotal))),
    );
    if (!Number.isFinite(total)) throw new ErrorNegocio("El total del pedido no es válido.");
    const cantidadesCompradas = new Map<string, number>();
    for (const linea of pendientes) {
      cantidadesCompradas.set(linea.productoId,
        (cantidadesCompradas.get(linea.productoId) ?? 0) + linea.cantidad);
    }
    const idStock = accionCarrito.campo_stock;
    const productosActualizados = idStock === undefined
      ? listaModelo(datos, modeloProductos.id)
      : listaModelo(datos, modeloProductos.id).map((producto) => {
        const cantidad = cantidadesCompradas.get(producto.id);
        if (cantidad === undefined) return producto;
        const stock = numeroReal(producto.valores[idStock]);
        if (stock === null) throw new ErrorNegocio("El stock del producto no es válido.");
        const restante = stock - cantidad;
        if (!Number.isSafeInteger(restante) || restante < 0) {
          throw new ErrorNegocio("No hay stock suficiente para la cantidad indicada.");
        }
        return {
          ...producto,
          valores: { ...producto.valores, [idStock]: restante },
        };
      });
    const datosConProductos: AlmacenDatos = { ...datos, [modeloProductos.id]: productosActualizados };
    const valoresPedido = { ...extra, [idTotal]: total, [idFecha]: fecha };
    const errorPedido = validarValores(modeloPedido, valoresPedido, datosConProductos);
    if (errorPedido) throw new ErrorNegocio(errorPedido);
    const pedido = normalizarRegistro(modeloPedido, nuevoId(), valoresPedido);
    const datosConPedido: AlmacenDatos = {
      ...datosConProductos,
      [modeloPedido.id]: [pedido, ...listaModelo(datosConProductos, modeloPedido.id)],
    };
    const nuevasLineas = pendientes.map((linea) => {
      const valores: Record<string, unknown> = {
        [mapeo.producto]: linea.productoId,
        [mapeo.pedido]: pedido.id,
        [mapeo.cantidad]: linea.cantidad,
        [mapeo.precio]: linea.precio,
      };
      if (mapeo.subtotal !== undefined) valores[mapeo.subtotal] = linea.subtotal;
      const errorLinea = validarValores(modeloLineas, valores, datosConPedido);
      if (errorLinea) throw new ErrorNegocio(errorLinea);
      return normalizarRegistro(modeloLineas, nuevoId(), valores);
    });
    const resultado: AlmacenDatos = {
      ...datosConPedido,
      [modeloLineas.id]: [...nuevasLineas, ...listaModelo(datosConPedido, modeloLineas.id)],
      [CLAVE_CARRITO]: [],
    };
    return { datos: resultado, total, error: "" };
  } catch (error) {
    return { datos, total: 0, error: mensajeError(error, "No se pudo confirmar el pedido.") };
  }
}

function camposSeleccionados(accion: AccionApp, modelo: ModeloDatos): CampoModelo[] {
  if (!Array.isArray(accion.campos) || !accion.campos.length) {
    throw new ErrorNegocio("La acción no declara los campos del formulario.");
  }
  const ids = new Set<string>();
  return accion.campos.map((id) => {
    if (typeof id !== "string" || ids.has(id)) {
      throw new ErrorNegocio("La selección de campos de la acción no es válida.");
    }
    ids.add(id);
    return campoDeModelo(modelo, id, "formulario");
  });
}

function valoresSeleccionados(
  accion: AccionApp,
  modelo: ModeloDatos,
  valores: Record<string, unknown>,
): Record<string, unknown> {
  if (!esObjeto(valores)) throw new ErrorNegocio("Los valores del formulario no son válidos.");
  const campos = camposSeleccionados(accion, modelo);
  const permitidos = new Set(campos.map((campo) => campo.id));
  for (const id of Object.keys(valores)) {
    if (!permitidos.has(id)) throw new ErrorNegocio(`El campo «${id}» no está seleccionado en la acción.`);
  }
  const seleccion: Record<string, unknown> = {};
  for (const campo of campos) {
    if (Object.hasOwn(valores, campo.id)) seleccion[campo.id] = valores[campo.id];
  }
  return seleccion;
}

function campoUsuario(accion: AccionApp, modelo: ModeloDatos): CampoModelo {
  const campo = campoDeModelo(modelo, accion.campo_usuario, "usuario");
  if (!accion.campos?.includes(campo.id) || (campo.tipo !== "texto" && campo.tipo !== "area")) {
    throw new ErrorNegocio("La acción debe seleccionar un campo textual para identificar al usuario.");
  }
  return campo;
}

function credencialesLocales(datos: AlmacenDatos): CredencialesLocales {
  const valor = datos[CLAVE_CREDENCIALES];
  if (valor === undefined) return {};
  const credenciales = copiarCredenciales(valor);
  if (!credenciales) throw new ErrorNegocio("Las credenciales locales guardadas no son válidas.");
  return credenciales;
}

function claveCredencial(accion: AccionApp, modelo: ModeloDatos, usuario: string): string {
  return JSON.stringify([accion.id, modelo.id, normalizarTexto(usuario)]);
}

function criptografiaDisponible(): Crypto {
  const criptografia = globalThis.crypto;
  if (!criptografia?.subtle) throw new ErrorNegocio("Este entorno no permite proteger las contraseñas locales.");
  return criptografia;
}

async function derivarHashContrasena(
  contrasena: string,
  sal: Uint8Array,
  iteraciones: number,
): Promise<string> {
  const criptografia = criptografiaDisponible();
  const material = await criptografia.subtle.importKey(
    "raw",
    new TextEncoder().encode(contrasena),
    "PBKDF2",
    false,
    ["deriveBits"],
  );
  const derivado = await criptografia.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt: new Uint8Array(sal), iterations: iteraciones },
    material,
    256,
  );
  return codificarBase64(new Uint8Array(derivado));
}

function hashesIguales(guardado: string, actual: string): boolean {
  const esperado = decodificarBase64(guardado);
  const recibido = decodificarBase64(actual);
  if (!esperado || !recibido || esperado.length !== recibido.length) return false;
  let diferencia = 0;
  for (let indice = 0; indice < esperado.length; indice++) diferencia |= esperado[indice] ^ recibido[indice];
  return diferencia === 0;
}

function usuarioDeRegistro(registro: RegistroDatos, campoId: string): string | null {
  const valor = registro.valores[campoId];
  return typeof valor === "string" && valor.trim() ? valor.trim() : null;
}

export async function registrarUsuarioLocal(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  valores: Record<string, unknown>,
  contrasena: string,
  obtenerDatos: () => AlmacenDatos = () => datos,
): Promise<{ datos: AlmacenDatos; error: string }> {
  let actual = datos;
  try {
    actual = obtenerDatos();
    const modelo = modeloDeAccion(app, accion, "acceso-local");
    const seleccion = valoresSeleccionados(accion, modelo, valores);
    const campo = campoUsuario(accion, modelo);
    if (typeof contrasena !== "string" || !contrasena) {
      throw new ErrorNegocio("La contraseña es obligatoria.");
    }
    const error = validarValores(modelo, seleccion, actual);
    if (error) throw new ErrorNegocio(error);
    const valorUsuario = seleccion[campo.id];
    const usuario = typeof valorUsuario === "string" ? valorUsuario.trim() : "";
    if (!usuario) throw new ErrorNegocio("El usuario es obligatorio.");
    const normalizado = normalizarTexto(usuario);
    if (listaModelo(actual, modelo.id).some((registro) => {
      const existente = usuarioDeRegistro(registro, campo.id);
      return existente !== null && normalizarTexto(existente) === normalizado;
    })) {
      throw new ErrorNegocio("Ya existe un usuario con ese identificador.");
    }
    const criptografia = criptografiaDisponible();
    const sal = criptografia.getRandomValues(new Uint8Array(16));
    const credencial: CredencialLocal = {
      hash: await derivarHashContrasena(contrasena, sal, ITERACIONES_PBKDF2),
      iteraciones: ITERACIONES_PBKDF2,
      sal: codificarBase64(sal),
    };
    actual = obtenerDatos();
    const errorVigente = validarValores(modelo, seleccion, actual);
    if (errorVigente) throw new ErrorNegocio(errorVigente);
    if (listaModelo(actual, modelo.id).some((registro) => {
      const existente = usuarioDeRegistro(registro, campo.id);
      return existente !== null && normalizarTexto(existente) === normalizado;
    })) {
      throw new ErrorNegocio("Ya existe un usuario con ese identificador.");
    }
    const credenciales = credencialesLocales(actual);
    const registro = normalizarRegistro(modelo, nuevoId(), seleccion);
    return {
      datos: Object.assign(
        {},
        actual,
        { [modelo.id]: [registro, ...listaModelo(actual, modelo.id)] },
        { [CLAVE_CREDENCIALES]: { ...credenciales, [claveCredencial(accion, modelo, usuario)]: credencial } },
      ),
      error: "",
    };
  } catch (error) {
    return { datos: actual, error: mensajeError(error, "No se pudo registrar el usuario local.") };
  }
}

export async function iniciarSesionLocal(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  usuario: string,
  contrasena: string,
): Promise<{ sesion: SesionLocal | null; error: string }> {
  try {
    const modelo = modeloDeAccion(app, accion, "acceso-local");
    camposSeleccionados(accion, modelo);
    const campo = campoUsuario(accion, modelo);
    if (typeof usuario !== "string" || !usuario.trim()
        || typeof contrasena !== "string" || !contrasena) {
      throw new ErrorNegocio("El usuario o la contraseña no son válidos.");
    }
    const identificador = usuario.trim();
    const registro = listaModelo(datos, modelo.id).find((candidato) => {
      const existente = usuarioDeRegistro(candidato, campo.id);
      return existente !== null && normalizarTexto(existente) === normalizarTexto(identificador);
    });
    const credencial = registro
      ? credencialesLocales(datos)[claveCredencial(accion, modelo, identificador)] : undefined;
    if (!registro || !credencial) throw new ErrorNegocio("El usuario o la contraseña no son válidos.");
    const sal = decodificarBase64(credencial.sal);
    if (!sal) throw new ErrorNegocio("Las credenciales locales guardadas no son válidas.");
    const hash = await derivarHashContrasena(contrasena, sal, credencial.iteraciones);
    if (!hashesIguales(credencial.hash, hash)) {
      throw new ErrorNegocio("El usuario o la contraseña no son válidos.");
    }
    const usuarioGuardado = usuarioDeRegistro(registro, campo.id)!;
    sesionLocal = {
      usuario: usuarioGuardado,
      registroId: registro.id,
      accionId: accion.id,
      modeloId: modelo.id,
    };
    return { sesion: { ...sesionLocal }, error: "" };
  } catch (error) {
    return { sesion: null, error: mensajeError(error, "No se pudo iniciar la sesión local.") };
  }
}

export function cerrarSesionLocal(): null {
  sesionLocal = null;
  return null;
}

export function guardarMensajeLocal(
  app: AppDatos,
  datos: AlmacenDatos,
  accion: AccionApp,
  valores: Record<string, unknown>,
): AlmacenDatos {
  const modelo = modeloDeAccion(app, accion, "mensajes_locales");
  const seleccion = valoresSeleccionados(accion, modelo, valores);
  const error = validarValores(modelo, seleccion, datos);
  if (error) throw new ErrorNegocio(error);
  const registro = normalizarRegistro(modelo, nuevoId(), seleccion);
  return { ...datos, [modelo.id]: [registro, ...listaModelo(datos, modelo.id)] };
}

export function calcular(calculo: Calculo, datos: AlmacenDatos): number {
  const registros = datos[calculo.modelo] ?? [];
  if (calculo.operacion === "conteo") {
    return calculo.campo ? registros.filter((registro) => {
      const valor = registro.valores[calculo.campo!];
      return valor !== null && valor !== undefined && valor !== "";
    }).length : registros.length;
  }
  const numeros = registros.flatMap((registro) => {
    const valor = registro.valores[calculo.campo!];
    return typeof valor === "number" && Number.isFinite(valor) ? [valor] : [];
  });
  if (!numeros.length) return 0;
  if (calculo.operacion === "suma") return numeros.reduce((suma, numero) => suma + numero, 0);
  if (calculo.operacion === "promedio") return numeros.reduce((suma, numero) => suma + numero, 0) / numeros.length;
  if (calculo.operacion === "minimo") return Math.min(...numeros);
  return Math.max(...numeros);
}

export function serieGrafica(bloque: Extract<Bloque, { tipo: "grafico" }>, datos: AlmacenDatos): PuntoGrafico[] {
  if (!bloque.modelo || !bloque.eje_x || !bloque.agrupacion || !bloque.calculo) return bloque.datos;
  const grupos = new Map<string, RegistroDatos[]>();
  for (const registro of datos[bloque.modelo] ?? []) {
    const fecha = registro.valores[bloque.eje_x];
    if (!fechaValida(fecha)) continue;
    const clave = bloque.agrupacion === "dia" ? fecha
      : bloque.agrupacion === "mes" ? fecha.slice(0, 7) : fecha.slice(0, 4);
    grupos.set(clave, [...(grupos.get(clave) ?? []), registro]);
  }
  let acumulado = 0;
  return [...grupos.keys()].sort().map((clave) => {
    const valor = calcular(bloque.calculo!, { [bloque.modelo!]: grupos.get(clave)! });
    acumulado = bloque.acumulado ? acumulado + valor : valor;
    const etiqueta = bloque.agrupacion === "mes"
      ? new Intl.DateTimeFormat("es", { month: "short", year: "numeric", timeZone: "UTC" })
        .format(new Date(`${clave}-01T00:00:00Z`))
      : clave;
    return { etiqueta, valor: acumulado };
  });
}

export function formatearCampo(campo: CampoModelo, valor: ValorCampo, idioma: string): string {
  if (valor === null || valor === "") return "—";
  if (campo.tipo === "numero" && typeof valor === "number") {
    return new Intl.NumberFormat(idioma, { maximumFractionDigits: 2 }).format(valor);
  }
  return String(valor);
}

export function formatearIndicador(indicador: Indicador, valor: number, idioma: string): string {
  if (indicador.formato === "moneda" && indicador.moneda) {
    return new Intl.NumberFormat(idioma, { style: "currency", currency: indicador.moneda,
      maximumFractionDigits: 2 }).format(valor);
  }
  const numero = new Intl.NumberFormat(idioma, { maximumFractionDigits: 2 }).format(valor);
  return indicador.formato === "porcentaje" ? `${numero}%` : numero;
}
