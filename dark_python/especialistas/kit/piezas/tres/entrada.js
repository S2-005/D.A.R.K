// Entrada del paquete 3D de las piezas (script clásico para file://): expone window.DARK_TRES.
// Desde prototipos/coder-piezas, con three@0.170.0 resoluble por NODE_PATH:
//   npx esbuild@0.24.0 tres/entrada.js --bundle --minify --format=iife --legal-comments=eof --outfile=tres/tres.min.js
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { crearMateriales } from "../../../dark_python/especialistas/kit/figuras/materiales.js";
import { crearGestorFiguras } from "../../../dark_python/especialistas/kit/figuras/runtime.js";
import { crearEscenaFigura } from "./escena.js";

window.DARK_TRES = { THREE, EffectComposer, RenderPass, UnrealBloomPass, OutputPass, crearMateriales, crearGestorFiguras, crearEscenaFigura };
