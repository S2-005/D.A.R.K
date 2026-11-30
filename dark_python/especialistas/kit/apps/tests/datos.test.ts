import test from "node:test";
import assert from "node:assert/strict";
import {
  agregarRegistro,
  calcular,
  cargarAlmacen,
  esquemaSegunFondo,
  guardarAlmacen,
  moverRegistro,
  serieGrafica,
  validarValores,
  type AlmacenDatos,
  type AppDatos,
  type ModeloDatos,
} from "../datos.ts";
import * as motor from "../datos.ts";

const movimiento: ModeloDatos = {
  id: "movimientos",
  titulo: "Movimientos",
  campos: [
    { id: "proyecto", etiqueta: "Proyecto", tipo: "texto", obligatorio: true },
    { id: "monto", etiqueta: "Monto", tipo: "numero", obligatorio: true, min: 0 },
    { id: "fecha", etiqueta: "Fecha", tipo: "fecha", obligatorio: true },
    { id: "observaciones", etiqueta: "Observaciones", tipo: "area", obligatorio: false },
    {
      id: "estado", etiqueta: "Estado", tipo: "seleccion", obligatorio: true,
      opciones: ["Activo", "Cerrado"],
    },
  ],
  registros: [],
};

const app: AppDatos = {
  titulo: "Cartera",
  descripcion: "Seguimiento de aportes.",
  idioma: "es",
  personalidad: "sobria",
  navegacion: "superior",
  fondo3d: false,
  objetos3d: [],
  persistencia: true,
  clave_almacenamiento: "cartera_pruebas",
  direccion_visual: {
    densidad: "equilibrada",
    cabecera: "division",
    forma: "angular",
    paleta: {
      fondo: "#101010", texto: "#f5f1e8", acento: "#d9a92b", linea: "#3a3a3a",
      muted: "#aaa79f", negativo: "#ff8a7a", acento_fg: "#000000",
    },
  },
  modelos: [movimiento],
  secciones: [{ id: "resumen", titulo: "Resumen", bloques: [] }],
};

function conMovimientos(): AlmacenDatos {
  return {
    movimientos: [
      { id: "m1", valores: { proyecto: "Norte", monto: 100, fecha: "2026-01-10", estado: "Activo", observaciones: "Revisar" } },
      { id: "m2", valores: { proyecto: "Sur", monto: 50, fecha: "2026-01-20", estado: "Cerrado", observaciones: null } },
      { id: "m3", valores: { proyecto: "Este", monto: 200, fecha: "2026-02-01", estado: "Activo", observaciones: null } },
    ],
  };
}

class AlmacenMemoria {
  private valores = new Map<string, string>();
  getItem(clave: string) { return this.valores.get(clave) ?? null; }
  setItem(clave: string, valor: string) { this.valores.set(clave, valor); }
}

test("una app nueva parte vacía y no inventa registros", () => {
  const estado = cargarAlmacen(app, new AlmacenMemoria());
  assert.deepEqual(estado.datos.movimientos, []);
  assert.equal(estado.error, "");
});

test("el esquema de los controles sigue la luminancia del fondo", () => {
  assert.equal(esquemaSegunFondo("#07090c"), "dark");
  assert.equal(esquemaSegunFondo("#f1efe9"), "light");
});

test("las operaciones declaradas calculan sobre los registros reales", () => {
  const datos = conMovimientos();
  assert.equal(calcular({ operacion: "suma", modelo: "movimientos", campo: "monto" }, datos), 350);
  assert.equal(calcular({ operacion: "conteo", modelo: "movimientos" }, datos), 3);
  assert.equal(calcular({ operacion: "conteo", modelo: "movimientos", campo: "observaciones" }, datos), 1);
  assert.equal(calcular({ operacion: "promedio", modelo: "movimientos", campo: "monto" }, datos), 350 / 3);
  assert.equal(calcular({ operacion: "minimo", modelo: "movimientos", campo: "monto" }, datos), 50);
  assert.equal(calcular({ operacion: "maximo", modelo: "movimientos", campo: "monto" }, datos), 200);
});

test("la serie mensual acumulada ordena y acumula los movimientos", () => {
  const puntos = serieGrafica({
    tipo: "grafico", visualizacion: "linea", titulo: "Evolución", modelo: "movimientos",
    eje_x: "fecha", agrupacion: "mes", acumulado: true,
    calculo: { operacion: "suma", modelo: "movimientos", campo: "monto" }, datos: [],
  }, conMovimientos());
  assert.deepEqual(puntos.map((punto) => punto.valor), [150, 350]);
  assert.equal(puntos.length, 2);
});

test("el formulario rechaza obligatorios, límites, fechas y opciones inválidas", () => {
  assert.match(validarValores(movimiento, {
    proyecto: "", monto: -1, fecha: "2026-02-30", estado: "Perdido",
  }) ?? "", /Proyecto/);
  assert.match(validarValores(movimiento, {
    proyecto: "Norte", monto: -1, fecha: "2026-01-10", estado: "Activo",
  }) ?? "", /Monto/);
  assert.match(validarValores(movimiento, {
    proyecto: "Norte", monto: 10, fecha: "2026-02-30", estado: "Activo",
  }) ?? "", /Fecha/);
  assert.match(validarValores(movimiento, {
    proyecto: "Norte", monto: 10, fecha: "2026-01-10", estado: "Perdido",
  }) ?? "", /Estado/);
  assert.equal(validarValores(movimiento, {
    proyecto: "Norte", monto: 10, fecha: "2026-01-10", estado: "Activo",
  }), null);
});

test("guardar y recargar recupera los registros y sus cálculos", () => {
  const memoria = new AlmacenMemoria();
  const inicial = cargarAlmacen(app, memoria);
  const registros = agregarRegistro(inicial.datos, movimiento, {
    proyecto: "Norte", monto: "125.5", fecha: "2026-11-27", estado: "Activo",
  });
  const actualizado = { ...inicial.datos, movimientos: registros };
  assert.equal(guardarAlmacen(app, actualizado, memoria), "");
  const recuperado = cargarAlmacen(app, memoria);
  assert.deepEqual(recuperado.datos, actualizado);
  assert.equal(calcular({ operacion: "suma", modelo: "movimientos", campo: "monto" }, recuperado.datos), 125.5);
});

test("una semilla actualizada reemplaza la copia guardada sin borrar registros del usuario", () => {
  const memoria = new AlmacenMemoria();
  const valores = (proyecto: string) => ({
    proyecto, monto: 10, fecha: "2026-01-10", estado: "Activo",
  });
  const appAntigua = {
    ...app,
    modelos: [{ ...movimiento, registros: [{ origen: "plan" as const, valores: valores("Antiguo") }] }],
  };
  const inicial = cargarAlmacen(appAntigua, memoria).datos;
  const conUsuario = {
    movimientos: [
      ...agregarRegistro(inicial, movimiento, valores("Usuario")),
      ...inicial.movimientos,
    ],
  };
  assert.equal(guardarAlmacen(appAntigua, conUsuario, memoria), "");

  const appNueva = {
    ...app,
    modelos: [{ ...movimiento, registros: [{ origen: "plan" as const, valores: valores("Nuevo") }] }],
  };
  const recuperado = cargarAlmacen(appNueva, memoria);
  assert.deepEqual(recuperado.datos.movimientos.map((registro) => registro.valores.proyecto),
    ["Nuevo", "Usuario"]);
  assert.equal(recuperado.error, "");
});

test("una semilla sin cambios conserva las modificaciones del usuario", () => {
  const memoria = new AlmacenMemoria();
  const appConSemilla = {
    ...app,
    modelos: [{ ...movimiento, registros: [{ origen: "plan" as const, valores: {
      proyecto: "Semilla", monto: 10, fecha: "2026-01-10", estado: "Activo",
    } }] }],
  };
  const inicial = cargarAlmacen(appConSemilla, memoria).datos;
  const semilla = inicial.movimientos[0];
  const cambiado = moverRegistro(inicial, "movimientos", semilla.id, "estado", "Cerrado");
  assert.equal(guardarAlmacen(appConSemilla, cambiado, memoria), "");
  const recuperado = cargarAlmacen(appConSemilla, memoria);
  assert.equal(recuperado.datos.movimientos[0].valores.estado, "Cerrado");
});

test("una semilla eliminada no reaparece al recargar y un cambio de semilla sí entra", () => {
  const memoria = new AlmacenMemoria();
  const valores = (proyecto: string) => ({
    proyecto, monto: 10, fecha: "2026-01-10", estado: "Activo",
  });
  const appAntigua = {
    ...app,
    modelos: [{ ...movimiento, registros: [{ origen: "plan" as const, valores: valores("Antiguo") }] }],
  };
  const inicial = cargarAlmacen(appAntigua, memoria).datos;
  const eliminado = motor.eliminarRegistro(appAntigua, inicial, "movimientos", inicial.movimientos[0].id);
  assert.deepEqual(eliminado.movimientos, []);
  assert.equal(guardarAlmacen(appAntigua, eliminado, memoria), "");
  assert.deepEqual(cargarAlmacen(appAntigua, memoria).datos.movimientos, []);

  const appNueva = {
    ...app,
    modelos: [{ ...movimiento, registros: [{ origen: "plan" as const, valores: valores("Nuevo") }] }],
  };
  assert.deepEqual(cargarAlmacen(appNueva, memoria).datos.movimientos.map((registro) => registro.valores.proyecto),
    ["Nuevo"]);
});

test("mover una tarjeta cambia el registro persistente sin tocar los demás", () => {
  const memoria = new AlmacenMemoria();
  const datos = conMovimientos();
  const cambiado = moverRegistro(datos, "movimientos", "m1", "estado", "Cerrado");
  assert.equal(cambiado.movimientos[0].valores.estado, "Cerrado");
  assert.equal(datos.movimientos[0].valores.estado, "Activo");
  assert.deepEqual(cambiado.movimientos[1], datos.movimientos[1]);
  assert.equal(guardarAlmacen(app, cambiado, memoria), "");
  const recuperado = cargarAlmacen(app, memoria);
  assert.equal(recuperado.datos.movimientos[0].valores.estado, "Cerrado");
  assert.deepEqual(recuperado.datos.movimientos[1], datos.movimientos[1]);
});

test("guardar sin persistencia no finge que escribió", () => {
  const memoria = new AlmacenMemoria();
  const sinPersistencia = { ...app, persistencia: false };
  const error = guardarAlmacen(sinPersistencia, conMovimientos(), memoria);
  assert.match(error, /persistencia/i);
  assert.equal(memoria.getItem(app.clave_almacenamiento), null);
});

const accionCarrito = {
  id: "carrito-compras", tipo: "carrito", pantalla: "catalogo", modelo: "productos",
  campo_titulo: "nombre", campo_precio: "precio", campo_stock: "stock",
} as motor.AccionApp;

const accionCheckout = {
  id: "confirmar-pedido", tipo: "checkout", pantalla: "carrito", carrito: "carrito-compras",
  modelo: "pedidos", modelo_lineas: "lineas-pedido", campo_total: "total", campo_fecha: "fecha",
  campos_linea: { producto: "producto", pedido: "pedido", cantidad: "cantidad",
    precio: "precio-unitario", subtotal: "subtotal" },
} as motor.AccionApp;

const appTienda = {
  ...app,
  titulo: "Tienda",
  clave_almacenamiento: "tienda_pruebas",
  modelos: [
    {
      id: "productos", titulo: "Productos", registros: [], campos: [
        { id: "nombre", etiqueta: "Nombre", tipo: "texto" as const, obligatorio: true },
        { id: "precio", etiqueta: "Precio", tipo: "numero" as const, obligatorio: true, min: 0, decimales: 2 },
        { id: "stock", etiqueta: "Stock", tipo: "numero" as const, obligatorio: true, min: 0, entero: true },
      ],
    },
    {
      id: "pedidos", titulo: "Pedidos", registros: [], campos: [
        { id: "total", etiqueta: "Total", tipo: "numero" as const, obligatorio: true, min: 0 },
        { id: "fecha", etiqueta: "Fecha", tipo: "fecha" as const, obligatorio: true },
      ],
    },
    {
      id: "lineas-pedido", titulo: "Líneas", registros: [], campos: [
        { id: "producto", etiqueta: "Producto", tipo: "referencia" as const, obligatorio: true, modelo: "productos" },
        { id: "pedido", etiqueta: "Pedido", tipo: "referencia" as const, obligatorio: true, modelo: "pedidos" },
        { id: "cantidad", etiqueta: "Cantidad", tipo: "numero" as const, obligatorio: true, min: 1, entero: true },
        { id: "precio-unitario", etiqueta: "Precio unitario", tipo: "numero" as const, obligatorio: true, min: 0 },
        { id: "subtotal", etiqueta: "Subtotal", tipo: "numero" as const, obligatorio: true, min: 0 },
      ],
    },
  ],
  acciones: [accionCarrito, accionCheckout],
} as AppDatos;

function conProductos(): AlmacenDatos {
  return {
    productos: [
      { id: "p1", valores: { nombre: "Teclado", precio: 10, stock: 5 } },
      { id: "p2", valores: { nombre: "Ratón", precio: 20.5, stock: 2 } },
    ],
    pedidos: [],
    "lineas-pedido": [],
  };
}

test("crud edita y elimina registros sin mutar el almacén anterior", () => {
  const datos = conMovimientos();
  const editado = motor.editarRegistro(datos, movimiento, "m1", {
    proyecto: "Norte editado", monto: 125, fecha: "2026-01-10", estado: "Activo",
  });
  assert.equal(editado[0].valores.proyecto, "Norte editado");
  assert.equal(editado[0].valores.monto, 125);
  assert.equal(datos.movimientos[0].valores.proyecto, "Norte");
  assert.deepEqual(editado[1], datos.movimientos[1]);
  const eliminado = motor.eliminarRegistro(app, datos, movimiento.id, "m1");
  assert.deepEqual(eliminado.movimientos.map((registro) => registro.id), ["m2", "m3"]);
  assert.equal(datos.movimientos.length, 3);
});

test("la búsqueda filtra por varios campos y no inventa coincidencias", () => {
  const datos = conMovimientos();
  assert.deepEqual(motor.filtrarRegistros(datos, movimiento, "revisar", ["observaciones"])
    .map((registro) => registro.id), ["m1"]);
  assert.deepEqual(motor.filtrarRegistros(datos, movimiento, "sur", ["proyecto"])
    .map((registro) => registro.id), ["m2"]);
  assert.deepEqual(motor.filtrarRegistros(datos, movimiento, "", ["proyecto"]), datos.movimientos);
  assert.deepEqual(motor.filtrarRegistros(datos, movimiento, "no existe", ["proyecto"]), []);
});

test("enteros, precisiones y referencias se validan con el almacén real", () => {
  const datos = conProductos();
  assert.match(motor.validarValores(appTienda.modelos[0], {
    nombre: "Teclado", precio: 10.125, stock: 1.5,
  }) ?? "", /entero/i);
  assert.match(motor.validarValores(appTienda.modelos[0], {
    nombre: "Teclado", precio: 10.125, stock: 2,
  }) ?? "", /decimal/i);
  assert.match(motor.validarValores(appTienda.modelos[2], {
    producto: "fantasma", pedido: "pedido-1", cantidad: 1,
    "precio-unitario": 10, subtotal: 10,
  }, datos) ?? "", /referencia|producto/i);
});

test("crear un registro exige que sus referencias existan", () => {
  const datos = {
    ...conProductos(),
    pedidos: [{ id: "pedido-1", valores: { total: 10, fecha: "2026-11-29" } }],
  };
  const valores = {
    producto: "p1", pedido: "pedido-1", cantidad: 1, "precio-unitario": 10, subtotal: 10,
  };
  assert.throws(() => motor.agregarRegistro(datos, appTienda.modelos[2], {
    ...valores, pedido: "pedido-fantasma",
  }), /referencia|pedido/i);
  const registros = motor.agregarRegistro(datos, appTienda.modelos[2], valores);
  assert.equal(registros.length, 1);
  assert.equal(registros[0].valores.pedido, "pedido-1");
});

test("recargar valida referencias aunque el modelo referido se declare después", () => {
  const memoria = new AlmacenMemoria();
  const appInvertida = { ...appTienda, modelos: [...appTienda.modelos].reverse() };
  const datos = {
    ...conProductos(),
    pedidos: [
      { id: "pedido-1", valores: { total: 10, fecha: "2026-11-29" } },
      { id: "pedido-roto", valores: { total: -1, fecha: "2026-11-29" } },
    ],
    "lineas-pedido": [
      { id: "linea-1", valores: {
        producto: "p1", pedido: "pedido-1", cantidad: 1, "precio-unitario": 10, subtotal: 10,
      } },
      { id: "linea-rota", valores: {
        producto: "p1", pedido: "pedido-roto", cantidad: 1, "precio-unitario": 10, subtotal: 10,
      } },
    ],
  };
  assert.equal(guardarAlmacen(appInvertida, datos, memoria), "");
  const recuperado = cargarAlmacen(appInvertida, memoria);
  assert.deepEqual(recuperado.datos.pedidos.map((registro) => registro.id), ["pedido-1"]);
  assert.deepEqual(recuperado.datos["lineas-pedido"].map((registro) => registro.id), ["linea-1"]);
  assert.match(recuperado.error, /ignoraron registros guardados incompatibles/i);
});

test("el carrito añade, cambia, quita y calcula líneas reales", () => {
  const original = conProductos();
  const agregado = motor.agregarAlCarrito(appTienda, original, accionCarrito, "p1", 2);
  const dos = motor.agregarAlCarrito(appTienda, agregado, accionCarrito, "p2", 1);
  assert.deepEqual(original["__dark_carrito__"], undefined);
  assert.equal(motor.totalCarrito(appTienda, dos, accionCarrito), 40.5);
  const cambiado = motor.cambiarCantidadCarrito(appTienda, dos, accionCarrito, "p1", 3);
  assert.equal(motor.totalCarrito(appTienda, cambiado, accionCarrito), 50.5);
  const quitado = motor.quitarDelCarrito(appTienda, cambiado, accionCarrito, "p2");
  assert.equal(motor.totalCarrito(appTienda, quitado, accionCarrito), 30);
  assert.throws(() => motor.agregarAlCarrito(appTienda, original, accionCarrito, "p1", 6), /stock/i);
  assert.throws(() => motor.cambiarCantidadCarrito(appTienda, dos, accionCarrito, "p1", 1.5), /entero/i);
});

test("el catálogo solo ofrece productos con precio y stock utilizables", () => {
  const datos = conProductos();
  datos.productos.push(
    { id: "sin-precio", valores: { nombre: "Sin precio", precio: null, stock: 2 } },
    { id: "precio-negativo", valores: { nombre: "Negativo", precio: -1, stock: 2 } },
    { id: "sin-stock", valores: { nombre: "Sin stock", precio: 10, stock: 0 } },
    { id: "stock-roto", valores: { nombre: "Stock roto", precio: 10, stock: 1.5 } },
    { id: "disponible", valores: { nombre: "Disponible", precio: 0, stock: 1 } },
  );
  assert.deepEqual(datos.productos.filter((registro) =>
    motor.productoDisponibleParaCarrito(registro, accionCarrito)).map((registro) => registro.id),
  ["p1", "p2", "disponible"]);
});

test("eliminar un producto retira su línea del carrito sin mutar el original", () => {
  const conCarrito = motor.agregarAlCarrito(appTienda, conProductos(), accionCarrito, "p1", 2);
  const eliminado = motor.eliminarRegistro(appTienda, conCarrito, "productos", "p1");
  assert.deepEqual(eliminado["__dark_carrito__"], []);
  assert.equal(motor.totalCarrito(appTienda, eliminado, accionCarrito), 0);
  assert.match(motor.checkoutAtomico(
    appTienda, eliminado, accionCheckout, new Date("2026-11-29T12:00:00Z")).error, /vacío/i);
  assert.deepEqual(conCarrito["__dark_carrito__"], [{ productoId: "p1", cantidad: 2 }]);
  assert.equal(conCarrito.productos.length, 2);
});

test("recargar descarta líneas de carrito cuyo producto ya no existe", () => {
  const memoria = new AlmacenMemoria();
  const datos = {
    ...conProductos(),
    productos: [],
    "__dark_carrito__": [{ productoId: "p1", cantidad: 1 }],
  };
  assert.equal(guardarAlmacen(appTienda, datos, memoria), "");
  const recuperado = cargarAlmacen(appTienda, memoria);
  assert.deepEqual(recuperado.datos["__dark_carrito__"], []);
  assert.equal(motor.totalCarrito(appTienda, recuperado.datos, accionCarrito), 0);
  assert.match(recuperado.error, /ignoraron registros guardados incompatibles/i);
});

test("eliminar un registro referenciado no deja dependencias huérfanas", () => {
  const datos = {
    ...conProductos(),
    pedidos: [{ id: "pedido-1", valores: { total: 10, fecha: "2026-11-29" } }],
    "lineas-pedido": [{ id: "linea-1", valores: {
      producto: "p1", pedido: "pedido-1", cantidad: 1, "precio-unitario": 10, subtotal: 10,
    } }],
  };
  assert.throws(() => motor.eliminarRegistro(appTienda, datos, "productos", "p1"), /refer|usado/i);
  assert.equal(datos.productos.length, 2);
  assert.equal(datos["lineas-pedido"].length, 1);
});

test("el checkout descuenta stock y no confirma cantidades que lo superan", () => {
  const original = conProductos();
  const conCarrito = motor.agregarAlCarrito(appTienda, original, accionCarrito, "p1", 2);
  const resultado = motor.checkoutAtomico(
    appTienda, conCarrito, accionCheckout, new Date("2026-11-29T12:00:00Z"));
  assert.equal(resultado.error, "");
  assert.equal(resultado.datos.productos.find((producto) => producto.id === "p1")?.valores.stock, 3);
  assert.equal(original.productos.find((producto) => producto.id === "p1")?.valores.stock, 5);
  const excedido = {
    ...resultado.datos,
    "__dark_carrito__": [{ productoId: "p1", cantidad: 4 }],
  };
  const rechazado = motor.checkoutAtomico(
    appTienda, excedido, accionCheckout, new Date("2026-11-29T12:00:00Z"));
  assert.match(rechazado.error, /stock/i);
  assert.equal(rechazado.datos, excedido);
  assert.equal(rechazado.datos.pedidos.length, 1);
});

test("el checkout crea pedido y líneas referenciadas, deriva totales y vacía el carrito", () => {
  const memoria = new AlmacenMemoria();
  const original = conProductos();
  const conCarrito = motor.agregarAlCarrito(appTienda, original, accionCarrito, "p1", 2);
  const resultado = motor.checkoutAtomico(
    appTienda, conCarrito, accionCheckout, new Date("2026-11-29T12:00:00Z"));
  assert.equal(resultado.error, "");
  assert.equal(resultado.total, 20);
  assert.equal(resultado.datos.pedidos.length, 1);
  assert.equal(resultado.datos.pedidos[0].valores.total, 20);
  assert.equal(resultado.datos.pedidos[0].valores.fecha, "2026-11-29");
  assert.equal(resultado.datos["lineas-pedido"].length, 1);
  const linea = resultado.datos["lineas-pedido"][0];
  assert.equal(linea.valores.producto, "p1");
  assert.equal(linea.valores.pedido, resultado.datos.pedidos[0].id);
  assert.equal(linea.valores.cantidad, 2);
  assert.equal(linea.valores["precio-unitario"], 10);
  assert.equal(linea.valores.subtotal, 20);
  assert.deepEqual(resultado.datos["__dark_carrito__"], []);
  assert.equal(conCarrito.pedidos.length, 0);
  assert.equal(guardarAlmacen(appTienda, resultado.datos, memoria), "");
  assert.deepEqual(cargarAlmacen(appTienda, memoria).datos, resultado.datos);
  assert.match(motor.checkoutAtomico(
    appTienda, resultado.datos, accionCheckout, new Date("2026-11-29T12:00:00Z")).error, /vacío/i);
});

const accionAcceso = {
  id: "acceso-usuarios", tipo: "acceso-local", pantalla: "cuenta", modelo: "usuarios",
  campo_usuario: "correo", campos: ["nombre", "correo"],
} as motor.AccionApp;

const appAcceso = {
  ...app,
  clave_almacenamiento: "acceso_pruebas",
  modelos: [{
    id: "usuarios", titulo: "Usuarios", registros: [], campos: [
      { id: "nombre", etiqueta: "Nombre", tipo: "texto" as const, obligatorio: true },
      { id: "correo", etiqueta: "Correo", tipo: "texto" as const, obligatorio: true },
    ],
  }],
  acciones: [accionAcceso],
} as AppDatos;

test("el acceso local registra e inicia sesión sin guardar contraseña ni sesión", async () => {
  const memoria = new AlmacenMemoria();
  const registro = await motor.registrarUsuarioLocal(
    appAcceso, { usuarios: [] }, accionAcceso,
    { nombre: "Ada", correo: "ada@example.test" }, "clave-larga-de-prueba");
  assert.equal(registro.error, "");
  assert.equal(guardarAlmacen(appAcceso, registro.datos, memoria), "");
  const textoGuardado = memoria.getItem(appAcceso.clave_almacenamiento) ?? "";
  assert.doesNotMatch(textoGuardado, /clave-larga-de-prueba/);
  assert.doesNotMatch(textoGuardado, /__dark_sesion__/);
  const datos = cargarAlmacen(appAcceso, memoria).datos;
  const sesion = await motor.iniciarSesionLocal(
    appAcceso, datos, accionAcceso, "ada@example.test", "clave-larga-de-prueba");
  assert.equal(sesion.error, "");
  assert.equal(sesion.sesion?.usuario, "ada@example.test");
  const incorrecta = await motor.iniciarSesionLocal(
    appAcceso, datos, accionAcceso, "ada@example.test", "incorrecta");
  assert.equal(incorrecta.sesion, null);
  assert.match(incorrecta.error, /contraseña/i);
  assert.equal(motor.cerrarSesionLocal(), null);
});

test("eliminar un usuario retira sus credenciales locales", async () => {
  const registro = await motor.registrarUsuarioLocal(
    appAcceso, { usuarios: [] }, accionAcceso,
    { nombre: "Ada", correo: "ada@example.test" }, "clave-larga-de-prueba");
  assert.equal(registro.error, "");
  const usuario = registro.datos.usuarios[0];
  const eliminado = motor.eliminarRegistro(
    appAcceso, registro.datos, "usuarios", usuario.id);

  assert.deepEqual(eliminado.usuarios, []);
  assert.deepEqual(eliminado["__dark_credenciales__"], {});
  assert.equal(registro.datos.usuarios.length, 1);
  assert.equal(Object.keys(registro.datos["__dark_credenciales__"] ?? {}).length, 1);
  const sesion = await motor.iniciarSesionLocal(
    appAcceso, eliminado, accionAcceso, "ada@example.test", "clave-larga-de-prueba");
  assert.equal(sesion.sesion, null);
  assert.match(sesion.error, /usuario|contraseña/i);
});

test("editar un usuario reasigna su credencial y rechaza duplicados normalizados", async () => {
  const ada = await motor.registrarUsuarioLocal(
    appAcceso, { usuarios: [] }, accionAcceso,
    { nombre: "Ada", correo: "ada@example.test" }, "clave-larga-de-prueba");
  const grace = await motor.registrarUsuarioLocal(
    appAcceso, ada.datos, accionAcceso,
    { nombre: "Grace", correo: "grace@example.test" }, "otra-clave-larga");
  assert.equal(grace.error, "");
  const usuario = grace.datos.usuarios.find((registro) => registro.valores.correo === "ada@example.test")!;
  const editado = motor.editarRegistroConCredenciales(
    appAcceso, grace.datos, appAcceso.modelos[0], usuario.id,
    { nombre: "Ada Lovelace", correo: " ADA.NUEVO@example.test " });
  assert.equal(editado.usuarios.find((registro) => registro.id === usuario.id)?.valores.correo,
    "ADA.NUEVO@example.test");
  assert.equal(Object.hasOwn(editado["__dark_credenciales__"] ?? {},
    JSON.stringify(["acceso-usuarios", "usuarios", "ada@example.test"])), false);
  assert.equal(Object.keys(editado["__dark_credenciales__"] ?? {}).length, 2);
  const anterior = await motor.iniciarSesionLocal(
    appAcceso, editado, accionAcceso, "ada@example.test", "clave-larga-de-prueba");
  assert.equal(anterior.sesion, null);
  const renovada = await motor.iniciarSesionLocal(
    appAcceso, editado, accionAcceso, "ada.nuevo@example.test", "clave-larga-de-prueba");
  assert.equal(renovada.error, "");
  assert.equal(renovada.sesion?.usuario, "ADA.NUEVO@example.test");
  assert.throws(() => motor.editarRegistroConCredenciales(
    appAcceso, editado, appAcceso.modelos[0], usuario.id,
    { nombre: "Ada", correo: " GRACE@example.test " }), /ya existe|identificador/i);
});

test("el registro local conserva cambios confirmados durante PBKDF2", async () => {
  const appConcurrente = {
    ...appAcceso,
    modelos: [...appAcceso.modelos, {
      id: "mensajes", titulo: "Mensajes", registros: [],
      campos: [{ id: "texto", etiqueta: "Texto", tipo: "texto" as const, obligatorio: true }],
    }],
  } as AppDatos;
  let actual: AlmacenDatos = { usuarios: [], mensajes: [] };
  const derivarOriginal = globalThis.crypto.subtle.deriveBits.bind(globalThis.crypto.subtle);
  let avisarDerivacion: () => void = () => {};
  let continuarDerivacion: () => void = () => {};
  const derivacionIniciada = new Promise<void>((resolver) => { avisarDerivacion = resolver; });
  const derivacionPermitida = new Promise<void>((resolver) => { continuarDerivacion = resolver; });
  globalThis.crypto.subtle.deriveBits = async (...argumentos: Parameters<typeof derivarOriginal>) => {
    avisarDerivacion();
    await derivacionPermitida;
    return derivarOriginal(...argumentos);
  };
  try {
    const registro = motor.registrarUsuarioLocal(
      appConcurrente, actual, accionAcceso,
      { nombre: "Ada", correo: "ada@example.test" }, "clave-larga-de-prueba",
      () => actual);
    await derivacionIniciada;
    actual = {
      ...actual,
      mensajes: [{ id: "mensaje-1", valores: { texto: "Cambio confirmado" } }],
    };
    continuarDerivacion();
    const resultado = await registro;

    assert.equal(resultado.error, "");
    assert.equal(resultado.datos.usuarios.length, 1);
    assert.deepEqual(resultado.datos.mensajes, actual.mensajes);
  } finally {
    globalThis.crypto.subtle.deriveBits = derivarOriginal;
    continuarDerivacion();
  }
});

test("un mensaje local guarda el formulario y no declara un envío", () => {
  const accion = {
    id: "contacto-local", tipo: "mensajes_locales", pantalla: "contacto", modelo: "mensajes",
    campos: ["nombre", "correo", "mensaje"], boton_abrir: "Guardar mensaje local",
    aviso: "No se envía.",
  } as motor.AccionApp;
  const appMensajes = {
    ...app,
    clave_almacenamiento: "mensajes_pruebas",
    modelos: [{
      id: "mensajes", titulo: "Mensajes", registros: [], campos: [
        { id: "nombre", etiqueta: "Nombre", tipo: "texto" as const, obligatorio: true },
        { id: "correo", etiqueta: "Correo", tipo: "texto" as const, obligatorio: true },
        { id: "mensaje", etiqueta: "Mensaje", tipo: "area" as const, obligatorio: true },
      ],
    }],
    acciones: [accion],
  } as AppDatos;
  const memoria = new AlmacenMemoria();
  const datos = motor.guardarMensajeLocal(appMensajes, { mensajes: [] }, accion,
    { nombre: "Ana", correo: "ana@example.test", mensaje: "Consulta local" });
  assert.equal(datos.mensajes.length, 1);
  assert.equal(datos.mensajes[0].valores.mensaje, "Consulta local");
  assert.equal(guardarAlmacen(appMensajes, datos, memoria), "");
  assert.equal(cargarAlmacen(appMensajes, memoria).datos.mensajes.length, 1);
});
