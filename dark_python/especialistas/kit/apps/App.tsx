import { useEffect, useState } from "react";
import appDatos from "./app.json";
import Fondo from "./kit/Fondo";
import Cascaron from "./kit/Cascaron";
import { esquemaSegunFondo, type AppDatos } from "./kit/datos";
import "./kit/tokens.css";
import "./kit/fuentes.css";

const app = appDatos as unknown as AppDatos;

export default function App() {
  const [seleccion3d, setSeleccion3d] = useState<string | null>(null);
  // F4: objeto en cuya tapa está grabado el acceso, el elemento DOM de esa tapa y si
  // la escena 3D está lista para recibirlo (sin WebGL, el acceso sigue en la página).
  const [grabado, setGrabado] = useState<string | null>(null);
  const [tapa] = useState(() => {
    const elemento = document.createElement("div");
    elemento.className = "tapa-3d";
    return elemento;
  });
  const [escenaLista, setEscenaLista] = useState(false);
  const objetos3d = app.objetos3d ?? [];
  useEffect(() => {
    document.body.dataset.grabado = String(Boolean(grabado));
  }, [grabado]);
  useEffect(() => {
    const paleta = app.direccion_visual.paleta;
    document.body.dataset.p = app.personalidad;
    document.body.style.background = paleta.fondo;
    document.documentElement.style.setProperty("--esquema", esquemaSegunFondo(paleta.fondo));
    document.body.style.setProperty("--fondo-estatico",
      `radial-gradient(circle at 30% 20%, color-mix(in srgb, ${paleta.acento} 8%, ${paleta.fondo}), ${paleta.fondo} 70%)`);
    for (const [nombre, valor] of Object.entries({
      "--fondo": paleta.fondo,
      "--fg": paleta.texto,
      "--muted": paleta.muted,
      "--line": paleta.linea,
      "--acento": paleta.acento,
      "--acento-fg": paleta.acento_fg,
      "--negativo": paleta.negativo,
    })) document.documentElement.style.setProperty(nombre, valor);
  }, [app.personalidad, app.direccion_visual]);

  return (
    <>
      {app.fondo3d && <Fondo paleta={app.direccion_visual.paleta} objetos={objetos3d}
        seleccion={seleccion3d} onSeleccionar={setSeleccion3d}
        grabado={grabado} tapa={tapa} onListo={setEscenaLista} />}
      <Cascaron app={app} seleccion3d={seleccion3d} onSeleccionar3d={setSeleccion3d}
        grabado={grabado} onGrabar={setGrabado} tapa={app.fondo3d && escenaLista ? tapa : null} />
    </>
  );
}
