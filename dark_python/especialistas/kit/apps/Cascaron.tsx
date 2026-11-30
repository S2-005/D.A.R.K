import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import {
  ESTADOS_PEDIDO,
  aplicarOperacion,
  calcular,
  cargarAlmacen,
  cerrarSesionLocal,
  filtrarRegistros,
  formatearCampo,
  formatearIndicador,
  guardarAlmacen,
  iniciarSesionLocal,
  productoDisponibleParaCarrito,
  registrarUsuarioLocal,
  serieGrafica,
  totalCarrito,
  validarValores,
  type AccionApp,
  type AlmacenDatos,
  type AppDatos,
  type Bloque,
  type CampoModelo,
  type EstadoCarga,
  type ModeloDatos,
  type Operacion,
  type RegistroDatos,
  type Seccion,
  type SesionLocal,
} from "./datos";
import "./Cascaron.css";

type AccionControl = Omit<AccionApp, "tipo"> & {
  tipo: AccionApp["tipo"] | "crud" | "busqueda" | "enlace";
  campo_detalle?: string;
  permitir_crear?: boolean;
  permitir_editar?: boolean;
  permitir_eliminar?: boolean;
  url?: string;
  texto?: string;
};

function accionPersistente(accion: AccionControl): AccionApp {
  return accion as AccionApp;
}

type SesionAcceso = SesionLocal | null;

/** Lo que los controles hacen con los datos: igual con servidor o en el navegador. */
interface Almacen {
  operar: (operacion: Operacion) => Promise<string>;
  registrar: (accion: AccionApp, valores: Record<string, unknown>, contrasena: string) => Promise<string>;
  iniciar: (accion: AccionApp, usuario: string, contrasena: string) => Promise<string>;
  cerrar: () => Promise<void>;
  conServidor: boolean;
}

async function pedirServidor(ruta: string, cuerpo?: unknown) {
  const respuesta = await fetch(ruta, {
    method: cuerpo === undefined ? "GET" : "POST",
    credentials: "same-origin",
    headers: cuerpo === undefined ? undefined : { "Content-Type": "application/json" },
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
  });
  const contenido = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) throw new Error(contenido.error || "El servidor no pudo completar la acción.");
  return contenido as { datos: AlmacenDatos; sesion: SesionAcceso };
}

function useAlmacen(app: AppDatos) {
  const conServidor = Boolean(app.servidor?.activo);
  // Con servidor se empieza vacío (solo los modelos) y se carga del servidor.
  const [estado, setEstado] = useState<EstadoCarga>(() => conServidor
    ? { datos: Object.fromEntries(app.modelos.map((modelo) => [modelo.id, []])), error: "" }
    : cargarAlmacen(app));
  const [sesion, setSesion] = useState<SesionAcceso>(() => cerrarSesionLocal());
  const actual = useRef(estado);
  const reemplazar = useCallback((datos: AlmacenDatos) => {
    // Con servidor, lo que llega ya está guardado allí: no se toca el navegador.
    if (!conServidor) {
      const error = guardarAlmacen(app, datos);
      if (error) return error;
    }
    const siguiente = { datos, error: "" };
    actual.current = siguiente;
    setEstado(siguiente);
    return "";
  }, [app, conServidor]);
  useEffect(() => {
    if (!conServidor) return;
    pedirServidor("/api/estado").then((respuesta) => {
      reemplazar(respuesta.datos);
      setSesion(respuesta.sesion);
    }).catch((fallo) => {
      const siguiente = { datos: actual.current.datos, error: textoError(fallo) };
      actual.current = siguiente;
      setEstado(siguiente);
    });
  }, [conServidor, reemplazar]);
  const datosActuales = useCallback(() => actual.current.datos, []);
  const almacen: Almacen = {
    conServidor,
    operar: async (operacion) => {
      try {
        if (!conServidor) return reemplazar(aplicarOperacion(app, actual.current.datos, operacion));
        const respuesta = await pedirServidor("/api/operacion", { operacion });
        return reemplazar(respuesta.datos);
      } catch (fallo) {
        return textoError(fallo);
      }
    },
    registrar: async (accion, valores, contrasena) => {
      try {
        if (conServidor) {
          const respuesta = await pedirServidor("/api/registro", { accion: accion.id, valores, contrasena });
          return reemplazar(respuesta.datos);
        }
        const resultado = await registrarUsuarioLocal(app, actual.current.datos, accion, valores,
          contrasena, datosActuales);
        return resultado.error || reemplazar(resultado.datos);
      } catch (fallo) {
        return textoError(fallo);
      }
    },
    iniciar: async (accion, usuario, contrasena) => {
      try {
        if (conServidor) {
          const respuesta = await pedirServidor("/api/login", { accion: accion.id, usuario, contrasena });
          reemplazar(respuesta.datos);
          setSesion(respuesta.sesion);
          return "";
        }
        const resultado = await iniciarSesionLocal(app, actual.current.datos, accion, usuario, contrasena);
        if (!resultado.error) setSesion(resultado.sesion);
        return resultado.error;
      } catch (fallo) {
        return textoError(fallo);
      }
    },
    cerrar: async () => {
      if (conServidor) await pedirServidor("/api/logout", {}).catch(() => undefined);
      setSesion(cerrarSesionLocal());
    },
  };
  return { datos: estado.datos, error: estado.error, almacen, sesion };
}

function Estadisticas({ bloque, datos, idioma }: {
  bloque: Extract<Bloque, { tipo: "estadisticas" }>;
  datos: AlmacenDatos;
  idioma: string;
}) {
  if (bloque.indicadores) {
    return <div className="estadisticas" data-indicadores="calculados">{bloque.indicadores.map((indicador) => (
      <div className="estadistica" key={indicador.etiqueta}>
        <span className="etiqueta">{indicador.etiqueta}</span>
        <strong className="valor num">
          {formatearIndicador(indicador, calcular(indicador.calculo, datos), idioma)}
        </strong>
      </div>
    ))}</div>;
  }
  return <div className="estadisticas" data-indicadores="estaticos">{(bloque.chips ?? []).map((chip) => (
    <div className="estadistica" key={chip.etiqueta}>
      <span className="etiqueta">{chip.etiqueta}</span>
      <strong className="valor num">{chip.valor}</strong>
    </div>
  ))}</div>;
}

function Lista({ bloque, datos, modelos, idioma }: {
  bloque: Extract<Bloque, { tipo: "lista" }>;
  datos: AlmacenDatos;
  modelos: Map<string, ModeloDatos>;
  idioma: string;
}) {
  const modelo = bloque.modelo ? modelos.get(bloque.modelo) : undefined;
  const items = modelo ? (datos[modelo.id] ?? []).map((registro) => ({
    id: registro.id,
    titulo: String(registro.valores[bloque.campo_titulo!] ?? ""),
    detalle: bloque.campo_detalle
      ? formatearCampo(modelo.campos.find((campo) => campo.id === bloque.campo_detalle)!, registro.valores[bloque.campo_detalle], idioma)
      : "",
    nota: bloque.campo_nota
      ? formatearCampo(modelo.campos.find((campo) => campo.id === bloque.campo_nota)!, registro.valores[bloque.campo_nota], idioma)
      : "",
  })) : (bloque.items ?? []).map((item, indice) => ({ ...item, id: `estatico-${indice}` }));
  if (!items.length) return <p className="vacio-tabla">{bloque.vacio}</p>;
  return <ul className="lista">{items.map((item) => (
    <li key={item.id}>
      <span className="titulo-fila">{item.titulo || "—"}</span>
      {item.nota && item.nota !== "—" && <span className="nota num">{item.nota}</span>}
      {item.detalle && item.detalle !== "—" && <span className="detalle">{item.detalle}</span>}
    </li>
  ))}</ul>;
}

function Formulario({ bloque, modelo, onGuardar }: {
  bloque: Extract<Bloque, { tipo: "formulario" }>;
  modelo: ModeloDatos;
  onGuardar: (valores: Record<string, string>) => Promise<string>;
}) {
  const [abierto, setAbierto] = useState(false);
  const [valores, setValores] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const campos = modelo.campos.filter((campo) => bloque.campos.includes(campo.id));
  const cambiar = (id: string, valor: string) => {
    setValores((previos) => ({ ...previos, [id]: valor }));
    setError("");
    setAviso("");
  };
  if (!abierto) return (
    <div className="accion-formulario">
      <button className="boton" onClick={() => { setAbierto(true); setAviso(""); }}>
        <span aria-hidden="true">+</span>{bloque.boton_abrir}
      </button>
      {aviso && <span className="aviso-guardado" role="status">{aviso}</span>}
    </div>
  );
  return (
    <form
      className="formulario abierto"
      data-modelo={modelo.id}
      onSubmit={async (evento) => {
        evento.preventDefault();
        const fallo = await onGuardar(valores);
        if (fallo) {
          setError(fallo);
          return;
        }
        setValores({});
        setError("");
        setAviso("Registro guardado.");
        setAbierto(false);
      }}
    >
      <div className="campos-formulario">
        {campos.map((campo) => (
          <label key={campo.id} className={campo.tipo === "area" ? "campo ancho" : "campo"}>
            <span>{campo.etiqueta}</span>
            <ControlCampo campo={campo} valor={valores[campo.id] ?? ""}
              onChange={(valor) => cambiar(campo.id, valor)} />
          </label>
        ))}
      </div>
      {error && <p className="error-formulario" role="alert">{error}</p>}
      <div className="acciones">
        <button type="button" className="boton fantasma" onClick={() => { setAbierto(false); setError(""); }}>
          Cancelar
        </button>
        <button type="submit" className="boton">Guardar registro</button>
      </div>
    </form>
  );
}

function ControlCampo({ campo, valor, onChange }: {
  campo: CampoModelo;
  valor: string;
  onChange: (valor: string) => void;
}) {
  if (campo.tipo === "area") {
    return <textarea name={campo.id} rows={3} value={valor} maxLength={160}
      required={campo.obligatorio} onChange={(evento) => onChange(evento.target.value)} />;
  }
  if (campo.tipo === "seleccion") {
    return <select name={campo.id} value={valor} required={campo.obligatorio}
      onChange={(evento) => onChange(evento.target.value)}>
      <option value="">Elige una opción</option>
      {campo.opciones?.map((opcion) => <option key={opcion} value={opcion}>{opcion}</option>)}
    </select>;
  }
  return <input name={campo.id} type={campo.tipo === "numero" ? "number" : campo.tipo === "fecha" ? "date" : "text"}
    value={valor} maxLength={campo.tipo === "numero" || campo.tipo === "fecha" ? undefined : 160}
    required={campo.obligatorio} min={campo.min} max={campo.max} step={campo.tipo === "numero" ? "any" : undefined}
    onChange={(evento) => onChange(evento.target.value)} />;
}

function textoError(fallo: unknown) {
  return fallo instanceof Error ? fallo.message : String(fallo || "No se pudo completar la acción.");
}

function valoresRegistro(campos: string[], registro?: RegistroDatos) {
  return Object.fromEntries(campos.map((id) => [id, String(registro?.valores[id] ?? "")]));
}

function leerLineasCarrito(datos: AlmacenDatos) {
  return (datos["__dark_carrito__"] ?? []).map((linea) => ({ ...linea }));
}

function ControlCrud({ app, accion, datos, almacen, sesion }: {
  app: AppDatos;
  accion: AccionControl;
  datos: AlmacenDatos;
  almacen: Almacen;
  sesion: SesionAcceso;
}) {
  const [abierto, setAbierto] = useState(false);
  const [editando, setEditando] = useState<string | null>(null);
  const [valores, setValores] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  if (accion.tipo !== "crud") return null;
  if (accion.solo_admin && almacen.conServidor && !sesion?.admin) {
    return <p className="texto-libre" data-capacidad="crud-solo-admin">
      La gestión es solo para la cuenta administradora.</p>;
  }
  const modelo = app.modelos.find((item) => item.id === accion.modelo);
  if (!modelo) return <p className="error-formulario" role="alert">El modelo de la acción no existe.</p>;
  const idsCampos = accion.campos ?? [];
  const campoTitulo = accion.campo_titulo;
  if (!idsCampos.length || !campoTitulo) {
    return <p className="error-formulario" role="alert">La acción CRUD debe declarar campos y un título.</p>;
  }
  const campos = modelo.campos.filter((campo) => idsCampos.includes(campo.id));
  const permitirCrear = accion.permitir_crear !== false;
  const registros = datos[modelo.id] ?? [];
  const titulo = (registro: RegistroDatos) => String(registro.valores[campoTitulo] ?? "—");
  const cambiar = (id: string, valor: string) => {
    setValores((previos) => ({ ...previos, [id]: valor }));
    setError("");
    setAviso("");
  };
  const abrirEdicion = (registro: RegistroDatos) => {
    setEditando(registro.id);
    setValores(valoresRegistro(idsCampos, registro));
    setAbierto(true);
    setError("");
    setAviso("");
  };
  return <div className="control-accion">
    {!abierto && permitirCrear && <button type="button" className="boton" data-capacidad="crud-abrir"
      onClick={() => { setEditando(null); setValores({}); setAbierto(true); setAviso(""); }}>
      Crear registro
    </button>}
    {abierto && <form className="formulario abierto" data-modelo={modelo.id}
      data-capacidad={editando ? "crud-editar" : "crud-crear"}
      onSubmit={async (evento) => {
        evento.preventDefault();
        const falloValidacion = validarValores(modelo, valores, datos);
        if (falloValidacion) { setError(falloValidacion); return; }
        const fallo = await almacen.operar(editando
          ? { tipo: "editar", accion: accion.id, registro: editando, valores }
          : { tipo: "agregar", accion: accion.id, modelo: modelo.id, valores });
        if (fallo) { setError(fallo); return; }
        setAviso(editando ? "Registro actualizado." : "Registro creado.");
        setEditando(null);
        setValores({});
        setAbierto(false);
        setError("");
      }}>
      <div className="campos-formulario">
        {campos.map((campo) => <label key={campo.id} className={campo.tipo === "area" ? "campo ancho" : "campo"}>
          <span>{campo.etiqueta}</span>
          <ControlCampo campo={campo} valor={valores[campo.id] ?? ""}
            onChange={(valor) => cambiar(campo.id, valor)} />
        </label>)}
      </div>
      {error && <p className="error-formulario" role="alert">{error}</p>}
      <div className="acciones">
        <button type="button" className="boton fantasma" onClick={() => { setAbierto(false); setEditando(null); setError(""); }}>
          Cancelar
        </button>
        <button type="submit" className="boton">{editando ? "Guardar cambios" : "Crear registro"}</button>
      </div>
    </form>}
    {error && !abierto && <p className="error-formulario" role="alert">{error}</p>}
    <ul className="lista lista-gestionada" data-capacidad="crud-registros" data-registros={registros.length}>
      {registros.map((registro) => <li key={registro.id} data-registro-id={registro.id}>
        <span className="titulo-fila">{titulo(registro)}</span>
        <span className="acciones-fila">
          {accion.permitir_editar && <button type="button" className="boton fantasma" data-capacidad="crud-editar"
            aria-label={`Editar ${titulo(registro)}`} onClick={() => abrirEdicion(registro)}>Editar</button>}
          {accion.permitir_eliminar && <button type="button" className="boton fantasma" data-capacidad="crud-eliminar"
            aria-label={`Eliminar ${titulo(registro)}`} onClick={async () => {
              const fallo = await almacen.operar({ tipo: "eliminar", accion: accion.id, registro: registro.id });
              if (fallo) { setError(fallo); return; }
              if (editando === registro.id) { setAbierto(false); setEditando(null); }
              setError("");
              setAviso("Registro eliminado.");
            }}>Eliminar</button>}
        </span>
      </li>)}
    </ul>
    {!registros.length && <p className="vacio-tabla">Todavía no hay registros.</p>}
    {aviso && <p className="aviso-guardado" role="status">{aviso}</p>}
  </div>;
}

function ControlBusqueda({ app, accion, datos }: {
  app: AppDatos;
  accion: AccionControl;
  datos: AlmacenDatos;
}) {
  const [consulta, setConsulta] = useState("");
  if (accion.tipo !== "busqueda") return null;
  const modelo = app.modelos.find((item) => item.id === accion.modelo);
  if (!modelo) return <p className="error-formulario" role="alert">El modelo de la búsqueda no existe.</p>;
  const campos = accion.campos ?? [];
  const campoTitulo = accion.campo_titulo;
  if (!campos.length || !campoTitulo) {
    return <p className="error-formulario" role="alert">La búsqueda debe declarar campos y un título.</p>;
  }
  const resultados = filtrarRegistros(datos, modelo, consulta, campos);
  const campoDetalle = modelo.campos.find((campo) => campo.id === accion.campo_detalle);
  return <div className="control-accion">
    <form className="formulario busqueda" role="search" onSubmit={(evento) => evento.preventDefault()}>
      <label className="campo ancho"><span>Buscar</span>
        <input type="search" name="consulta" value={consulta} data-capacidad="busqueda-consulta"
          onChange={(evento) => setConsulta(evento.target.value)} />
      </label>
    </form>
    <div data-capacidad="busqueda-resultados" data-registros={resultados.length}>
      {resultados.length ? <ul className="lista">{resultados.map((registro) => <li key={registro.id} data-registro-id={registro.id}>
        <span className="titulo-fila">{String(registro.valores[campoTitulo] ?? "—")}</span>
        {campoDetalle && <span className="detalle">
          {formatearCampo(campoDetalle, registro.valores[campoDetalle.id], app.idioma)}
        </span>}
      </li>)}</ul> : <p className="vacio-tabla">No hay coincidencias.</p>}
    </div>
    <p className="aviso-guardado" role="status" data-capacidad="busqueda-cantidad">{resultados.length} resultados</p>
  </div>;
}

function ControlCarrito({ app, accion, datos, almacen }: {
  app: AppDatos;
  accion: AccionControl;
  datos: AlmacenDatos;
  almacen: Almacen;
}) {
  const [producto, setProducto] = useState("");
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  if (accion.tipo !== "carrito") return null;
  const modelo = app.modelos.find((item) => item.id === accion.modelo);
  if (!modelo) return <p className="error-formulario" role="alert">El modelo del carrito no existe.</p>;
  if (!accion.campo_precio || !accion.campo_titulo) {
    return <p className="error-formulario" role="alert">El carrito debe declarar un título y un precio.</p>;
  }
  const accionDatos = accionPersistente(accion);
  const campoStock = accion.campo_stock;
  const campoTitulo = accion.campo_titulo;
  const productos = (datos[modelo.id] ?? []).filter((registro) =>
    productoDisponibleParaCarrito(registro, accionDatos));
  const lineas = leerLineasCarrito(datos);
  const total = totalCarrito(app, datos, accionDatos);
  const ejecutar = async (operacion: Operacion) => {
    setError("");
    const fallo = await almacen.operar(operacion);
    if (fallo) { setError(fallo); return; }
    setAviso("Carrito actualizado.");
  };
  return <div className="control-accion">
    <form className="formulario" onSubmit={(evento) => {
      evento.preventDefault();
      if (!producto) { setError("Elige un producto."); return; }
      ejecutar({ tipo: "carrito-agregar", accion: accion.id, producto, cantidad: 1 });
    }}>
      <div className="campos-formulario">
        <label className="campo"><span>Producto</span>
          <select name="producto" value={producto} data-capacidad="carrito-producto" required
            onChange={(evento) => setProducto(evento.target.value)}>
            <option value="">Elige un producto</option>
            {productos.map((registro) => <option key={registro.id} value={registro.id}>
              {String(registro.valores[campoTitulo] ?? registro.id)}
            </option>)}
          </select>
        </label>
      </div>
      {error && <p className="error-formulario" role="alert">{error}</p>}
      <div className="acciones"><button type="submit" className="boton" data-capacidad="carrito-agregar"
        disabled={!productos.length}>Añadir al carrito</button></div>
    </form>
    <ul className="lista linea-carrito" data-capacidad="carrito-lineas" data-registros={lineas.length}>
      {lineas.map((linea) => {
        const registro = datos[modelo.id]?.find((item) => item.id === linea.productoId);
        if (!registro) return null;
        const stock = campoStock === undefined
          ? undefined : Number(registro.valores[campoStock]);
        return <li key={linea.productoId} data-linea-carrito data-producto-id={linea.productoId}
          data-registro-id={linea.productoId}>
          <span className="titulo-fila">{String(registro.valores[campoTitulo] ?? "—")}</span>
          <span className="acciones-fila">
            <label className="cantidad-carrito">Cantidad
              <input type="number" min={1} max={stock} step={1} value={linea.cantidad}
                aria-label={`Cantidad de ${String(registro.valores[campoTitulo] ?? "producto")}`}
                data-capacidad="carrito-cantidad" onChange={(evento) => {
                  ejecutar({ tipo: "carrito-cambiar", accion: accion.id, producto: linea.productoId,
                    cantidad: Number(evento.target.value) });
                }} />
            </label>
            <button type="button" className="boton fantasma" data-capacidad="carrito-quitar"
              aria-label={`Quitar ${String(registro.valores[campoTitulo] ?? "producto")}`}
              onClick={() => ejecutar({ tipo: "carrito-quitar", accion: accion.id, producto: linea.productoId })}>Quitar</button>
          </span>
        </li>;
      })}
    </ul>
    {!lineas.length && <p className="vacio-tabla">El carrito está vacío.</p>}
    <p className="total-carrito"><span>Total</span>
      <strong className="num" data-capacidad="carrito-total" data-valor={total}>
        {new Intl.NumberFormat(app.idioma, { maximumFractionDigits: 2 }).format(total)}
      </strong>
    </p>
    {aviso && <p className="aviso-guardado" role="status">{aviso}</p>}
  </div>;
}

function ControlCheckout({ app, accion, datos, almacen, sesion }: {
  app: AppDatos;
  accion: AccionControl;
  datos: AlmacenDatos;
  almacen: Almacen;
  sesion: SesionAcceso;
}) {
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  if (accion.tipo !== "checkout") return null;
  const vacio = leerLineasCarrito(datos).length === 0;
  const conEstados = Boolean(accion.estados && almacen.conServidor && accion.campo_estado);
  const necesitaSesion = conEstados && !sesion;
  const pedidos = conEstados ? datos[accion.modelo ?? ""] ?? [] : [];
  const modeloPedido = app.modelos.find((modelo) => modelo.id === accion.modelo);
  const campoTotal = modeloPedido?.campos.find((campo) => campo.id === accion.campo_total);
  const cambiarEstado = async (pedido: string, estado: string) => {
    setError("");
    const fallo = await almacen.operar({ tipo: "pedido-estado", accion: accion.id, pedido, estado });
    if (fallo) { setError(fallo); return; }
    setAviso(estado === "Cancelado" ? "Pedido cancelado; las existencias volvieron al catálogo."
      : "Estado del pedido actualizado.");
  };
  return <div className="control-accion">
    {necesitaSesion && <p className="texto-libre" data-capacidad="checkout-sesion">
      Inicia sesión para confirmar el pedido.</p>}
    <button type="button" className="boton" data-capacidad="checkout-confirmar" disabled={vacio || necesitaSesion}
      onClick={async () => {
        setError("");
        const fallo = await almacen.operar({ tipo: "checkout", accion: accion.id });
        if (fallo) { setError(fallo); return; }
        setAviso("Pedido creado y carrito vaciado.");
      }}>Confirmar pedido</button>
    {conEstados && sesion && <section className="pedidos" data-capacidad="checkout-pedidos"
      data-registros={pedidos.length}>
      <h2 className="titulo-pedidos">{sesion.admin ? "Pedidos de la tienda" : "Mis pedidos"}</h2>
      {pedidos.length ? <ul className="lista">{pedidos.map((pedido) => {
        const estado = String(pedido.valores[accion.campo_estado!] ?? "");
        return <li key={pedido.id} data-registro-id={pedido.id}>
          <span className="titulo-fila">{String(pedido.valores[accion.campo_fecha!] ?? "")}
            {sesion.admin && accion.campo_cliente ? ` · ${String(pedido.valores[accion.campo_cliente] ?? "")}` : ""}</span>
          <span className="detalle">{campoTotal
            ? formatearCampo(campoTotal, pedido.valores[campoTotal.id], app.idioma) : ""}</span>
          {sesion.admin && estado !== "Cancelado"
            ? <label className="mover-kanban">Estado
              <select value={estado} data-capacidad="pedido-estado" aria-label="Estado del pedido"
                onChange={(evento) => cambiarEstado(pedido.id, evento.target.value)}>
                {ESTADOS_PEDIDO.map((opcion) => <option key={opcion} value={opcion}>{opcion}</option>)}
              </select></label>
            : <span className="nota" data-estado={estado}>{estado}</span>}
        </li>;
      })}</ul> : <p className="vacio-tabla">Todavía no hay pedidos.</p>}
    </section>}
    {error && <p className="error-formulario" role="alert">{error}</p>}
    {aviso && <p className="aviso-guardado" role="status" data-capacidad="checkout-resultado">{aviso}</p>}
  </div>;
}

function ControlAcceso({ app, accion, sesion, almacen, compacto = false }: {
  app: AppDatos;
  accion: AccionControl;
  sesion: SesionAcceso;
  almacen: Almacen;
  /** En la tapa de la CPU cabe un formulario cada vez: pestañas Entrar / Crear cuenta. */
  compacto?: boolean;
}) {
  const [modo, setModo] = useState<"entrar" | "crear">("entrar");
  const [valores, setValores] = useState<Record<string, string>>({});
  const [contrasena, setContrasena] = useState("");
  const [usuario, setUsuario] = useState("");
  const [claveAcceso, setClaveAcceso] = useState("");
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [ocupado, setOcupado] = useState(false);
  if (accion.tipo !== "acceso-local") return null;
  const modelo = app.modelos.find((item) => item.id === accion.modelo);
  if (!modelo) return <p className="error-formulario" role="alert">El modelo de acceso no existe.</p>;
  const campos = (accion.campos ?? modelo.campos.map((campo) => campo.id))
    .map((id) => modelo.campos.find((campo) => campo.id === id)).filter((campo): campo is CampoModelo => Boolean(campo));
  const campoUsuario = modelo.campos.find((campo) => campo.id === accion.campo_usuario);
  if (!campoUsuario || !campos.some((campo) => campo.id === campoUsuario.id)) {
    return <p className="error-formulario" role="alert">El acceso debe seleccionar su campo de usuario.</p>;
  }
  const accionDatos = accionPersistente({ ...accion, campos: campos.map((campo) => campo.id) });
  const cambiar = (id: string, valor: string) => { setValores((previos) => ({ ...previos, [id]: valor })); setError(""); };
  const registrar = async (evento: React.FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    setOcupado(true);
    setError("");
    const fallo = await almacen.registrar(accionDatos, valores, contrasena);
    setOcupado(false);
    if (fallo) { setError(fallo); return; }
    setValores({});
    setContrasena("");
    setAviso(almacen.conServidor ? "Cuenta creada. Ya puedes iniciar sesión."
      : "Usuario registrado en este navegador.");
  };
  const iniciar = async (evento: React.FormEvent<HTMLFormElement>) => {
    evento.preventDefault();
    setOcupado(true);
    setError("");
    const fallo = await almacen.iniciar(accionDatos, usuario, claveAcceso);
    setOcupado(false);
    if (fallo) { setError(fallo); return; }
    setClaveAcceso("");
    setAviso(almacen.conServidor ? "Sesión iniciada." : "Sesión iniciada en memoria.");
  };
  return <div className="control-accion">
    {sesion ? <div>
      <p className="aviso-guardado" role="status" data-capacidad="acceso-sesion" data-usuario={sesion.usuario}>
        Sesión activa: {sesion.usuario}
      </p>
      <button type="button" className="boton fantasma" data-capacidad="acceso-cierre"
        onClick={async () => { await almacen.cerrar(); setAviso("Sesión cerrada."); setError(""); }}>Cerrar sesión</button>
    </div> : <div className="formularios-acceso" data-modo={compacto ? modo : "ambos"}>
      {compacto && <div className="pestanas-acceso" role="tablist">
        <button type="button" role="tab" aria-selected={modo === "entrar"} onClick={() => setModo("entrar")}>
          Entrar</button>
        <button type="button" role="tab" aria-selected={modo === "crear"} onClick={() => setModo("crear")}>
          {almacen.conServidor ? "Crear cuenta" : "Registrarse"}</button>
      </div>}
      {(!compacto || modo === "crear") && <form className="formulario" data-capacidad="acceso-registro" onSubmit={registrar}>
        <div className="campos-formulario">
          {campos.map((campo) => <label key={campo.id} className={campo.tipo === "area" ? "campo ancho" : "campo"}>
            <span>{campo.etiqueta}</span>
            <ControlCampo campo={campo} valor={valores[campo.id] ?? ""} onChange={(valor) => cambiar(campo.id, valor)} />
          </label>)}
          <label className="campo"><span>Contraseña</span>
            <input type="password" name="contrasena" autoComplete="new-password" required value={contrasena}
              onChange={(evento) => setContrasena(evento.target.value)} />
          </label>
        </div>
        <div className="acciones"><button type="submit" className="boton" disabled={ocupado}>
          {almacen.conServidor ? "Crear cuenta" : "Registrar usuario local"}</button></div>
      </form>}
      {(!compacto || modo === "entrar") && <form className="formulario" data-capacidad="acceso-inicio" onSubmit={iniciar}>
        <div className="campos-formulario">
          <label className="campo"><span>{campoUsuario.etiqueta}</span>
            <input type="text" name="usuario" autoComplete="username" required value={usuario}
              onChange={(evento) => setUsuario(evento.target.value)} />
          </label>
          <label className="campo"><span>Contraseña</span>
            <input type="password" name="contrasena" autoComplete="current-password" required value={claveAcceso}
              onChange={(evento) => setClaveAcceso(evento.target.value)} />
          </label>
        </div>
        <div className="acciones"><button type="submit" className="boton" disabled={ocupado}>
          {almacen.conServidor ? "Iniciar sesión" : "Iniciar sesión local"}</button></div>
      </form>}
    </div>}
    <p className="texto-libre">{almacen.conServidor
      ? "Tu cuenta se guarda en el servidor de esta app, en este equipo."
      : "El acceso es local y la sesión no se guarda."}</p>
    {error && <p className="error-formulario" role="alert">{error}</p>}
    {aviso && <p className="aviso-guardado" role="status">{aviso}</p>}
  </div>;
}

function Panel3D({ bloque, accion, app, sesion, almacen, seleccionado, grabado, onGrabar, tapa }: {
  bloque: Extract<Bloque, { tipo: "panel3d" }>;
  accion: AccionControl | undefined;
  app: AppDatos;
  sesion: SesionAcceso;
  almacen: Almacen;
  seleccionado: boolean;
  grabado: string | null;
  onGrabar: (objeto: string | null) => void;
  tapa: HTMLElement | null;
}) {
  // F4: con escena 3D, el acceso puede grabarse en la tapa de la CPU (vuelo de cámara).
  const objeto = app.objetos3d?.find((candidato) => candidato.id === bloque.objeto);
  const puedeGrabar = Boolean(tapa && objeto?.tipo === "cpu");
  const enTapa = puedeGrabar && grabado === bloque.objeto;
  useEffect(() => {
    if (!enTapa) return;
    const alTeclear = (evento: KeyboardEvent) => { if (evento.key === "Escape") onGrabar(null); };
    window.addEventListener("keydown", alTeclear);
    return () => window.removeEventListener("keydown", alTeclear);
  }, [enTapa, onGrabar]);
  useEffect(() => () => { if (enTapa) onGrabar(null); }, [enTapa, onGrabar]);
  if (!accion || accion.tipo !== "acceso-local") {
    return <p className="error-formulario" role="alert">El panel 3D necesita una acción de acceso local válida.</p>;
  }
  const cabecera = <div className="panel3d-cabecera" aria-hidden="true">
    <span>Módulo de acceso</span><span>{bloque.objeto}</span>
  </div>;
  if (enTapa && tapa) {
    return <>
      <section className="panel3d" data-panel3d data-objeto={bloque.objeto} data-grabado="true"
        aria-label={`Panel de acceso grabado en ${bloque.objeto}`}>
        {cabecera}
        <p className="texto-libre">El acceso está grabado en la tapa de la CPU.</p>
      </section>
      {createPortal(<section className="panel3d panel3d-tapa" data-panel3d data-objeto={bloque.objeto}
        data-accion={accion.id} data-capacidad="acceso-local" data-en-tapa="true"
        aria-label={`Acceso grabado en ${bloque.objeto}`}>
        {cabecera}
        <ControlAcceso app={app} accion={accion} sesion={sesion} almacen={almacen} compacto />
        <button type="button" className="boton fantasma volver-tapa" data-capacidad="panel3d-volver"
          onClick={() => onGrabar(null)}>Volver</button>
      </section>, tapa)}
    </>;
  }
  return <section className="panel3d" data-panel3d data-objeto={bloque.objeto}
    data-accion={accion.id} data-capacidad="acceso-local" data-seleccionado={seleccionado}
    aria-label={`Panel de acceso integrado en ${bloque.objeto}`}>
    {cabecera}
    {puedeGrabar && <button type="button" className="boton grabar-tapa" data-capacidad="panel3d-grabar"
      onClick={() => onGrabar(bloque.objeto)}>Abrir el acceso en la CPU</button>}
    <ControlAcceso app={app} accion={accion} sesion={sesion} almacen={almacen} />
  </section>;
}

function ControlMensajes({ app, accion, almacen }: {
  app: AppDatos;
  accion: AccionControl;
  almacen: Almacen;
}) {
  const [valores, setValores] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  if (accion.tipo !== "mensajes_locales") return null;
  const modelo = app.modelos.find((item) => item.id === accion.modelo);
  if (!modelo) return <p className="error-formulario" role="alert">El modelo de mensajes no existe.</p>;
  const idsCampos = accion.campos ?? [];
  if (!idsCampos.length) return <p className="error-formulario" role="alert">El mensaje debe declarar sus campos.</p>;
  const campos = modelo.campos.filter((campo) => idsCampos.includes(campo.id));
  const avisoDeclarado = accion.aviso?.trim() || "El mensaje se guarda en este navegador; no se envía.";
  const avisoVisible = avisoDeclarado.toLowerCase().includes("no se envía")
    ? avisoDeclarado : avisoDeclarado + " No se envía.";
  return <div className="control-accion">
    <p className="aviso-guardado" role="status" data-capacidad="mensajes-aviso">{avisoVisible}</p>
    <form className="formulario" data-modelo={modelo.id} data-capacidad="mensajes-formulario"
      onSubmit={async (evento) => {
        evento.preventDefault();
        setError("");
        const fallo = await almacen.operar({ tipo: "mensaje", accion: accion.id, valores });
        if (fallo) { setError(fallo); return; }
        setValores({});
        setAviso(almacen.conServidor ? "Mensaje guardado." : "Mensaje guardado en este navegador.");
      }}>
      <div className="campos-formulario">
        {campos.map((campo) => <label key={campo.id} className={campo.tipo === "area" ? "campo ancho" : "campo"}>
          <span>{campo.etiqueta}</span>
          <ControlCampo campo={campo} valor={valores[campo.id] ?? ""}
            onChange={(valor) => { setValores((previos) => ({ ...previos, [campo.id]: valor })); setError(""); }} />
        </label>)}
      </div>
      {error && <p className="error-formulario" role="alert">{error}</p>}
      <div className="acciones"><button type="submit" className="boton">
        {accion.boton_abrir || "Guardar mensaje local"}
      </button></div>
    </form>
    {aviso && <p className="aviso-guardado" role="status">{aviso}</p>}
  </div>;
}

function enlaceValido(url: string) {
  if (!url || /[\s\x00-\x1f\x7f]/.test(url)) return null;
  try {
    const base = typeof location === "undefined" ? "https://localhost/" : location.href;
    const destino = new URL(url, base);
    return ["http:", "https:", "mailto:", "tel:"].includes(destino.protocol) ? destino : null;
  } catch {
    return null;
  }
}

function ControlEnlace({ accion }: { accion: AccionControl }) {
  if (accion.tipo !== "enlace") return null;
  if (!accion.url || !accion.texto) {
    return <p className="error-formulario" role="alert">El enlace debe declarar su texto y su URL.</p>;
  }
  const destino = enlaceValido(accion.url);
  if (!destino) return <p className="error-formulario" role="alert">La URL declarada no es válida o no está permitida.</p>;
  const externo = ["http:", "https:"].includes(destino.protocol)
    && typeof location !== "undefined" && destino.origin !== location.origin;
  return <a className="boton" href={destino.href} data-capacidad="enlace-abrir"
    target={externo ? "_blank" : undefined} rel={externo ? "noopener noreferrer" : undefined}>
    {accion.texto}
  </a>;
}

function Tabla({ bloque, datos, modelos, idioma, nombre }: {
  bloque: Extract<Bloque, { tipo: "tabla" }>;
  datos: AlmacenDatos;
  modelos: Map<string, ModeloDatos>;
  idioma: string;
  nombre: string;
}) {
  const modelo = bloque.modelo ? modelos.get(bloque.modelo) : undefined;
  const registros = modelo ? datos[modelo.id] ?? [] : [];
  const filas = modelo ? registros.map((registro) => bloque.columnas.map((columna) => {
    const campo = modelo.campos.find((definicion) => definicion.id === columna.id)!;
    return formatearCampo(campo, registro.valores[columna.id], idioma);
  })) : (bloque.filas ?? []).map((fila) => bloque.columnas.map((columna) => fila[columna.id]));
  if (!filas.length) return <p className="vacio-tabla">{bloque.vacio}</p>;
  return (
    <div className="tabla-desbordable" role="region" aria-label={nombre} tabIndex={0} data-registros={filas.length}>
      <table>
        <thead><tr>{bloque.columnas.map((columna) => <th key={columna.id} scope="col">{columna.titulo}</th>)}</tr></thead>
        <tbody>{filas.map((fila, indice) => (
          <tr key={modelo ? registros[indice].id : indice}>
            {fila.map((celda, columna) => <td key={bloque.columnas[columna].id}>{celda}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function Grafico({ bloque, datos }: { bloque: Extract<Bloque, { tipo: "grafico" }>; datos: AlmacenDatos }) {
  const puntos = bloque.modelo ? serieGrafica(bloque, datos) : bloque.datos;
  if (!puntos.length) return <p className="vacio-tabla">Aún no hay datos para el gráfico.</p>;
  const colores = ["var(--accent)", "var(--fg)", "var(--muted)", "var(--negativo)"];
  const total = puntos.reduce((suma, punto) => suma + punto.valor, 0);
  const circunferencia = 2 * Math.PI * 72;
  let acumulado = 0;
  const minimo = Math.min(0, ...puntos.map((punto) => punto.valor));
  const maximo = Math.max(0, ...puntos.map((punto) => punto.valor));
  const amplitud = maximo - minimo || 1;
  const y = (valor: number) => 190 - ((valor - minimo) / amplitud) * 145;
  const base = y(0);
  const paso = 520 / puntos.length;
  const trazados = puntos.map((punto, indice) => ({
    ...punto, x: 40 + paso * (indice + 0.5), y: y(punto.valor),
  }));
  return (
    <figure className="grafico">
      {bloque.titulo && <figcaption>{bloque.titulo}</figcaption>}
      {bloque.visualizacion === "anillo" ? (
        total > 0 ? <div className="anillo-contenido">
          <svg viewBox="0 0 220 220" role="img" aria-label={bloque.titulo || "Gráfico de anillo"}>
            <circle cx="110" cy="110" r="72" fill="none" stroke="var(--line)" strokeWidth="28" />
            {puntos.map((punto, indice) => {
              const longitud = (punto.valor / total) * circunferencia;
              const offset = acumulado;
              acumulado += longitud;
              return <circle key={punto.etiqueta} cx="110" cy="110" r="72" fill="none"
                stroke={colores[indice % colores.length]} strokeWidth="28"
                strokeDasharray={`${longitud} ${circunferencia}`} strokeDashoffset={-offset}
                transform="rotate(-90 110 110)" />;
            })}
          </svg>
          <ul className="leyenda-grafico">{puntos.map((punto, indice) => (
            <li key={punto.etiqueta}><span style={{ color: colores[indice % colores.length] }}>●</span>
              {punto.etiqueta}<strong>{punto.valor}</strong></li>
          ))}</ul>
        </div> : <p className="vacio-tabla">Aún no hay valores para el gráfico.</p>
      ) : (
        <svg viewBox="0 0 600 250" role="img" aria-label={bloque.titulo || "Gráfico"}>
          <line x1="35" x2="565" y1={base} y2={base} className="eje-grafico" />
          {bloque.visualizacion === "barras" ? trazados.map((punto) => (
            <g key={punto.etiqueta}>
              <rect x={punto.x - Math.min(24, paso * 0.3)} y={Math.min(base, punto.y)}
                width={Math.min(48, paso * 0.6)} height={Math.max(1, Math.abs(base - punto.y))}
                rx="2" className="barra-grafico" />
              <text x={punto.x} y="225" textAnchor="middle">{punto.etiqueta}</text>
              <text x={punto.x} y={Math.max(22, Math.min(base, punto.y) - 7)} textAnchor="middle">{punto.valor}</text>
            </g>
          )) : (
            <>
              <polyline points={trazados.map((punto) => `${punto.x},${punto.y}`).join(" ")} className="linea-grafico" />
              {trazados.map((punto) => <g key={punto.etiqueta}>
                <circle cx={punto.x} cy={punto.y} r="4" className="punto-grafico" />
                <text x={punto.x} y="225" textAnchor="middle">{punto.etiqueta}</text>
                <text x={punto.x} y={Math.max(22, punto.y - 9)} textAnchor="middle">{punto.valor}</text>
              </g>)}
            </>
          )}
        </svg>
      )}
    </figure>
  );
}

function Progreso({ bloque, datos }: { bloque: Extract<Bloque, { tipo: "progreso" }>; datos: AlmacenDatos }) {
  const valor = bloque.calculo ? calcular(bloque.calculo, datos) : bloque.valor ?? 0;
  const total = bloque.total_calculo ? calcular(bloque.total_calculo, datos) : bloque.total ?? 0;
  const porcentaje = total > 0 ? Math.min(100, Math.max(0, valor / total * 100)) : 0;
  return (
    <div className="progreso">
      <div><span>{bloque.etiqueta}</span><strong>{valor} / {total} {bloque.unidad}</strong></div>
      <progress value={porcentaje} max={100} aria-label={bloque.etiqueta} />
    </div>
  );
}

function Agenda({ bloque, datos, modelos, idioma }: {
  bloque: Extract<Bloque, { tipo: "agenda" }>;
  datos: AlmacenDatos;
  modelos: Map<string, ModeloDatos>;
  idioma: string;
}) {
  const modelo = bloque.modelo ? modelos.get(bloque.modelo) : undefined;
  const eventos = modelo ? (datos[modelo.id] ?? []).flatMap((registro) => {
    const fecha = registro.valores[bloque.campo_fecha!];
    if (typeof fecha !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return [];
    const campoHora = modelo.campos.find((campo) => campo.id === bloque.campo_hora);
    const campoDetalle = modelo.campos.find((campo) => campo.id === bloque.campo_detalle);
    return [{
      id: registro.id,
      fecha,
      hora: campoHora ? String(registro.valores[campoHora.id] ?? "") : "",
      titulo: String(registro.valores[bloque.campo_titulo!] ?? ""),
      detalle: campoDetalle ? formatearCampo(campoDetalle, registro.valores[campoDetalle.id], idioma) : "",
    }];
  }).sort((a, b) => a.fecha.localeCompare(b.fecha) || a.hora.localeCompare(b.hora))
    : (bloque.eventos ?? []).map((evento, indice) => ({ ...evento, id: `estatico-${indice}` }));
  if (!eventos.length) return <p className="vacio-tabla">{bloque.vacio}</p>;
  return <ol className="agenda">{eventos.map((evento) => (
    <li key={evento.id}>
      <time dateTime={`${evento.fecha}${evento.hora ? `T${evento.hora}` : ""}`}>
        {evento.fecha}{evento.hora && ` · ${evento.hora}`}
      </time>
      <span className="titulo-fila">{evento.titulo}</span>
      {evento.detalle && evento.detalle !== "—" && <span className="detalle">{evento.detalle}</span>}
    </li>
  ))}</ol>;
}

function Tablero({ bloque, datos, modelos, idioma, onMover }: {
  bloque: Extract<Bloque, { tipo: "kanban" }>;
  datos: AlmacenDatos;
  modelos: Map<string, ModeloDatos>;
  idioma: string;
  onMover: (registroId: string, columna: string) => void;
}) {
  const modelo = bloque.modelo ? modelos.get(bloque.modelo) : undefined;
  const tarjetas = modelo ? (datos[modelo.id] ?? []).map((registro) => ({
    id: registro.id,
    titulo: String(registro.valores[bloque.campo_titulo!] ?? ""),
    detalle: bloque.campo_detalle
      ? formatearCampo(modelo.campos.find((campo) => campo.id === bloque.campo_detalle)!, registro.valores[bloque.campo_detalle], idioma)
      : "",
    columna: String(registro.valores[bloque.campo_columna!] ?? ""),
  })) : bloque.tarjetas;
  return <div className="kanban">{bloque.columnas.map((columna) => (
    <section className="columna-kanban" key={columna.id}>
      <h2><span>{columna.titulo}</span><strong className="num">
        {tarjetas.filter((tarjeta) => tarjeta.columna === (columna.valor ?? columna.id)).length}
      </strong></h2>
      <ul>{tarjetas.filter((tarjeta) => tarjeta.columna === (columna.valor ?? columna.id)).map((tarjeta) => (
        <li key={tarjeta.id}>
          <span className="titulo-fila">{tarjeta.titulo}</span>
          {tarjeta.detalle && tarjeta.detalle !== "—" && <span className="detalle">{tarjeta.detalle}</span>}
          {modelo ? <label className="mover-kanban">Estado
            <select value={tarjeta.columna} aria-label={`Estado de ${tarjeta.titulo}`}
              onChange={(evento) => onMover(tarjeta.id, evento.target.value)}>
              {bloque.columnas.map((opcion) => <option key={opcion.id} value={opcion.valor ?? opcion.id}>
                {opcion.titulo}
              </option>)}
            </select>
          </label> : <span className="estado-fijo">{columna.titulo}</span>}
        </li>
      ))}</ul>
    </section>
  ))}</div>;
}

function Pantalla({ app, seccion, datos, almacen, sesion, seleccion3d, grabado, onGrabar, tapa }: {
  app: AppDatos;
  seccion: Seccion;
  datos: AlmacenDatos;
  almacen: Almacen;
  sesion: SesionAcceso;
  seleccion3d: string | null;
  grabado: string | null;
  onGrabar: (objeto: string | null) => void;
  tapa: HTMLElement | null;
}) {
  const modelos = new Map(app.modelos.map((modelo) => [modelo.id, modelo]));
  const lista = seccion.bloques.find((bloque) => bloque.tipo === "lista" && bloque.modelo);
  const cuenta = lista?.tipo === "lista" && lista.modelo ? datos[lista.modelo]?.length ?? 0 : null;
  const accionesIntegradas = new Set(seccion.bloques
    .filter((bloque): bloque is Extract<Bloque, { tipo: "panel3d" }> => bloque.tipo === "panel3d")
    .map((bloque) => bloque.accion));
  const acciones: AccionControl[] = (app.acciones ?? []).filter((accion) =>
    accion.pantalla === seccion.id && !accionesIntegradas.has(accion.id));
  return (
    <main className="contenido" data-pantalla={seccion.id}>
      <div className="fila-titulo">
        <div><span className="seccion-indice">{String(app.secciones.indexOf(seccion) + 1).padStart(2, "0")}</span>
          <h1>{seccion.titulo}</h1></div>
        {cuenta !== null && <span className="cuenta num">{cuenta} registros</span>}
      </div>
      {seccion.bloques.map((bloque, indice) => {
        const modelo = "modelo" in bloque && bloque.modelo ? modelos.get(bloque.modelo) : undefined;
        let contenido;
        if (bloque.tipo === "estadisticas") contenido = <Estadisticas bloque={bloque} datos={datos} idioma={app.idioma} />;
        else if (bloque.tipo === "texto") contenido = <p className="texto-libre">{bloque.texto}</p>;
        else if (bloque.tipo === "lista") contenido = <Lista bloque={bloque} datos={datos} modelos={modelos} idioma={app.idioma} />;
        else if (bloque.tipo === "formulario" && modelo && almacen.conServidor && !sesion?.admin
          && app.acciones?.some((accion) => accion.tipo === "crud" && accion.solo_admin && accion.modelo === modelo.id)) {
          contenido = null;  // el catálogo lo administra la cuenta administradora
        }
        else if (bloque.tipo === "formulario" && modelo) contenido = <Formulario bloque={bloque} modelo={modelo}
          onGuardar={async (valores) => {
            const error = validarValores(modelo, valores, datos);
            if (error) return error;
            return almacen.operar({ tipo: "agregar", modelo: modelo.id, valores });
          }} />;
        else if (bloque.tipo === "tabla") contenido = <Tabla bloque={bloque} datos={datos} modelos={modelos} idioma={app.idioma} nombre={seccion.titulo} />;
        else if (bloque.tipo === "grafico") contenido = <Grafico bloque={bloque} datos={datos} />;
        else if (bloque.tipo === "progreso") contenido = <Progreso bloque={bloque} datos={datos} />;
        else if (bloque.tipo === "agenda") contenido = <Agenda bloque={bloque} datos={datos} modelos={modelos} idioma={app.idioma} />;
        else if (bloque.tipo === "kanban") contenido = <Tablero bloque={bloque} datos={datos} modelos={modelos} idioma={app.idioma}
          onMover={(registroId, columna) => {
            if (modelo) void almacen.operar({ tipo: "mover", modelo: modelo.id, registro: registroId, valor: columna });
          }} />;
        else if (bloque.tipo === "panel3d") contenido = <Panel3D bloque={bloque}
          accion={app.acciones?.find((accion) => accion.id === bloque.accion)} app={app}
          sesion={sesion} almacen={almacen} seleccionado={seleccion3d === bloque.objeto}
          grabado={grabado} onGrabar={onGrabar} tapa={tapa} />;
        return <div key={indice} className={`bloque-app bloque-${bloque.tipo}`}
          data-bloque={`${seccion.id}-${indice}`} data-tipo={bloque.tipo}>{contenido}</div>;
      })}
      {acciones.map((accion) => <section key={accion.id} className="bloque-app bloque-accion"
        data-accion={accion.id} data-capacidad={accion.tipo} aria-label={`Acción ${accion.tipo}`}>
        {accion.tipo === "crud" && <ControlCrud app={app} accion={accion} datos={datos} almacen={almacen}
          sesion={sesion} />}
        {accion.tipo === "busqueda" && <ControlBusqueda app={app} accion={accion} datos={datos} />}
        {accion.tipo === "carrito" && <ControlCarrito app={app} accion={accion} datos={datos} almacen={almacen} />}
        {accion.tipo === "checkout" && <ControlCheckout app={app} accion={accion} datos={datos}
          almacen={almacen} sesion={sesion} />}
        {accion.tipo === "acceso-local" && <ControlAcceso app={app} accion={accion} sesion={sesion}
          almacen={almacen} />}
        {accion.tipo === "mensajes_locales" && <ControlMensajes app={app} accion={accion} almacen={almacen} />}
        {accion.tipo === "enlace" && <ControlEnlace accion={accion} />}
      </section>)}
    </main>
  );
}

export default function Cascaron({ app, seleccion3d, onSeleccionar3d, grabado = null,
  onGrabar = () => undefined, tapa = null }: {
  app: AppDatos;
  seleccion3d: string | null;
  onSeleccionar3d: (id: string) => void;
  grabado?: string | null;
  onGrabar?: (objeto: string | null) => void;
  tapa?: HTMLElement | null;
}) {
  const [activa, setActiva] = useState(app.secciones[0]?.id);
  const { datos, error, almacen, sesion } = useAlmacen(app);
  const seccion = app.secciones.find((pantalla) => pantalla.id === activa) ?? app.secciones[0];
  const panel = seccion?.bloques.find((bloque): bloque is Extract<Bloque, { tipo: "panel3d" }> =>
    bloque.tipo === "panel3d");
  useEffect(() => {
    if (panel) onSeleccionar3d(panel.objeto);
  }, [activa, panel, onSeleccionar3d]);
  const lateral = app.navegacion === "lateral";
  const paleta = app.direccion_visual.paleta;
  const estilo = {
    "--fondo": paleta.fondo,
    "--fg": paleta.texto,
    "--muted": paleta.muted,
    "--line": paleta.linea,
    "--accent": paleta.acento,
    "--accent-fg": paleta.acento_fg,
    "--negativo": paleta.negativo,
    "--radio": app.direccion_visual.forma === "angular" ? "2px" : "10px",
    "--espacio-bloque": app.direccion_visual.densidad === "compacta" ? "14px"
      : app.direccion_visual.densidad === "amplia" ? "30px" : "22px",
  } as CSSProperties;
  const nav = app.secciones.map((pantalla, indice) => (
    <a key={pantalla.id} href="#" aria-current={pantalla.id === seccion?.id ? "page" : undefined}
      onClick={(evento) => { evento.preventDefault(); setActiva(pantalla.id); }}>
      <span className="nav-indice num">{String(indice + 1).padStart(2, "0")}</span>{pantalla.titulo}
    </a>
  ));
  return (
    <div className="raiz-app" data-nav={app.navegacion} data-cabecera={app.direccion_visual.cabecera}
      data-forma={app.direccion_visual.forma} data-densidad={app.direccion_visual.densidad} style={estilo}>
      <div className="ventana">
        <header className="cabecera">
          <div className="marca">
            <span className="monograma" aria-hidden="true">{app.titulo.trim().charAt(0).toUpperCase()}</span>
            <div><strong>{app.titulo}</strong><span>{app.descripcion}</span></div>
          </div>
          {!lateral && <nav className="secciones-top" aria-label="Secciones">{nav}</nav>}
        </header>
        {error && <div className="aviso-datos" role="alert">{error}</div>}
        <div className="cuerpo">
          {lateral && <nav className="lateral" aria-label="Secciones">{nav}</nav>}
          {seccion && <Pantalla key={seccion.id} app={app} seccion={seccion} datos={datos}
            almacen={almacen} sesion={sesion} seleccion3d={seleccion3d}
            grabado={grabado} onGrabar={onGrabar} tapa={tapa} />}
        </div>
      </div>
    </div>
  );
}
