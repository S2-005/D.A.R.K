// Herramienta de una sola vuelta: abre una ventana oculta de Electron, carga
// una URL (file:// o http://), captura la pantalla a los anchos que se le
// pidan y recoge los errores de consola. No es la app de D.A.R.K.: se invoca
// como `electron capturar.js <trabajo.json> <resultado.json>` desde Python
// (ver especialistas/revisor_visual.py), vive y muere con esa sola llamada.
//
// trabajo.json: {"capturas": [{"url": "...", "ancho": 1440, "alto": 900, "salida": "....png"}, ...],
//                "espera_ms": 900, "app": {...}, "url": "http://..."}
// resultado.json: {"ok": true, "capturas": [{"salida": "...", "ok": true,
//                  "consola": [{"nivel": "error", "mensaje": "..."}], "error": null}],
//                  "funcional": {"ok": true, "comprobaciones": {...}, "hallazgos": []}}

const { app, BrowserWindow } = require("electron");
const fs = require("fs");

const [, , rutaTrabajo, rutaResultado] = process.argv;
let contadorParticion = 0;

function nuevaParticion() {
  return `dark-revision-${process.pid}-${Date.now()}-${contadorParticion++}`;
}

function leerJson(ruta) {
  return JSON.parse(fs.readFileSync(ruta, "utf-8"));
}

function escribirJson(ruta, datos) {
  fs.writeFileSync(ruta, JSON.stringify(datos, null, 1), "utf-8");
}

function coberturaVacia() {
  return {
    formulario: { declarada: false, comprobada: false },
    crud: { declarada: false, comprobada: false },
    busqueda: { declarada: false, comprobada: false },
    carrito: { declarada: false, comprobada: false },
    checkout: { declarada: false, comprobada: false },
    "acceso-local": { declarada: false, comprobada: false },
    mensajes_locales: { declarada: false, comprobada: false },
    enlace: { declarada: false, comprobada: false },
    objetos3d: { declarada: false, comprobada: false },
    panel3d: { declarada: false, comprobada: false },
  };
}

function coberturaDeclarada(app) {
  const cobertura = coberturaVacia();
  cobertura.formulario.declarada = (app.secciones || []).some((seccion) =>
    (seccion.bloques || []).some((bloque) => bloque.tipo === "formulario"));
  cobertura.objetos3d.declarada = Array.isArray(app.objetos3d) && app.objetos3d.length > 0;
  cobertura.panel3d.declarada = (app.secciones || []).some((seccion) =>
    (seccion.bloques || []).some((bloque) => bloque.tipo === "panel3d"));
  for (const accion of app.acciones || []) {
    if (Object.hasOwn(cobertura, accion.tipo)) cobertura[accion.tipo].declarada = true;
  }
  return cobertura;
}

// «show: true» en esta máquina rompe la composición de Chromium
// («UnknownVizError» / «Current display surface not available»), con o sin
// posición fuera de pantalla: medido el 26-11-2026. Y «show: false» no hace
// correr requestAnimationFrame, así que una animación de entrada (el título
// revuelto de la web inmersiva) se queda congelada en su primer cuadro para
// siempre. En vez de pelear con el compositor, se resuelve a mano cualquier
// animación conocida justo antes de capturar.
const JS_ASENTAR_ANIMACIONES = `
  document.querySelectorAll('[data-revuelve]').forEach((el) => {
    if (el._raf) cancelAnimationFrame(el._raf);
    if (el.dataset.final) el.innerHTML = el.dataset.final;
  });
  window.dispatchEvent(new Event('dark:asentar-3d'));
`;

const JS_COMPROBACIONES = `
  (() => {
    const hallazgos = [];
    const canales = (s) => (s.match(/[\\d.]+/g) || []).map(Number);
    const mezclar = (frente, fondo, alfa) => frente.map((v, i) => v * alfa + fondo[i] * (1 - alfa));
    const relacion = (fg, bg) => {
      if (fg.length < 3 || bg.length < 3) return null;
      const lum = (c) => c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; })
        .reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
      const x = lum(fg), y = lum(bg);
      return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
    };
    const fondoOpaco = (e) => {
      const capas = [];
      let opacidad = 1;
      for (let actual = e; actual; actual = actual.parentElement) {
        const estilo = getComputedStyle(actual);
        opacidad *= Number(estilo.opacity);
        const color = canales(estilo.backgroundColor);
        if (color.length < 3) continue;
        const alfa = (color[3] ?? 1) * opacidad;
        if (alfa <= 0) continue;
        capas.push({ color: color.slice(0, 3), alfa });
        if (alfa >= 1) break;
      }
      let fondo = [255, 255, 255];
      for (let i = capas.length - 1; i >= 0; i--) fondo = mezclar(capas[i].color, fondo, capas[i].alfa);
      return fondo;
    };
    const colorVisible = (e, fondo) => {
      const color = canales(getComputedStyle(e).color);
      if (color.length < 3) return null;
      let alfa = color[3] ?? 1;
      for (let actual = e; actual; actual = actual.parentElement) {
        alfa *= Number(getComputedStyle(actual).opacity);
      }
      return mezclar(color.slice(0, 3), fondo, alfa);
    };
    if (document.documentElement.scrollWidth > innerWidth + 1)
      hallazgos.push('desbordamiento horizontal');
    const rotas = [...document.images].filter(i => i.complete && i.naturalWidth === 0);
    if (rotas.length) hallazgos.push(rotas.length + ' imagen(es) rota(s)');
    const enScrollHorizontal = (e) => {
      for (let actual = e.parentElement; actual && actual !== document.body; actual = actual.parentElement) {
        const estilo = getComputedStyle(actual);
        if ((estilo.overflowX === 'auto' || estilo.overflowX === 'scroll')
            && actual.scrollWidth > actual.clientWidth + 1) return true;
      }
      return false;
    };
    const fuera = [...document.querySelectorAll('body *')].filter(e => {
      const r = e.getBoundingClientRect(), estilo = getComputedStyle(e);
      return r.width > 0 && r.height > 0 && !enScrollHorizontal(e) &&
        (r.right < -1 || r.left > innerWidth + 1 ||
          ((estilo.position === 'fixed' || estilo.position === 'sticky') &&
            (r.bottom < -1 || r.top > innerHeight + 1)));
    });
    if (fuera.length) hallazgos.push(fuera.length + ' elemento(s) fuera del ancho visible');
    let bajoContraste = 0;
    for (const e of document.querySelectorAll('body *')) {
      if (!e.textContent.trim() || e.children.length > 0) continue;
      const s = getComputedStyle(e), fondo = fondoOpaco(e);
      const ratio = relacion(colorVisible(e, fondo), fondo);
      const grande = parseFloat(s.fontSize) >= 24 ||
        (s.fontWeight >= 600 && parseFloat(s.fontSize) >= 18.7);
      if (ratio !== null && ratio < (grande ? 3 : 4.5) && s.fontSize !== '0px') bajoContraste++;
    }
    if (bajoContraste) hallazgos.push(bajoContraste + ' elemento(s) de texto con contraste menor a 4.5:1');
    return { hallazgos, desbordamiento_horizontal: document.documentElement.scrollWidth > innerWidth + 1,
      imagenes_rotas: rotas.length, elementos_fuera: fuera.length, textos_bajo_contraste: bajoContraste };
  })()
`;

function codigoGeneradorNumerico() {
  return `const generarNumero = (campo) => {
    const minimo = Number.isFinite(campo.min) ? campo.min : null;
    const maximo = Number.isFinite(campo.max) ? campo.max : null;
    const decimalesDe = (numero) => {
      const texto = String(numero).toLowerCase();
      if (!texto.includes('e')) return texto.split('.')[1]?.length ?? 0;
      const [coeficiente, exponente] = texto.split('e');
      return Math.max(0, (coeficiente.split('.')[1]?.length ?? 0) - Number(exponente));
    };
    const valido = (valor) => Number.isFinite(valor)
      && (minimo === null || valor >= minimo) && (maximo === null || valor <= maximo)
      && (!campo.entero || Number.isInteger(valor))
      && (campo.decimales === undefined || decimalesDe(valor) <= campo.decimales);
    let base = 1;
    if (minimo !== null && maximo !== null) base = minimo / 2 + maximo / 2;
    else if (minimo !== null) base = Math.max(minimo, 1);
    else if (maximo !== null) base = Math.min(maximo, 1);
    if (!campo.entero && campo.decimales === undefined) {
      if (valido(base)) return base;
      throw new Error('no hay valor numérico representable para el campo ' + campo.id);
    }
    const precision = campo.entero ? 0 : campo.decimales;
    if (!Number.isSafeInteger(precision) || precision < 0 || precision > 6) {
      throw new Error('el campo ' + campo.id + ' declara una precisión no válida');
    }
    const candidatos = [base, minimo, maximo];
    for (const valor of [base, minimo, maximo]) {
      if (valor !== null && Number.isFinite(valor)) candidatos.push(Number(valor.toFixed(precision)));
    }
    if (campo.entero) {
      if (minimo !== null) candidatos.push(Math.ceil(minimo));
      if (maximo !== null) candidatos.push(Math.floor(maximo));
    }
    for (const valor of candidatos) {
      if (valor !== null && valido(valor)) return valor;
    }
    throw new Error('no hay valor numérico representable para el campo ' + campo.id
      + ' con sus límites y precisiones');
  };`;
}

function codigoSondaInicial(app) {
  const appJson = JSON.stringify(app).replace(/</g, "\\u003c");
  return `(async () => {
    const app = ${appJson};
    const esperar = (ms) => new Promise((resuelve) => setTimeout(resuelve, ms));
    const irA = async (indice) => {
      const enlace = document.querySelectorAll('nav a')[indice];
      if (!enlace) throw new Error('no encontré la navegación de la pantalla ' + indice);
      enlace.click();
      await esperar(60);
    };
    const base = {
      ok: false, aplicado: false, modelo: null, campo_marca: null, valores: {},
      creado_id: null, registros_antes: 0, registros_despues: 0, formularios: [],
      indicadores_comprobados: 0, hallazgos: [], cobertura: ${JSON.stringify(coberturaDeclarada(app))},
      comprobaciones: { formulario: false, almacenamiento: false, recarga: false,
        recuperacion: false, registro_visible: false, indicadores: false }
    };
    const fallar = (mensaje) => { base.hallazgos.push(mensaje); return base; };
    const datosSemilla = () => Object.fromEntries(app.modelos.map((modelo) => [modelo.id,
      modelo.registros.map((registro, indice) => ({
        id: 'inicial-' + modelo.id + '-' + (indice + 1), valores: registro.valores,
      }))]));
    const leerDatos = () => {
      const crudo = localStorage.getItem(app.clave_almacenamiento);
      return crudo ? { ...datosSemilla(), ...JSON.parse(crudo) } : datosSemilla();
    };
    ${codigoGeneradorNumerico()}
    const generarValores = (modelo, campos, marca) => {
      const valores = {};
      const datos = leerDatos();
      for (const campo of campos) {
        if (campo.tipo === 'texto' || campo.tipo === 'area') {
          valores[campo.id] = (marca + ' ' + campo.id).slice(0, 160);
        } else if (campo.tipo === 'numero') valores[campo.id] = generarNumero(campo);
        else if (campo.tipo === 'fecha') valores[campo.id] = '2026-11-27';
        else if (campo.tipo === 'seleccion') {
          if (!campo.opciones || !campo.opciones.length) throw new Error('el campo de selección no tiene opciones');
          valores[campo.id] = campo.opciones[0];
        } else if (campo.tipo === 'referencia') {
          const referidos = datos[campo.modelo] || [];
          if (!referidos.length) throw new Error('no hay datos para la referencia ' + campo.id);
          valores[campo.id] = referidos[0].id;
        }
      }
      return valores;
    };
    const objetivos = app.secciones.flatMap((seccion, indiceSeccion) => seccion.bloques
      .map((bloque, indiceBloque) => ({ seccion, indiceSeccion, bloque, indiceBloque }))
      .filter((objetivo) => objetivo.bloque.tipo === 'formulario'));
    if (!objetivos.length) {
      base.ok = !Object.values(base.cobertura).some((capacidad) => capacidad.declarada);
      if (base.ok) base.motivo = 'la app no declara capacidades dinámicas';
      return base;
    }
    for (const objetivo of objetivos) {
      const { seccion, indiceSeccion, bloque, indiceBloque } = objetivo;
      const modelo = app.modelos.find((item) => item.id === bloque.modelo);
      if (!modelo || !app.persistencia) return fallar('el formulario de ' + seccion.id + ' no tiene un modelo persistente');
      const campos = bloque.campos.map((id) => modelo.campos.find((campo) => campo.id === id));
      if (campos.some((campo) => !campo)) return fallar('el formulario de ' + seccion.id + ' apunta a un campo inexistente');
      try {
        const textos = campos.filter((campo) => campo.tipo === 'texto' || campo.tipo === 'area');
        const preferidos = [];
        for (const otra of app.secciones) {
          for (const otro of otra.bloques) {
            if (otro.modelo !== modelo.id) continue;
            if ((otro.tipo === 'lista' || otro.tipo === 'agenda' || otro.tipo === 'kanban')
                && textos.some((campo) => campo.id === otro.campo_titulo)) preferidos.push(otro.campo_titulo);
            if (otro.tipo === 'tabla') {
              for (const columna of otro.columnas) {
                if (textos.some((campo) => campo.id === columna.id)) preferidos.push(columna.id);
              }
            }
          }
        }
        const campoMarca = preferidos[0] || (textos[0] && textos[0].id) || null;
        const marca = 'Prueba D.A.R.K ' + Date.now() + ' ' + modelo.id;
        const valores = generarValores(modelo, campos, marca);
        await irA(indiceSeccion);
        const selectorBloque = 'main [data-bloque="' + seccion.id + '-' + indiceBloque + '"]';
        let contenedor = document.querySelector(selectorBloque);
        if (!contenedor || !contenedor.matches('[data-tipo="formulario"]')) {
          contenedor = [...document.querySelectorAll('main [data-tipo="formulario"]')]
            .find((nodo) => !nodo.closest('[hidden]'));
        }
        const abrir = contenedor && contenedor.querySelector('button.boton');
        if (!abrir) throw new Error('no apareció el botón del formulario');
        abrir.click();
        await esperar(60);
        const formulario = [...document.querySelectorAll('form[data-modelo]')]
          .find((nodo) => nodo.dataset.modelo === modelo.id && !nodo.closest('[hidden]'));
        if (!formulario) throw new Error('no se abrió el formulario esperado');
        for (const campo of campos) {
          const control = formulario.elements.namedItem(campo.id);
          if (!control) throw new Error('falta el control del campo ' + campo.id);
          const prototipo = control.tagName === 'SELECT' ? HTMLSelectElement.prototype
            : control.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(prototipo, 'value').set.call(control, String(valores[campo.id]));
          control.dispatchEvent(new Event('input', { bubbles: true }));
          control.dispatchEvent(new Event('change', { bubbles: true }));
        }
        await esperar(60);
        const antes = leerDatos()[modelo.id] || [];
        const idsAntes = new Set(antes.map((registro) => registro.id));
        formulario.requestSubmit();
        await esperar(100);
        const crudo = localStorage.getItem(app.clave_almacenamiento);
        if (!crudo) throw new Error('el formulario no escribió datos en localStorage');
        const guardado = JSON.parse(crudo);
        const registros = guardado[modelo.id];
        if (!Array.isArray(registros)) throw new Error('localStorage no contiene el modelo del formulario');
        const creado = registros.find((registro) => !idsAntes.has(registro.id)
          && Object.entries(valores).every(([id, valor]) => registro.valores[id] === valor));
        if (!creado) throw new Error('el formulario no creó el registro con todos los valores enviados');
        if (registros.length !== antes.length + 1) throw new Error('la cantidad de registros guardados no coincide con la esperada');
        const prueba = { modelo: modelo.id, campo_marca: campoMarca, valores, creado_id: creado.id,
          registros_despues: registros.length, exige_visible: Boolean(campoMarca && preferidos.includes(campoMarca)) };
        base.formularios.push(prueba);
        if (base.formularios.length === 1) {
          base.modelo = modelo.id;
          base.campo_marca = campoMarca;
          base.valores = valores;
          base.creado_id = creado.id;
          base.registros_antes = modelo.registros.length;
          base.registros_despues = registros.length;
          base.exige_visible = prueba.exige_visible;
        }
      } catch (error) {
        return fallar('formulario «' + modelo.id + '»: ' + String((error && error.message) || error));
      }
    }
    const final = leerDatos();
    for (const prueba of base.formularios) prueba.registros_despues = (final[prueba.modelo] || []).length;
    base.registros_despues = (final[base.modelo] || []).length;
    base.comprobaciones.formulario = true;
    base.comprobaciones.almacenamiento = true;
    base.cobertura.formulario.comprobada = true;
    base.ok = true;
    base.aplicado = true;
    return base;
  })()`;
}

function codigoSondaTrasRecarga(app, sesion) {
  const appJson = JSON.stringify(app).replace(/</g, "\\u003c");
  const sesionJson = JSON.stringify(sesion).replace(/</g, "\\u003c");
  return `(async () => {
    const app = ${appJson};
    const sesion = ${sesionJson};
    const esperar = (ms) => new Promise((resuelve) => setTimeout(resuelve, ms));
    const esperarPantalla = async (indice) => {
      const id = app.secciones[indice].id;
      const limite = Date.now() + 2000;
      while (Date.now() < limite) {
        const principal = document.querySelector('main[data-pantalla]');
        if (principal && principal.dataset.pantalla === id) return;
        await esperar(25);
      }
      throw new Error('la pantalla ' + id + ' no terminó de renderizar');
    };
    const nodosIndicadores = () => [...document.querySelectorAll(
      'main [data-tipo="estadisticas"] [data-indicadores="calculados"] .estadistica')];
    const esperarIndicadores = async (cantidad) => {
      const limite = Date.now() + 2000;
      while (Date.now() < limite) {
        const nodos = nodosIndicadores();
        if (nodos.length >= cantidad) return nodos;
        await esperar(25);
      }
      throw new Error('los indicadores no terminaron de renderizar');
    };
    const irA = async (indice) => {
      const enlace = document.querySelectorAll('nav a')[indice];
      if (!enlace) throw new Error('no encontré la navegación de la pantalla ' + indice);
      enlace.click();
      await esperar(25);
      await esperarPantalla(indice);
    };
    const normalizar = (texto) => texto.replace(/\\u00a0/g, ' ').replace(/\\s+/g, ' ').trim();
    const resultado = {
      ok: false, indicadores_comprobados: 0, hallazgos: [],
      cobertura: { ...sesion.cobertura,
        formulario: { declarada: sesion.cobertura.formulario.declarada, comprobada: false } },
      comprobaciones: { recarga: true, recuperacion: false, registro_visible: false, indicadores: false }
    };
    let datos;
    try {
      const crudo = localStorage.getItem(app.clave_almacenamiento);
      if (!crudo) throw new Error('los datos desaparecieron al recargar');
      datos = JSON.parse(crudo);
    } catch (error) {
      resultado.hallazgos.push('no pude recuperar localStorage: ' + String((error && error.message) || error));
      return resultado;
    }
    const formularios = sesion.formularios?.length ? sesion.formularios : [sesion];
    let recuperados = 0;
    let visibles = 0;
    for (const prueba of formularios) {
      const registros = datos[prueba.modelo];
      const creado = Array.isArray(registros) && registros.find((registro) => registro.id === prueba.creado_id);
      const valoresCorrectos = Boolean(creado) && Object.entries(prueba.valores).every(([id, valor]) =>
        creado.valores[id] === valor);
      const cantidadCorrecta = Array.isArray(registros) && registros.length === prueba.registros_despues;
      if (!creado || !valoresCorrectos || !cantidadCorrecta) {
        resultado.hallazgos.push('formulario «' + prueba.modelo + '»: el registro guardado no sobrevivió a la recarga');
      }
      let visible = true;
      if (prueba.campo_marca) {
        const marcador = prueba.valores[prueba.campo_marca];
        visible = false;
        for (let i = 0; i < app.secciones.length; i++) {
          await irA(i);
          const principal = document.querySelector('main');
          if (principal && principal.textContent.includes(marcador)) { visible = true; break; }
        }
        if (prueba.exige_visible && !visible) {
          resultado.hallazgos.push('formulario «' + prueba.modelo + '»: el registro se guardó, pero no aparece en la vista vinculada');
        }
      }
      if (visible) visibles++;
      if (creado && valoresCorrectos && cantidadCorrecta && (!prueba.exige_visible || visible)) recuperados++;
    }
    resultado.comprobaciones.registro_visible = visibles === formularios.length;
    resultado.comprobaciones.recuperacion = recuperados === formularios.length;
    resultado.cobertura.formulario.comprobada = resultado.comprobaciones.recuperacion;
    const calcular = (calculo) => {
      const lista = datos[calculo.modelo] || [];
      if (calculo.operacion === 'conteo') {
        return calculo.campo ? lista.filter((registro) => {
          const valor = registro.valores[calculo.campo];
          return valor !== null && valor !== undefined && valor !== '';
        }).length : lista.length;
      }
      const numeros = lista.flatMap((registro) => {
        const valor = registro.valores[calculo.campo];
        return typeof valor === 'number' && Number.isFinite(valor) ? [valor] : [];
      });
      if (!numeros.length) return 0;
      if (calculo.operacion === 'suma') return numeros.reduce((suma, valor) => suma + valor, 0);
      if (calculo.operacion === 'promedio') return numeros.reduce((suma, valor) => suma + valor, 0) / numeros.length;
      if (calculo.operacion === 'minimo') return Math.min(...numeros);
      return Math.max(...numeros);
    };
    const formatear = (indicador, valor) => {
      if (indicador.formato === 'moneda' && indicador.moneda) {
        return new Intl.NumberFormat(app.idioma, { style: 'currency', currency: indicador.moneda,
          maximumFractionDigits: 2 }).format(valor);
      }
      const numero = new Intl.NumberFormat(app.idioma, { maximumFractionDigits: 2 }).format(valor);
      return indicador.formato === 'porcentaje' ? numero + '%' : numero;
    };
    try {
      for (let i = 0; i < app.secciones.length; i++) {
        const esperados = app.secciones[i].bloques.flatMap((bloque) =>
          bloque.tipo === 'estadisticas' && bloque.indicadores ? bloque.indicadores : []);
        if (!esperados.length) continue;
        await irA(i);
        const nodos = await esperarIndicadores(esperados.length);
        for (let j = 0; j < esperados.length; j++) {
          const indicador = esperados[j];
          const esperado = normalizar(formatear(indicador, calcular(indicador.calculo)));
          const real = nodos[j] && normalizar(nodos[j].querySelector('.valor').textContent);
          resultado.indicadores_comprobados++;
          if (real !== esperado) {
            resultado.hallazgos.push('el indicador «' + indicador.etiqueta + '» muestra ' + real
              + ', pero los registros calculan ' + esperado);
          }
        }
      }
      resultado.comprobaciones.indicadores = !resultado.hallazgos.some((texto) => texto.startsWith('el indicador'));
      if (!resultado.indicadores_comprobados) resultado.motivo = 'la app no declara indicadores calculados';
      resultado.ok = resultado.comprobaciones.recuperacion && resultado.comprobaciones.indicadores
        && !resultado.hallazgos.some((texto) => texto.startsWith('la recarga cambió'));
      return resultado;
    } catch (error) {
      resultado.hallazgos.push('no pude comprobar los indicadores: ' + String((error && error.message) || error));
      return resultado;
    }
  })()`;
}

function codigoSondaCapacidades(app) {
  const appJson = JSON.stringify(app).replace(/</g, "\\u003c");
  return `(async () => {
    const app = ${appJson};
    const cobertura = ${JSON.stringify(coberturaDeclarada(app))};
    const hallazgos = [];
    const comprobadas = [];
    const fallidas = new Set();
    let sesionRecarga = null;
    const esperar = (ms = 90) => new Promise((resuelve) => setTimeout(resuelve, ms));
    const esperarCondicion = async (condicion, mensaje, limite = 6000) => {
      const fin = Date.now() + limite;
      while (Date.now() < fin) {
        if (condicion()) return;
        await esperar(50);
      }
      throw new Error(mensaje);
    };
    const modeloDe = (accion) => app.modelos.find((modelo) => modelo.id === accion.modelo);
    const datosSemilla = () => Object.fromEntries(app.modelos.map((modelo) => [modelo.id,
      modelo.registros.map((registro, indice) => ({
        id: 'inicial-' + modelo.id + '-' + (indice + 1), valores: registro.valores,
      }))]));
    const leerDatos = () => {
      const crudo = localStorage.getItem(app.clave_almacenamiento);
      return crudo ? JSON.parse(crudo) : datosSemilla();
    };
    const leerGuardado = () => {
      const crudo = localStorage.getItem(app.clave_almacenamiento);
      if (!crudo) throw new Error('la acción no escribió datos persistidos');
      return JSON.parse(crudo);
    };
    const irA = async (pantalla) => {
      const indice = app.secciones.findIndex((seccion) => seccion.id === pantalla);
      if (indice < 0) throw new Error('la pantalla declarada no existe');
      const enlace = document.querySelectorAll('nav a')[indice];
      if (!enlace) throw new Error('no encontré la navegación');
      enlace.click();
      await esperar();
      const principal = document.querySelector('main[data-pantalla]');
      if (!principal || principal.dataset.pantalla !== pantalla) throw new Error('no se abrió la pantalla declarada');
    };
    const accionDom = (id) => [...document.querySelectorAll('[data-accion]')]
      .find((nodo) => nodo.dataset.accion === id);
    const control = (contenedor, capacidad, selector = '') => {
      if (!contenedor) throw new Error('no aparece el control de la acción');
      const nodo = contenedor.querySelector('[data-capacidad="' + capacidad + '"]' + selector);
      if (!nodo) throw new Error('falta el control ' + capacidad);
      return nodo;
    };
    const pulsar = async (nodo, ms = 90) => {
      if (!nodo || nodo.disabled) throw new Error('el control está deshabilitado');
      nodo.click();
      await esperar(ms);
    };
    const escribir = (nodo, valor) => {
      if (!nodo) throw new Error('falta un campo del formulario');
      const prototipo = nodo.tagName === 'SELECT' ? HTMLSelectElement.prototype
        : nodo.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(prototipo, 'value').set.call(nodo, String(valor));
      nodo.dispatchEvent(new Event('input', { bubbles: true }));
      nodo.dispatchEvent(new Event('change', { bubbles: true }));
    };
    const llenar = (formulario, valores) => {
      for (const [id, valor] of Object.entries(valores)) {
        escribir(formulario.elements.namedItem(id), valor);
      }
    };
    ${codigoGeneradorNumerico()}
    const generarValores = (modelo, campos, datos, marca) => {
      const valores = {};
      for (const id of campos) {
        const campo = modelo.campos.find((item) => item.id === id);
        if (!campo) throw new Error('el campo declarado no existe');
        if (campo.tipo === 'texto' || campo.tipo === 'area') valores[id] = (marca + ' ' + id).slice(0, 150);
        else if (campo.tipo === 'seleccion') {
          if (!campo.opciones || !campo.opciones.length) throw new Error('el campo de selección no tiene opciones');
          valores[id] = campo.opciones[0];
        } else if (campo.tipo === 'fecha') valores[id] = '2026-11-29';
        else if (campo.tipo === 'numero') valores[id] = generarNumero(campo);
        else if (campo.tipo === 'referencia') {
          const referidos = datos[campo.modelo] || [];
          if (!referidos.length) throw new Error('no hay datos para la referencia declarada');
          valores[id] = referidos[0].id;
        } else throw new Error('el tipo de campo no está soportado');
      }
      return valores;
    };
    const fila = (contenedor, id) => [...contenedor.querySelectorAll('[data-registro-id]')]
      .find((nodo) => nodo.dataset.registroId === id);
    const valoresCorrectos = (registro, valores, campos) => Boolean(registro)
      && campos.every((id) => Object.hasOwn(registro.valores, id) && registro.valores[id] === valores[id]);
    const idsVisibles = (contenedor) => [...contenedor.querySelectorAll('[data-registro-id]')]
      .map((nodo) => nodo.dataset.registroId);
    const normalizarTexto = (texto) => String(texto).normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
    const numeroReal = (valor) => {
      if (typeof valor === 'boolean' || (typeof valor !== 'number' && typeof valor !== 'string')) return null;
      if (typeof valor === 'string' && !valor.trim()) return null;
      const numero = Number(valor);
      return Number.isFinite(numero) ? numero : null;
    };
    const productoDisponible = (registro, accion) => {
      const precio = numeroReal(registro.valores[accion.campo_precio]);
      if (precio === null || precio < 0) return false;
      if (accion.campo_stock === undefined) return true;
      const stock = numeroReal(registro.valores[accion.campo_stock]);
      return stock !== null && Number.isSafeInteger(stock) && stock >= 1;
    };
    const lineasCarrito = (datos) => {
      const lineas = datos['__dark_carrito__'];
      if (!Array.isArray(lineas)) return [];
      return lineas.flatMap((linea) => {
        if (!linea || typeof linea !== 'object') return [];
        const id = linea.producto_id ?? linea.productoId ?? linea.producto ?? linea.id;
        return typeof id === 'string' && Number.isInteger(linea.cantidad) && linea.cantidad > 0
          ? [{ productoId: id, cantidad: linea.cantidad }] : [];
      });
    };
    const totalLineas = (accion, datos) => {
      const modelo = modeloDe(accion);
      return lineasCarrito(datos).reduce((suma, linea) => {
        const producto = (datos[modelo.id] || []).find((registro) => registro.id === linea.productoId);
        if (!producto) throw new Error('el carrito contiene un producto inexistente');
        return suma + Number(producto.valores[accion.campo_precio]) * linea.cantidad;
      }, 0);
    };
    const comprobarTotal = async (accion, datos) => {
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      const nodo = control(contenedor, 'carrito-total');
      const esperado = totalLineas(accion, datos);
      if (Math.abs(Number(nodo.dataset.valor) - esperado) > 0.001) {
        throw new Error('el total visible no coincide con los precios y cantidades');
      }
    };
    const limpiarCarrito = async (accion) => {
      await irA(accion.pantalla);
      for (let intento = 0; intento < 30; intento++) {
        const contenedor = accionDom(accion.id);
        const quitar = contenedor && contenedor.querySelector('[data-capacidad="carrito-quitar"]');
        if (!quitar) return;
        await pulsar(quitar);
      }
      throw new Error('no se pudo vaciar el carrito de prueba');
    };
    const agregarProducto = async (accion, producto) => {
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      escribir(control(contenedor, 'carrito-producto'), producto.id);
      await esperar();
      await pulsar(control(contenedor, 'carrito-agregar'), 120);
    };

    const comprobarCrud = async (accion) => {
      if (!app.persistencia) throw new Error('la acción necesita persistencia');
      const modelo = modeloDe(accion);
      if (!modelo || !accion.campos.length || !accion.campo_titulo) throw new Error('la declaración está incompleta');
      const marca = 'Prueba D.A.R.K CRUD ' + Date.now();
      const crear = accion.permitir_crear !== false;
      let registroId = null;
      if (crear) {
        const antes = leerDatos()[modelo.id] || [];
        await irA(accion.pantalla);
        const contenedor = accionDom(accion.id);
        await pulsar(control(contenedor, 'crud-abrir'));
        const formulario = control(contenedor, 'crud-crear', '');
        if (formulario.tagName !== 'FORM') throw new Error('no se abrió el formulario de creación');
        const valores = generarValores(modelo, accion.campos, leerDatos(), marca);
        llenar(formulario, valores);
        formulario.requestSubmit();
        await esperar(140);
        const datos = leerGuardado();
        const registros = datos[modelo.id] || [];
        const creado = registros.find((registro) => !antes.some((anterior) => anterior.id === registro.id)
          && valoresCorrectos(registro, valores, accion.campos));
        if (!creado) throw new Error('no creó el registro con todos los campos enviados');
        registroId = creado.id;
        if (!fila(contenedor, registroId)) throw new Error('el registro creado no aparece en el gestor');
      } else {
        const existente = (leerDatos()[modelo.id] || [])[0];
        if (!existente) throw new Error('no hay registros para editar o eliminar');
        registroId = existente.id;
      }
      if (accion.permitir_editar) {
        await irA(accion.pantalla);
        const contenedor = accionDom(accion.id);
        const filaEditable = fila(contenedor, registroId);
        await pulsar(filaEditable && filaEditable.querySelector('button[data-capacidad="crud-editar"]'));
        const formulario = control(contenedor, 'crud-editar');
        if (formulario.tagName !== 'FORM') throw new Error('no se abrió el formulario de edición');
        const valores = generarValores(modelo, accion.campos, leerDatos(), marca + ' editado');
        llenar(formulario, valores);
        formulario.requestSubmit();
        await esperar(140);
        const editado = (leerGuardado()[modelo.id] || []).find((registro) => registro.id === registroId);
        if (!editado || !valoresCorrectos(editado, valores, accion.campos)) {
          throw new Error('no guardó la edición de todos los campos del registro');
        }
      }
      if (accion.permitir_eliminar) {
        await irA(accion.pantalla);
        const contenedor = accionDom(accion.id);
        const filaEliminable = fila(contenedor, registroId);
        await pulsar(filaEliminable && filaEliminable.querySelector('button[data-capacidad="crud-eliminar"]'));
        if ((leerGuardado()[modelo.id] || []).some((registro) => registro.id === registroId)) {
          throw new Error('no eliminó el registro');
        }
        if (fila(contenedor, registroId)) throw new Error('la fila eliminada sigue visible');
      }
    };

    const comprobarBusqueda = async (accion) => {
      const modelo = modeloDe(accion);
      if (!modelo || !accion.campos.length || !accion.campo_titulo) throw new Error('la declaración está incompleta');
      const datos = leerDatos();
      const registros = datos[modelo.id] || [];
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      const consulta = control(contenedor, 'busqueda-consulta');
      const resultados = control(contenedor, 'busqueda-resultados');
      let algunCampo = false;
      for (const id of accion.campos) {
        const candidato = registros.find((registro) => registro.valores[id] !== null
          && registro.valores[id] !== undefined && String(registro.valores[id]).trim() !== '');
        if (!candidato) continue;
        algunCampo = true;
        escribir(consulta, String(candidato.valores[id]));
        await esperar(120);
        const consultaNormal = normalizarTexto(candidato.valores[id]);
        const esperados = registros.filter((registro) => {
          const valor = registro.valores[id];
          return valor !== null && valor !== undefined
            && normalizarTexto(valor).includes(consultaNormal);
        }).map((registro) => registro.id).sort();
        const reales = idsVisibles(resultados).sort();
        if (reales.length !== esperados.length || reales.some((registroId, indice) => registroId !== esperados[indice])) {
          throw new Error('el filtro dejó resultados ajenos o incompletos para el campo ' + id);
        }
        if (!fila(resultados, candidato.id)) throw new Error('el filtro no encontró el registro del campo ' + id);
        if (!resultados.textContent.includes(String(candidato.valores[accion.campo_titulo]))) {
          throw new Error('los resultados no muestran el título');
        }
        if (accion.campo_detalle && candidato.valores[accion.campo_detalle] !== null) {
          const detalle = modelo.campos.find((campo) => campo.id === accion.campo_detalle);
          if (detalle && ['texto', 'area', 'seleccion'].includes(detalle.tipo)
              && !resultados.textContent.includes(String(candidato.valores[accion.campo_detalle]))) {
            throw new Error('los resultados no muestran el detalle');
          }
        }
      }
      if (!algunCampo) throw new Error('no hay registros con datos que permitan buscar');
      escribir(consulta, '');
      await esperar(120);
      const todos = registros.map((registro) => registro.id).sort();
      const restaurados = idsVisibles(resultados).sort();
      if (restaurados.length !== todos.length || restaurados.some((id, indice) => id !== todos[indice])) {
        throw new Error('limpiar la búsqueda no recuperó exactamente todos los registros');
      }
    };

    const comprobarCarrito = async (accion) => {
      if (!app.persistencia) throw new Error('la acción necesita persistencia');
      const modelo = modeloDe(accion);
      const datos = leerDatos();
      const productos = datos[modelo.id] || [];
      const stockDe = (registro) => accion.campo_stock === undefined
        ? null : Number(registro.valores[accion.campo_stock]);
      const producto = productos.find((registro) => productoDisponible(registro, accion));
      if (!producto) throw new Error('no hay productos disponibles para añadir al carrito');
      await limpiarCarrito(accion);
      await agregarProducto(accion, producto);
      let guardado = leerGuardado();
      let linea = lineasCarrito(guardado).find((item) => item.productoId === producto.id);
      if (!linea) throw new Error('no añadió el producto al carrito');
      await comprobarTotal(accion, guardado);
      await irA(accion.pantalla);
      let contenedor = accionDom(accion.id);
      const cantidad = control(fila(contenedor, producto.id), 'carrito-cantidad');
      const stock = stockDe(producto);
      const siguiente = stock === null ? linea.cantidad + 1 : Math.min(stock, linea.cantidad + 1);
      if (siguiente !== linea.cantidad) {
        escribir(cantidad, siguiente);
        await esperar(140);
        guardado = leerGuardado();
        linea = lineasCarrito(guardado).find((item) => item.productoId === producto.id);
        if (!linea || linea.cantidad !== siguiente) throw new Error('no cambió la cantidad del carrito');
        await comprobarTotal(accion, guardado);
      }
      await irA(accion.pantalla);
      contenedor = accionDom(accion.id);
      await pulsar(fila(contenedor, producto.id).querySelector('[data-capacidad="carrito-quitar"]'));
      guardado = leerGuardado();
      if (lineasCarrito(guardado).length) throw new Error('no quitó el producto del carrito');
      await comprobarTotal(accion, guardado);
    };

    const comprobarCheckout = async (accion) => {
      if (!app.persistencia) throw new Error('la acción necesita persistencia');
      const accionCarrito = (app.acciones || []).find((item) => item.id === accion.carrito && item.tipo === 'carrito');
      const modeloCarrito = accionCarrito && modeloDe(accionCarrito);
      if (!accionCarrito || !modeloCarrito || !accion.modelo || !accion.modelo_lineas) {
        throw new Error('el checkout no referencia un carrito y modelos de pedido válidos');
      }
      const datos = leerDatos();
      const producto = (datos[modeloCarrito.id] || []).find((registro) =>
        productoDisponible(registro, accionCarrito));
      if (!producto) throw new Error('no hay productos disponibles para crear un pedido');
      await limpiarCarrito(accionCarrito);
      await agregarProducto(accionCarrito, producto);
      const carrito = lineasCarrito(leerGuardado());
      if (!carrito.length) throw new Error('el carrito llegó vacío al checkout');
      const antes = leerGuardado();
      const pedidosAntes = antes[accion.modelo] || [];
      const lineasAntes = antes[accion.modelo_lineas] || [];
      const total = totalLineas(accionCarrito, antes);
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      await pulsar(control(contenedor, 'checkout-confirmar'), 180);
      const despues = leerGuardado();
      const pedidos = despues[accion.modelo] || [];
      const lineas = despues[accion.modelo_lineas] || [];
      if (pedidos.length !== pedidosAntes.length + 1 || lineas.length !== lineasAntes.length + carrito.length) {
        throw new Error('no creó exactamente un pedido y sus líneas');
      }
      const pedido = pedidos.find((registro) => !pedidosAntes.some((anterior) => anterior.id === registro.id));
      if (!pedido || Math.abs(Number(pedido.valores[accion.campo_total]) - total) > 0.001) {
        throw new Error('el total del pedido no deriva del carrito');
      }
      const fecha = pedido.valores[accion.campo_fecha];
      if (typeof fecha !== 'string' || fecha.length !== 10 || Number.isNaN(Date.parse(fecha))) {
        throw new Error('el pedido no tiene una fecha válida');
      }
      const nuevas = lineas.filter((linea) => !lineasAntes.some((anterior) => anterior.id === linea.id));
      const mapa = accion.campos_linea;
      const cantidades = nuevas.map((linea) => Number(linea.valores[mapa.cantidad]));
      if (nuevas.some((linea) => linea.valores[mapa.pedido] !== pedido.id)
          || cantidades.reduce((suma, cantidad) => suma + cantidad, 0)
            !== carrito.reduce((suma, item) => suma + item.cantidad, 0)) {
        throw new Error('las líneas no referencian el pedido y sus cantidades');
      }
      for (const item of carrito) {
        const productoLinea = (antes[modeloCarrito.id] || [])
          .find((registro) => registro.id === item.productoId);
        const precio = Number(productoLinea.valores[accionCarrito.campo_precio]);
        const linea = nuevas.find((registro) => registro.valores[mapa.producto] === item.productoId);
        const subtotalCorrecto = mapa.subtotal === undefined
          || Math.abs(Number(linea && linea.valores[mapa.subtotal]) - precio * item.cantidad) <= 0.001;
        if (!linea || Number(linea.valores[mapa.cantidad]) !== item.cantidad
            || Number(linea.valores[mapa.precio]) !== precio || !subtotalCorrecto) {
          throw new Error('una línea no conserva producto, precio, cantidad y subtotal');
        }
      }
      if (accionCarrito.campo_stock !== undefined) {
        const cantidades = new Map();
        for (const item of carrito) {
          cantidades.set(item.productoId, (cantidades.get(item.productoId) || 0) + item.cantidad);
        }
        for (const [productoId, cantidad] of cantidades) {
          const anterior = (antes[modeloCarrito.id] || []).find((registro) => registro.id === productoId);
          const actual = (despues[modeloCarrito.id] || []).find((registro) => registro.id === productoId);
          if (!anterior || !actual
              || Number(actual.valores[accionCarrito.campo_stock])
                !== Number(anterior.valores[accionCarrito.campo_stock]) - cantidad) {
            throw new Error('el checkout no descontó el stock persistido');
          }
        }
      }
      if (lineasCarrito(despues).length) throw new Error('el checkout no vació el carrito');
      if (!control(contenedor, 'checkout-resultado')) throw new Error('no mostró el resultado del pedido');
    };

    const comprobarAcceso = async (accion) => {
      if (!app.persistencia) throw new Error('la acción necesita persistencia');
      const modelo = modeloDe(accion);
      if (!modelo || !accion.campo_usuario) throw new Error('la declaración está incompleta');
      const marca = 'Prueba D.A.R.K acceso ' + Date.now();
      const datos = leerDatos();
      const campos = accion.campos || modelo.campos.map((campo) => campo.id);
      const valores = generarValores(modelo, campos, datos, marca);
      const campoUsuario = modelo.campos.find((campo) => campo.id === accion.campo_usuario);
      if (!campos.includes(accion.campo_usuario)) {
        throw new Error('la acción no selecciona su campo de usuario');
      }
      const nombreCampo = (campoUsuario.id + ' ' + campoUsuario.etiqueta).toLowerCase();
      const usuario = nombreCampo.includes('correo') ? 'sonda-' + Date.now() + '@example.test' : marca + '-usuario';
      valores[accion.campo_usuario] = usuario;
      const contrasena = 'ClaveSondaDark-' + Date.now();
      const instantaneaAlmacenamiento = () => [localStorage, sessionStorage].map((almacen) => {
        const valores = {};
        for (let indice = 0; indice < almacen.length; indice++) {
          const clave = almacen.key(indice);
          valores[clave] = almacen.getItem(clave);
        }
        return valores;
      });
      const comprobarSinEscrituras = (antes) => {
        const despues = instantaneaAlmacenamiento();
        for (let indice = 0; indice < despues.length; indice++) {
          const claves = new Set([...Object.keys(antes[indice]), ...Object.keys(despues[indice])]);
          for (const clave of claves) {
            if (antes[indice][clave] !== despues[indice][clave]) {
              throw new Error('la sesión modificó el almacenamiento del navegador');
            }
          }
        }
      };
      const iniciar = async (formulario) => {
        const antes = instantaneaAlmacenamiento();
        formulario.requestSubmit();
        await esperarCondicion(() => {
          const actual = accionDom(accion.id);
          const sesion = actual && actual.querySelector('[data-capacidad="acceso-sesion"]');
          return Boolean(sesion && sesion.dataset.usuario === usuario);
        }, 'no inició la sesión local');
        comprobarSinEscrituras(antes);
      };
      await irA(accion.pantalla);
      let contenedor = accionDom(accion.id);
      const registro = control(contenedor, 'acceso-registro');
      llenar(registro, valores);
      escribir(registro.querySelector('input[type="password"]'), contrasena);
      registro.requestSubmit();
      await esperarCondicion(() => {
        const crudo = localStorage.getItem(app.clave_almacenamiento);
        if (!crudo) return false;
        const guardado = JSON.parse(crudo);
        return (guardado[modelo.id] || []).some((item) => item.valores[accion.campo_usuario] === usuario);
      }, 'no registró al usuario local');
      const crudo = localStorage.getItem(app.clave_almacenamiento) || '';
      const guardado = leerGuardado();
      const creado = (guardado[modelo.id] || []).find((item) => item.valores[accion.campo_usuario] === usuario);
      if (!creado) throw new Error('no registró al usuario local');
      if (crudo.includes(contrasena) || crudo.includes('__dark_sesion__')) {
        throw new Error('persistió la contraseña o la sesión');
      }
      contenedor = accionDom(accion.id);
      const inicio = control(contenedor, 'acceso-inicio');
      llenar(inicio, { usuario, contrasena });
      await iniciar(inicio);
      contenedor = accionDom(accion.id);
      const sesion = control(contenedor, 'acceso-sesion');
      if (sesion.dataset.usuario !== usuario) throw new Error('no inició la sesión local');
      if ((localStorage.getItem(app.clave_almacenamiento) || '').includes('__dark_sesion__')) {
        throw new Error('la sesión se guardó en localStorage');
      }
      await pulsar(control(contenedor, 'acceso-cierre'));
      if (accionDom(accion.id).querySelector('[data-capacidad="acceso-sesion"]')) {
        throw new Error('no cerró la sesión');
      }
      const rechazo = control(accionDom(accion.id), 'acceso-inicio');
      llenar(rechazo, { usuario, contrasena: contrasena + '-incorrecta' });
      rechazo.requestSubmit();
      await esperarCondicion(() => {
        const actual = accionDom(accion.id);
        const aviso = actual && actual.querySelector('[role="alert"]');
        return Boolean(aviso && /usuario|contraseña/i.test(aviso.textContent));
      }, 'no informó el rechazo de la contraseña incorrecta');
      contenedor = accionDom(accion.id);
      if (contenedor.querySelector('[data-capacidad="acceso-sesion"]')) {
        throw new Error('aceptó una contraseña incorrecta');
      }
      const segundoInicio = control(contenedor, 'acceso-inicio');
      llenar(segundoInicio, { usuario, contrasena });
      await iniciar(segundoInicio);
      const sesionActiva = control(accionDom(accion.id), 'acceso-sesion');
      if (sesionActiva.dataset.usuario !== usuario) {
        throw new Error('no pude dejar la sesión activa para comprobar la recarga');
      }
      sesionRecarga = { pantalla: accion.pantalla, accion: accion.id, usuario };
    };

    const comprobarMensajes = async (accion) => {
      if (!app.persistencia) throw new Error('la acción necesita persistencia');
      const modelo = modeloDe(accion);
      if (!modelo || !accion.campos.length) throw new Error('la declaración está incompleta');
      const marca = 'Prueba D.A.R.K mensaje ' + Date.now();
      const valores = generarValores(modelo, accion.campos, leerDatos(), marca);
      const antes = (leerDatos()[modelo.id] || []).length;
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      const formulario = control(contenedor, 'mensajes-formulario');
      llenar(formulario, valores);
      formulario.requestSubmit();
      await esperar(140);
      const registros = leerGuardado()[modelo.id] || [];
      if (registros.length !== antes + 1) throw new Error('no guardó el mensaje local');
      const marcaId = accion.campos.find((id) => {
        const campo = modelo.campos.find((item) => item.id === id);
        return campo && (campo.tipo === 'texto' || campo.tipo === 'area');
      });
      if (!marcaId || !registros.some((registro) => registro.valores[marcaId] === valores[marcaId])) {
        throw new Error('no encuentro el mensaje enviado al formulario');
      }
      const aviso = control(contenedor, 'mensajes-aviso').textContent.toLowerCase();
      if (!aviso.includes('no se envía')) throw new Error('el aviso no aclara que el mensaje no se envía');
    };

    const comprobarEnlace = async (accion) => {
      if (!accion.url || !accion.texto || /[\\s\\x00-\\x1f\\x7f]/.test(accion.url)) {
        throw new Error('el enlace no declara un texto y una URL válidos');
      }
      let destino;
      try { destino = new URL(accion.url, location.href); } catch { throw new Error('la URL no es válida'); }
      if (!['http:', 'https:', 'mailto:', 'tel:'].includes(destino.protocol)) throw new Error('la URL no está permitida');
      await irA(accion.pantalla);
      const contenedor = accionDom(accion.id);
      const enlace = control(contenedor, 'enlace-abrir');
      if (enlace.tagName !== 'A' || enlace.href !== destino.href) throw new Error('no apareció el enlace declarado');
      if (enlace.textContent.trim() !== accion.texto) throw new Error('el enlace no muestra su texto declarado');
      let visitado = false;
      enlace.addEventListener('click', (evento) => { evento.preventDefault(); visitado = true; }, { once: true, capture: true });
      enlace.click();
      await esperar(30);
      if (!visitado) throw new Error('el enlace no se puede activar');
    };

    const comprobarObjetos3d = async () => {
      if (!cobertura.objetos3d.declarada) return;
      if (!document.querySelector('[data-escena3d="activa"]')) {
        throw new Error('no hay una escena 3D activa con WebGL');
      }
      const marcadorDe = (id) => [...document.querySelectorAll('[data-objeto3d]')]
        .find((nodo) => nodo.dataset.objeto3d === id);
      for (const objeto of app.objetos3d) {
        const marcador = marcadorDe(objeto.id);
        if (!marcador || marcador.dataset.renderizado !== 'true' || marcador.dataset.tipo !== objeto.tipo) {
          throw new Error('el objeto ' + objeto.id + ' no está renderizado en la escena');
        }
        if (!objeto.seleccionable) continue;
        const boton = document.querySelector('[data-seleccionar-objeto="' + objeto.id + '"]');
        if (!boton) throw new Error('falta el control accesible del objeto ' + objeto.id);
        await pulsar(boton, 30);
        await esperarCondicion(() => boton.getAttribute('aria-pressed') === 'true',
          'no se seleccionó el objeto ' + objeto.id, 2000);
        window.dispatchEvent(new Event('dark:asentar-3d'));
        await esperarCondicion(() => Number(marcador.dataset.posicionZ) > objeto.posicion[2] + 1,
          'el objeto ' + objeto.id + ' no avanzó hacia el frente', 2000);
        if (marcador.dataset.seleccionado !== 'true') {
          throw new Error('el objeto ' + objeto.id + ' no conserva la selección');
        }
      }
      cobertura.objetos3d.comprobada = true;
    };

    const comprobarPaneles3d = async () => {
      if (!cobertura.panel3d.declarada) return;
      for (const seccion of app.secciones) {
        for (const bloque of seccion.bloques) {
          if (bloque.tipo !== 'panel3d') continue;
          await irA(seccion.id);
          const paneles = [...document.querySelectorAll('[data-panel3d]')]
            .filter((nodo) => nodo.dataset.objeto === bloque.objeto);
          if (paneles.length !== 1) throw new Error('el panel de ' + bloque.objeto + ' no aparece una sola vez');
          const panel = paneles[0];
          const accion = (app.acciones || []).find((item) => item.id === bloque.accion);
          if (!accion || accion.tipo !== 'acceso-local' || panel.dataset.accion !== accion.id) {
            throw new Error('el panel no apunta a su acción de acceso local');
          }
          const contenedores = [...document.querySelectorAll('[data-accion]')]
            .filter((nodo) => nodo.dataset.accion === accion.id);
          if (contenedores.length !== 1 || contenedores[0] !== panel) {
            throw new Error('la acción de acceso está duplicada fuera del panel');
          }
          if (!panel.querySelector('[data-capacidad="acceso-registro"]')) {
            throw new Error('el panel no contiene el formulario de registro');
          }
          const marcador = [...document.querySelectorAll('[data-objeto3d]')]
            .find((nodo) => nodo.dataset.objeto3d === bloque.objeto);
          await esperarCondicion(() => Boolean(marcador && marcador.dataset.seleccionado === 'true'),
            'el panel no selecciona su objeto 3D', 2000);
          window.dispatchEvent(new Event('dark:asentar-3d'));
          const objeto = (app.objetos3d || []).find((item) => item.id === bloque.objeto);
          if (!objeto || Number(marcador.dataset.posicionZ) <= objeto.posicion[2] + 1) {
            throw new Error('el objeto del panel no avanzó hacia el frente');
          }
        }
      }
      cobertura.panel3d.comprobada = true;
    };

    const comprobadores = {
      crud: comprobarCrud, busqueda: comprobarBusqueda, carrito: comprobarCarrito,
      checkout: comprobarCheckout, 'acceso-local': comprobarAcceso,
      mensajes_locales: comprobarMensajes, enlace: comprobarEnlace,
    };
    try {
      await comprobarPaneles3d();
    } catch (error) {
      cobertura.panel3d.comprobada = false;
      hallazgos.push('panel3d: ' + String((error && error.message) || error));
    }
    try {
      await comprobarObjetos3d();
    } catch (error) {
      cobertura.objetos3d.comprobada = false;
      hallazgos.push('objetos3d: ' + String((error && error.message) || error));
    }
    // La app empieza vacía: antes de buscar o comprar, un producto de prueba creado con el
    // propio crud de la app (la revisión usa otra partición y, con servidor, una base en
    // memoria, así que no toca datos reales).
    const sembrarCatalogo = async (accion) => {
      const carrito = accion.tipo === 'checkout'
        ? (app.acciones || []).find((candidata) => candidata.id === accion.carrito) : accion;
      const modelo = carrito && modeloDe(carrito);
      if (!modelo) return;
      const disponibles = (leerDatos()[modelo.id] || []).filter((registro) =>
        carrito.tipo !== 'carrito' || productoDisponible(registro, carrito));
      if (disponibles.length) return;
      const crud = (app.acciones || []).find((candidata) => candidata.tipo === 'crud'
        && candidata.modelo === modelo.id && candidata.permitir_crear !== false);
      if (!crud) return;
      await irA(crud.pantalla);
      const contenedor = accionDom(crud.id);
      const abrir = contenedor && contenedor.querySelector('[data-capacidad="crud-abrir"]');
      if (!abrir) return;
      await pulsar(abrir);
      const formulario = contenedor.querySelector('form[data-capacidad="crud-crear"]');
      if (!formulario) return;
      const valores = generarValores(modelo, crud.campos, leerDatos(), 'Producto de prueba');
      if (carrito.tipo === 'carrito') {
        if (crud.campos.includes(carrito.campo_precio)) valores[carrito.campo_precio] = '25';
        if (carrito.campo_stock && crud.campos.includes(carrito.campo_stock)) valores[carrito.campo_stock] = '5';
      }
      llenar(formulario, valores);
      formulario.requestSubmit();
      await esperarCondicion(() => (leerDatos()[modelo.id] || []).length > 0,
        'no pude crear un producto de prueba');
    };

    // Con servidor, el acceso va primero: la primera cuenta administra la app y el crud
    // solo para la administradora y el checkout con estados necesitan su sesión.
    const enOrden = app.servidor && app.servidor.activo
      ? [...(app.acciones || [])].sort((a, b) => (b.tipo === 'acceso-local') - (a.tipo === 'acceso-local'))
      : app.acciones || [];
    for (const accion of enOrden) {
      if (!comprobadores[accion.tipo]) continue;
      try {
        if (['busqueda', 'carrito', 'checkout'].includes(accion.tipo)) {
          await sembrarCatalogo(accion).catch(() => undefined);
        }
        await comprobadores[accion.tipo](accion);
        cobertura[accion.tipo].comprobada = true;
        if (!comprobadas.includes(accion.tipo)) comprobadas.push(accion.tipo);
      } catch (error) {
        cobertura[accion.tipo].comprobada = false;
        fallidas.add(accion.tipo);
        hallazgos.push(accion.tipo + ': ' + String((error && error.message) || error));
      }
    }
    for (const accion of app.acciones || []) {
      if (Object.hasOwn(cobertura, accion.tipo)) cobertura[accion.tipo].comprobada = !fallidas.has(accion.tipo);
    }
    const accionesComprobadas = comprobadas.filter((tipo) => !fallidas.has(tipo));
    for (const [capacidad, estado] of Object.entries(cobertura)) {
      if (capacidad === 'formulario') continue;
      if (estado.declarada && !estado.comprobada
          && !hallazgos.some((texto) => texto.startsWith(capacidad + ':'))) {
        hallazgos.push(capacidad + ': no se pudo comprobar la capacidad declarada');
      }
    }
    return { ok: hallazgos.length === 0, cobertura, hallazgos, acciones_comprobadas: accionesComprobadas,
      sesion_recarga: sesionRecarga };
  })()`;
}

/**
 * App con servidor: los datos no están en localStorage sino en la API. Las sondas leen
 * `localStorage.getItem(clave_almacenamiento)`; este espejo devuelve, solo en la ventana
 * de revisión, el último estado que la API dio a la página (sin credenciales).
 */
function codigoEspejoServidor(app) {
  const clave = JSON.stringify(app.clave_almacenamiento);
  return `(async () => {
    if (window.__darkEspejo) return true;
    const clave = ${clave};
    const espejo = { valor: null };
    window.__darkEspejo = espejo;
    const fetchOriginal = window.fetch.bind(window);
    window.fetch = async (...argumentos) => {
      const respuesta = await fetchOriginal(...argumentos);
      const url = String((argumentos[0] && argumentos[0].url) || argumentos[0]);
      if (url.includes('/api/')) {
        try {
          const contenido = await respuesta.clone().json();
          if (contenido && contenido.datos) espejo.valor = JSON.stringify(contenido.datos);
        } catch {}
      }
      return respuesta;
    };
    const leerOriginal = Storage.prototype.getItem;
    Storage.prototype.getItem = function (nombre) {
      if (this === window.localStorage && nombre === clave) return espejo.valor;
      return leerOriginal.call(this, nombre);
    };
    const inicial = await fetchOriginal('/api/estado', { credentials: 'same-origin' });
    const contenido = await inicial.json();
    espejo.valor = JSON.stringify(contenido.datos);
    return true;
  })()`;
}

function codigoSondaSesionTrasRecarga(app, sesion) {
  const appJson = JSON.stringify(app).replace(/</g, "\\u003c");
  const sesionJson = JSON.stringify(sesion).replace(/</g, "\\u003c");
  return `(async () => {
    const app = ${appJson};
    const sesion = ${sesionJson};
    const conServidor = Boolean(app.servidor && app.servidor.activo);
    const esperar = (ms) => new Promise((resuelve) => setTimeout(resuelve, ms));
    const indice = app.secciones.findIndex((seccion) => seccion.id === sesion.pantalla);
    if (indice < 0) return { ok: false, hallazgo: 'la pantalla de acceso no existe al recargar' };
    const enlace = document.querySelectorAll('nav a')[indice];
    if (!enlace) return { ok: false, hallazgo: 'no encontré la navegación de acceso al recargar' };
    enlace.click();
    await esperar(25);
    const limite = Date.now() + 2000;
    let principal = null;
    while (Date.now() < limite) {
      principal = document.querySelector('main[data-pantalla]');
      if (principal && principal.dataset.pantalla === sesion.pantalla) break;
      await esperar(25);
    }
    if (!principal || principal.dataset.pantalla !== sesion.pantalla) {
      return { ok: false, hallazgo: 'la pantalla de acceso no terminó de renderizar tras recargar' };
    }
    const limiteAcceso = Date.now() + 2000;
    let contenedor = null;
    while (Date.now() < limiteAcceso) {
      contenedor = [...document.querySelectorAll('[data-accion]')]
        .find((nodo) => nodo.dataset.accion === sesion.accion);
      const esperado = conServidor ? '[data-capacidad="acceso-sesion"]' : '[data-capacidad="acceso-inicio"]';
      if (contenedor && contenedor.querySelector(esperado)) break;
      await esperar(25);
    }
    if (!contenedor) {
      return { ok: false, hallazgo: 'el control de acceso desapareció después de recargar' };
    }
    if (conServidor) {
      // Con servidor la sesión vive en una cookie httpOnly: debe seguir al recargar.
      const activa = contenedor.querySelector('[data-capacidad="acceso-sesion"]');
      if (!activa || activa.dataset.usuario !== sesion.usuario) {
        return { ok: false, hallazgo: 'la sesión del servidor no se conservó al recargar' };
      }
      return { ok: true, hallazgo: '' };
    }
    if (!contenedor.querySelector('[data-capacidad="acceso-inicio"]')) {
      return { ok: false, hallazgo: 'faltó el formulario de acceso después de recargar' };
    }
    if (contenedor.querySelector('[data-capacidad="acceso-sesion"]')) {
      return { ok: false, hallazgo: 'la sesión reapareció después de recargar' };
    }
    for (const almacen of [localStorage, sessionStorage]) {
      for (let i = 0; i < almacen.length; i++) {
        const clave = almacen.key(i);
        const valor = almacen.getItem(clave);
        if (clave === '__dark_sesion__'
            || (clave !== app.clave_almacenamiento && typeof valor === 'string'
              && valor.includes(sesion.usuario))) {
          return { ok: false, hallazgo: 'la sesión quedó persistida después de recargar' };
        }
      }
    }
    return { ok: true, hallazgo: '' };
  })()`;
}

function recargar(win) {
  return new Promise((resuelve, rechaza) => {
    let terminado = false;
    const limpiar = () => {
      clearTimeout(reloj);
      win.webContents.removeListener("did-finish-load", terminadoBien);
      win.webContents.removeListener("did-fail-load", terminadoMal);
    };
    const terminadoBien = () => {
      if (terminado) return;
      terminado = true;
      limpiar();
      resuelve();
    };
    const terminadoMal = (_evento, esPrincipal) => {
      if (esPrincipal === false || terminado) return;
      terminado = true;
      limpiar();
      rechaza(new Error("falló la recarga de la app"));
    };
    const reloj = setTimeout(() => {
      if (terminado) return;
      terminado = true;
      limpiar();
      rechaza(new Error("la recarga no respondió a tiempo"));
    }, 10000);
    win.webContents.once("did-finish-load", terminadoBien);
    win.webContents.once("did-fail-load", terminadoMal);
    win.reload();
  });
}

async function sondearFuncional(trabajo) {
  if (!trabajo.app) return null;
  const declarada = coberturaDeclarada(trabajo.app);
  const win = new BrowserWindow({
    show: false, width: 1280, height: 800,
    webPreferences: { offscreen: false, sandbox: true, partition: nuevaParticion() },
  });
  const consola = [];
  win.webContents.on("console-message", (evento) => {
    if (evento.level === "error") consola.push(evento.message);
  });
  try {
    await win.loadURL(trabajo.url);
    await new Promise((resuelve) => setTimeout(resuelve, trabajo.espera_ms ?? 300));
    const conServidor = Boolean(trabajo.app.servidor && trabajo.app.servidor.activo);
    const espejo = async () => {
      if (conServidor) await win.webContents.executeJavaScript(codigoEspejoServidor(trabajo.app));
    };
    await espejo();
    const inicial = await win.webContents.executeJavaScript(codigoSondaInicial(trabajo.app));
    let verificacion = null;
    if (inicial.aplicado) {
      await recargar(win);
      await new Promise((resuelve) => setTimeout(resuelve, 150));
      await espejo();
      verificacion = await win.webContents.executeJavaScript(
        codigoSondaTrasRecarga(trabajo.app, inicial));
    }
    await espejo();
    const capacidades = await win.webContents.executeJavaScript(codigoSondaCapacidades(trabajo.app));
    const sesionPendiente = capacidades.sesion_recarga;
    delete capacidades.sesion_recarga;
    let sesionTrasRecarga = null;
    if (sesionPendiente) {
      await recargar(win);
      await new Promise((resuelve) => setTimeout(resuelve, 150));
      sesionTrasRecarga = await win.webContents.executeJavaScript(
        codigoSondaSesionTrasRecarga(trabajo.app, sesionPendiente));
      if (!sesionTrasRecarga.ok) {
        capacidades.cobertura["acceso-local"].comprobada = false;
        capacidades.acciones_comprobadas = capacidades.acciones_comprobadas
          .filter((tipo) => tipo !== "acceso-local");
        capacidades.hallazgos.push("acceso-local: " + sesionTrasRecarga.hallazgo);
        capacidades.ok = false;
      }
    }
    const cobertura = {
      ...inicial.cobertura,
      ...capacidades.cobertura,
      formulario: verificacion ? verificacion.cobertura.formulario : inicial.cobertura.formulario,
    };
    const hallazgos = [...inicial.hallazgos, ...(verificacion?.hallazgos || []), ...capacidades.hallazgos];
    for (const [nombre, estado] of Object.entries(cobertura)) {
      if (estado.declarada && !estado.comprobada
          && !hallazgos.some((texto) => texto.startsWith(nombre + ":"))) {
        hallazgos.push(nombre + ": no se pudo comprobar la capacidad declarada");
      }
    }
    const ok = (!cobertura.formulario.declarada || inicial.ok)
      && (!verificacion || verificacion.ok) && capacidades.ok
      && !Object.values(cobertura).some((estado) => estado.declarada && !estado.comprobada);
    const resultado = {
      ...inicial, ...verificacion, ...capacidades,
      ok, cobertura, hallazgos, consola,
      comprobaciones: { ...inicial.comprobaciones, ...(verificacion?.comprobaciones || {}),
        ...(sesionTrasRecarga ? { sesion_no_persistida: sesionTrasRecarga.ok } : {}) },
    };
    if (!Object.values(cobertura).some((estado) => estado.declarada)) {
      resultado.motivo = "la app no declara capacidades dinámicas";
    } else if (!verificacion) {
      delete resultado.motivo;
    }
    return resultado;
  } catch (error) {
    const hallazgos = Object.entries(declarada).filter(([, estado]) => estado.declarada)
      .map(([nombre]) => nombre + ": no se pudo comprobar la capacidad declarada");
    hallazgos.push("no pude ejecutar la sonda funcional: " + String((error && error.message) || error));
    return { ok: false, aplicado: false, cobertura: declarada, hallazgos, consola };
  } finally {
    win.destroy();
  }
}

async function capturarImagen(win) {
  for (let intento = 0; intento < 2; intento++) {
    try {
      await win.webContents.capturePage();
      return await win.webContents.capturePage();
    } catch (error) {
      const texto = String((error && error.message) || error);
      if (intento || !texto.includes("UnknownVizError")) throw error;
      win.webContents.invalidate();
      await new Promise((resuelve) => setTimeout(resuelve, 100));
    }
  }
}

async function capturarUna(spec, esperaMs) {
  const consola = [];
  const win = new BrowserWindow({
    show: false, width: spec.ancho, height: spec.alto || 900,
    webPreferences: { offscreen: false, sandbox: true, partition: nuevaParticion() },
  });
  win.webContents.on("console-message", (evento) => {
    // «warning» incluye el aviso de seguridad del propio Electron en dev: ruido, no un
    // error de la página. Solo «error» es señal real (ver sondeo hecho el 26-11-2026).
    if (evento.level === "error") consola.push({ nivel: "error", mensaje: evento.message });
  });
  let error = null;
  let comprobaciones = {};
  try {
    await win.loadURL(spec.url);
    await new Promise((resuelve) => setTimeout(resuelve, esperaMs));
    await win.webContents.executeJavaScript(JS_ASENTAR_ANIMACIONES).catch(() => {});
    comprobaciones = await win.webContents.executeJavaScript(JS_COMPROBACIONES);
    // Una ventana oculta no repinta sola: lo que haya cambiado por JS no llega
    // a los píxeles hasta que algo fuerza un cuadro nuevo. `capturePage()` es
    // justo lo que fuerza ese cuadro, así que la primera llamada se descarta y
    // solo cuenta la segunda (medido el 26-11-2026: sin esto, la imagen seguía
    // mostrando el texto de antes del arreglo aunque el DOM ya estuviera bien).
    const imagen = await capturarImagen(win);
    fs.writeFileSync(spec.salida, imagen.toPNG());
  } catch (e) {
    error = String((e && e.message) || e);
  } finally {
    win.destroy();
  }
  return { salida: spec.salida, ok: !error, consola, comprobaciones, error };
}

function fallar(e) {
  // Cualquier fallo escribe el resultado y cierra: una promesa rota sin esto
  // deja la ventana oculta viva para siempre, sin que Python lo note nunca.
  try { escribirJson(rutaResultado, { ok: false, error: String((e && e.stack) || e) }); } catch {}
  app.exit(1);
}

// Ojo con `app.disableHardwareAcceleration()`: parece prudente para una
// ventana oculta, pero apaga el WebGL de la página y la hace caer en su modo
// de respaldo sin 3D — la captura dejaría de mostrar lo que el usuario ve de
// verdad (medido el 26-11-2026: un título ilegible que solo pasaba así).
app.whenReady().then(async () => {
  const trabajo = leerJson(rutaTrabajo);
  trabajo.url = trabajo.capturas[0] && trabajo.capturas[0].url;
  const resultados = [];
  for (const spec of trabajo.capturas) {
    resultados.push(await capturarUna(spec, trabajo.espera_ms ?? 900));
  }
  const funcional = await sondearFuncional(trabajo);
  escribirJson(rutaResultado, { ok: true, capturas: resultados, funcional });
  app.quit();
}).catch(fallar);

app.on("window-all-closed", () => {});
process.on("uncaughtException", fallar);
process.on("unhandledRejection", fallar);
