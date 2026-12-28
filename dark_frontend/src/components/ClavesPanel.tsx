import { useState } from "react";
import type { ClavesData } from "@/lib/dark-state";
import { tr } from "@/lib/idioma/idioma";

/**
 * Sección «Claves» del Centro (P3). El único lugar donde se tocan secretos.
 *
 * Nunca se muestra el valor de una clave guardada: solo si existe y cuándo se
 * guardó. Al guardar, el valor viaja una vez al Núcleo (WebSocket local) y se borra
 * del estado de esta pantalla de inmediato.
 */
type EnviarConfig = (
  operacion: string,
  extra?: Record<string, unknown>,
) => boolean;

function fechaLegible(iso: string): string {
  return iso ? iso.slice(0, 10) : "";
}

export function ClavesPanel({
  datos,
  onConfig,
}: {
  datos: ClavesData;
  onConfig: EnviarConfig;
}) {
  const [editando, setEditando] = useState<string | null>(null);
  const [valor, setValor] = useState("");
  const [aBorrar, setABorrar] = useState<string | null>(null);
  const [propio, setPropio] = useState("");
  const [borrarOrigen, setBorrarOrigen] = useState(false);
  const [reemplazar, setReemplazar] = useState(false);
  const [acepta, setAcepta] = useState(false);

  const cancelar = () => {
    setEditando(null);
    setValor("");
    setPropio("");
  };

  const guardar = (proveedor: string) => {
    // Enviada, no se queda en pantalla. Si no salió (sin conexión), no se le hace escribirla otra vez.
    if (onConfig("clave_guardar", { datos: { proveedor, valor } })) cancelar();
  };

  const migracion = datos.migracion;

  return (
    <div className="dark-biblioteca">
      <div className="dark-biblioteca-cabecera">
        <h4 className="dark-biblioteca-titulo">{tr("Claves")}</h4>
        <button
          className="dark-sitios-cerrar"
          onClick={() => onConfig("clave_revisar")}
          type="button"
        >
          {tr("Importar claves anteriores")}
        </button>
      </div>

      <p className="dark-capacidades-datos">
        {tr("Las claves van al almacén seguro de Windows, no a un archivo mío, y aquí nunca se muestran: solo le digo si existen. Para conseguir una, pulse «Conseguir clave» y le abro la página de su proveedor.")}
      </p>
      {!datos.disponible && (
        <p className="dark-sitios-aviso" role="alert">
          {tr("El almacén seguro de Windows no responde, así que no puedo guardar ninguna clave.")}
        </p>
      )}

      {migracion && (
        <div className="dark-biblioteca-revision" role="group" aria-label={tr("Importar claves")}>
          {!migracion.existe || migracion.entradas.length === 0 ? (
            <p>
              {tr("No encontré claves anteriores que importar.")}
              {migracion.entorno &&
                tr(" Su sistema ya tiene una clave propia (DARK_CHAT_API_KEY): no la toco desde aquí.")}
            </p>
          ) : (
            <>
              <p>
                {tr("Encontré estas claves en")} <strong>{migracion.archivo}</strong>
                {tr(". Las copio al almacén seguro de Windows y compruebo que se leen de vuelta.")}
              </p>
              <ul className="dark-biblioteca-lista">
                {migracion.entradas.map((e) => (
                  <li className="dark-biblioteca-fila" key={e.id}>
                    <span>
                      {e.nombre}
                      {e.proveedor && ` (${e.proveedor})`}
                    </span>
                    <span className="dark-capacidades-datos">
                      {e.yaGuardada && !reemplazar
                        ? tr("ya hay una guardada: no se cambia")
                        : tr("se importará")}
                    </span>
                  </li>
                ))}
              </ul>
              <label className="dark-rostro-check">
                <input
                  checked={acepta}
                  onChange={(ev) => setAcepta(ev.target.checked)}
                  type="checkbox"
                />
                <span>{tr("Autorizo pasar estas claves al almacén seguro de Windows.")}</span>
              </label>
              <label className="dark-rostro-check">
                <input
                  checked={reemplazar}
                  onChange={(ev) => setReemplazar(ev.target.checked)}
                  type="checkbox"
                />
                <span>
                  {tr("Reemplazar las claves ya guardadas por las del archivo (si un proveedor rechaza la suya).")}
                </span>
              </label>
              <label className="dark-rostro-check">
                <input
                  checked={borrarOrigen}
                  onChange={(ev) => setBorrarOrigen(ev.target.checked)}
                  type="checkbox"
                />
                <span>{tr("Después, quitar las claves del archivo (queda solo una referencia).")}</span>
              </label>
              <div className="dark-sitios-acciones">
                <button
                  className="dark-sitios-guardar"
                  disabled={!acepta}
                  onClick={() =>
                    onConfig("clave_migrar", { datos: { aceptado: acepta, borrarOrigen, reemplazar } })
                  }
                  type="button"
                >
                  {tr("Importar")}
                </button>
                <button
                  className="dark-sitios-cerrar"
                  onClick={() => onConfig("bib_limpiar")}
                  type="button"
                >
                  {tr("Ahora no")}
                </button>
              </div>
            </>
          )}
        </div>
      )}

      {datos.grupos.map((grupo) => {
        const filas = datos.proveedores.filter((p) => p.grupo === grupo.id);
        if (filas.length === 0) return null;
        return (
          <section className="dark-claves-grupo" key={grupo.id}>
            <h5 className="dark-biblioteca-titulo">{grupo.titulo}</h5>
            <ul className="dark-biblioteca-lista">
        {filas.map((p) => (
          <li className="dark-biblioteca-fila dark-claves-fila" key={p.id}>
            <div className="dark-claves-linea">
              <strong>{p.nombre}</strong>
              <span className="dark-capacidades-datos">
                {p.guardada
                  ? `${tr("guardada")}${p.escritaEn ? tr(" el {0}", fechaLegible(p.escritaEn)) : ""}`
                  : tr("sin clave")}
              </span>
              {editando !== p.id && aBorrar !== p.id && (
                <span className="dark-claves-acciones">
                  <button
                    className="dark-sitios-cerrar"
                    disabled={!datos.disponible}
                    onClick={() => {
                      setEditando(p.id);
                      setValor("");
                    }}
                    type="button"
                  >
                    {p.guardada ? tr("Reemplazar") : tr("Agregar clave")}
                  </button>
                  {p.tieneEnlace && !p.guardada && (
                    <button
                      className="dark-sitios-cerrar"
                      onClick={() => onConfig("proveedor_abrir", { datos: { proveedor: p.id } })}
                      type="button"
                    >
                      {tr("Conseguir clave")}
                    </button>
                  )}
                  {p.guardada && (
                    <button
                      className="dark-sitios-cerrar"
                      onClick={() => setABorrar(p.id)}
                      type="button"
                    >
                      {tr("Borrar")}
                    </button>
                  )}
                </span>
              )}
            </div>
            {p.aviso && <p className="dark-capacidades-datos">{p.aviso}</p>}
            {editando === p.id && (
              <form
                className="dark-claves-formulario"
                onSubmit={(ev) => {
                  ev.preventDefault();
                  guardar(p.id);
                }}
              >
                <label>
                  {tr("Clave de {0}", p.nombre)}
                  <input
                    aria-label={tr("Clave de {0}", p.nombre)}
                    autoComplete="off"
                    autoFocus
                    onChange={(ev) => setValor(ev.target.value)}
                    spellCheck={false}
                    type="password"
                    value={valor}
                  />
                </label>
                <div className="dark-sitios-acciones">
                  <button className="dark-sitios-guardar" disabled={!valor.trim()} type="submit">
                    {tr("Guardar")}
                  </button>
                  <button className="dark-sitios-cerrar" onClick={cancelar} type="button">
                    {tr("Cancelar")}
                  </button>
                </div>
              </form>
            )}
            {aBorrar === p.id && (
              <div className="dark-biblioteca-confirmar" role="alertdialog">
                <p>
                  {tr("¿Borro la clave de {0}? Lo que dependa de ella dejará de estar disponible.", p.nombre)}
                </p>
                <div className="dark-sitios-acciones">
                  <button
                    className="dark-sitios-guardar"
                    onClick={() => {
                      onConfig("clave_borrar", { datos: { proveedor: p.id, confirmado: true } });
                      setABorrar(null);
                    }}
                    type="button"
                  >
                    {tr("Sí, borrar")}
                  </button>
                  <button
                    className="dark-sitios-cerrar"
                    onClick={() => setABorrar(null)}
                    type="button"
                  >
                    {tr("Cancelar")}
                  </button>
                </div>
              </div>
            )}
          </li>
        ))}
            </ul>
          </section>
        );
      })}

      <form
        className="dark-claves-formulario"
        onSubmit={(ev) => {
          ev.preventDefault();
          if (propio.trim()) {
            setEditando(propio.trim().toLowerCase());
            setValor("");
          }
        }}
      >
        <label>
          {tr("Otro proveedor (un nombre corto, por ejemplo «mi-proveedor»)")}
          <input
            autoComplete="off"
            onChange={(ev) => setPropio(ev.target.value)}
            spellCheck={false}
            type="text"
            value={propio}
          />
        </label>
        <button className="dark-sitios-cerrar" disabled={!propio.trim()} type="submit">
          {tr("Agregar clave de otro proveedor")}
        </button>
      </form>
      {editando && !datos.proveedores.some((p) => p.id === editando) && (
        <form
          className="dark-claves-formulario"
          onSubmit={(ev) => {
            ev.preventDefault();
            guardar(editando);
          }}
        >
          <label>
            {tr("Clave de {0}", editando)}
            <input
              aria-label={tr("Clave de {0}", editando)}
              autoComplete="off"
              autoFocus
              onChange={(ev) => setValor(ev.target.value)}
              spellCheck={false}
              type="password"
              value={valor}
            />
          </label>
          <div className="dark-sitios-acciones">
            <button className="dark-sitios-guardar" disabled={!valor.trim()} type="submit">
              {tr("Guardar")}
            </button>
            <button className="dark-sitios-cerrar" onClick={cancelar} type="button">
              {tr("Cancelar")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
