import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { AddressInfo } from "node:net";
import { crearServidor } from "../servidor/servidor.ts";
import type { AppDatos } from "../datos.ts";

const APP = {
  titulo: "Tienda de prueba", descripcion: "", idioma: "es", personalidad: "tecnica",
  navegacion: "superior", fondo3d: false, objetos3d: [], persistencia: true,
  clave_almacenamiento: "dark_app_prueba", servidor: { activo: true },
  direccion_visual: { densidad: "equilibrada", cabecera: "marca", forma: "angular",
    paleta: { fondo: "#000000", texto: "#ffffff", acento: "#00ffff", linea: "#333333",
      muted: "#999999", negativo: "#ff8a7a", acento_fg: "#000000" } },
  modelos: [
    { id: "productos", titulo: "Productos", registros: [], campos: [
      { id: "nombre", etiqueta: "Nombre", tipo: "texto", obligatorio: true },
      { id: "precio", etiqueta: "Precio", tipo: "numero", obligatorio: true, min: 0 },
      { id: "stock", etiqueta: "Stock", tipo: "numero", obligatorio: true, entero: true, min: 0 }] },
    { id: "pedidos", titulo: "Pedidos", registros: [], campos: [
      { id: "total", etiqueta: "Total", tipo: "numero", obligatorio: true, min: 0 },
      { id: "fecha", etiqueta: "Fecha", tipo: "fecha", obligatorio: true }] },
    { id: "lineas", titulo: "Líneas", registros: [], campos: [
      { id: "producto", etiqueta: "Producto", tipo: "referencia", modelo: "productos", obligatorio: true },
      { id: "pedido", etiqueta: "Pedido", tipo: "referencia", modelo: "pedidos", obligatorio: true },
      { id: "cantidad", etiqueta: "Cantidad", tipo: "numero", entero: true, obligatorio: true },
      { id: "precio", etiqueta: "Precio", tipo: "numero", obligatorio: true }] },
    { id: "usuarios", titulo: "Usuarios", registros: [], campos: [
      { id: "email", etiqueta: "Email", tipo: "texto", obligatorio: true }] },
  ],
  acciones: [
    { id: "gestionar", tipo: "crud", pantalla: "inicio", modelo: "productos", campo_titulo: "nombre",
      campos: ["nombre", "precio", "stock"], permitir_editar: true, permitir_eliminar: false },
    { id: "carrito", tipo: "carrito", pantalla: "inicio", modelo: "productos", campo_titulo: "nombre",
      campo_precio: "precio", campo_stock: "stock" },
    { id: "pagar", tipo: "checkout", pantalla: "inicio", carrito: "carrito", modelo: "pedidos",
      modelo_lineas: "lineas", campo_total: "total", campo_fecha: "fecha",
      campos_linea: { producto: "producto", pedido: "pedido", cantidad: "cantidad", precio: "precio" } },
    { id: "acceso", tipo: "acceso-local", pantalla: "inicio", modelo: "usuarios", campo_usuario: "email" },
  ],
  secciones: [{ id: "inicio", titulo: "Inicio", bloques: [{ tipo: "texto", origen: "plan", texto: "Hola" }] }],
} as unknown as AppDatos;

/** F2: la primera cuenta administra el catálogo y los pedidos llevan estado y cliente. */
const APP_ADMIN = structuredClone(APP) as unknown as Record<string, any>;
APP_ADMIN.servidor = { activo: true, admin: "primer_usuario" };
APP_ADMIN.modelos[1].campos.push(
  { id: "estado", etiqueta: "Estado", tipo: "seleccion", obligatorio: true,
    opciones: ["Pendiente de pago", "Pagado", "Enviado", "Cancelado"] },
  { id: "cliente", etiqueta: "Cliente", tipo: "texto", obligatorio: true });
APP_ADMIN.acciones[0].solo_admin = true;
APP_ADMIN.acciones[0].permitir_eliminar = true;
Object.assign(APP_ADMIN.acciones[2], { estados: true, campo_estado: "estado", campo_cliente: "cliente" });

async function levantar(rutaDb = ":memory:", app: AppDatos = APP) {
  const servidor = crearServidor({ app, rutaDb });
  await new Promise<void>((listo) => servidor.listen(0, "127.0.0.1", listo));
  const base = `http://127.0.0.1:${(servidor.address() as AddressInfo).port}`;
  return { servidor, base, cerrar: () => new Promise<void>((listo) => servidor.close(() => listo())) };
}

/** Un navegador mínimo: guarda la cookie de sesión entre peticiones. */
function cliente(base: string) {
  let cookie = "";
  const pedir = async (ruta: string, cuerpo?: unknown, cabeceras: Record<string, string> = {}) => {
    const respuesta = await fetch(base + ruta, {
      method: cuerpo === undefined ? "GET" : "POST",
      headers: { ...(cuerpo === undefined ? {} : { "Content-Type": "application/json" }),
        ...(cookie ? { Cookie: cookie } : {}), ...cabeceras },
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    });
    const fijada = respuesta.headers.get("set-cookie");
    if (fijada) cookie = fijada.split(";")[0];
    return { estado: respuesta.status, cuerpo: await respuesta.json(), cookieFijada: fijada };
  };
  return { pedir, operar: (operacion: unknown) => pedir("/api/operacion", { operacion }) };
}

test("registro e inicio de sesión: la cookie es httpOnly y las credenciales no salen", async () => {
  const { base, cerrar } = await levantar();
  try {
    const navegador = cliente(base);
    const inicial = await navegador.pedir("/api/estado");
    assert.equal(inicial.estado, 200);
    assert.match(inicial.cookieFijada ?? "", /HttpOnly/);
    assert.match(inicial.cookieFijada ?? "", /SameSite=Lax/);
    const registro = await navegador.pedir("/api/registro",
      { accion: "acceso", valores: { email: "ana@prueba.test" }, contrasena: "clave-segura" });
    assert.equal(registro.estado, 200);
    assert.equal(registro.cuerpo.datos.usuarios.length, 1);
    assert.equal(registro.cuerpo.datos.__dark_credenciales__, undefined, "las credenciales no viajan");
    const login = await navegador.pedir("/api/login",
      { accion: "acceso", usuario: "ANA@prueba.test", contrasena: "clave-segura" });
    assert.equal(login.estado, 200);
    assert.equal(login.cuerpo.sesion.usuario, "ana@prueba.test");
    const tras = await navegador.pedir("/api/estado");
    assert.equal(tras.cuerpo.sesion.usuario, "ana@prueba.test", "la sesión sigue en el servidor");
    const salir = await navegador.pedir("/api/logout", {});
    assert.equal(salir.cuerpo.sesion, null);
  } finally {
    await cerrar();
  }
});

test("una contraseña mala no entra y cinco fallos bloquean un minuto", async () => {
  const { base, cerrar } = await levantar();
  try {
    const navegador = cliente(base);
    await navegador.pedir("/api/registro",
      { accion: "acceso", valores: { email: "ana@prueba.test" }, contrasena: "clave-segura" });
    for (let intento = 0; intento < 5; intento++) {
      const fallo = await navegador.pedir("/api/login",
        { accion: "acceso", usuario: "ana@prueba.test", contrasena: "otra" });
      assert.equal(fallo.estado, 401);
    }
    const bloqueado = await navegador.pedir("/api/login",
      { accion: "acceso", usuario: "ana@prueba.test", contrasena: "clave-segura" });
    assert.equal(bloqueado.estado, 429);
  } finally {
    await cerrar();
  }
});

test("el carrito es de cada visitante y el checkout descuenta el stock en el servidor", async () => {
  const { base, cerrar } = await levantar();
  try {
    const ana = cliente(base);
    const beto = cliente(base);
    const creado = await ana.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "Ryzen 7", precio: "449.99", stock: "5" } });
    assert.equal(creado.estado, 200);
    const producto = creado.cuerpo.datos.productos[0].id;
    await ana.operar({ tipo: "carrito-agregar", accion: "carrito", producto, cantidad: 1 });
    const enCarrito = await ana.operar({ tipo: "carrito-cambiar", accion: "carrito", producto, cantidad: 2 });
    assert.deepEqual(enCarrito.cuerpo.datos.__dark_carrito__, [{ productoId: producto, cantidad: 2 }]);
    const otro = await beto.pedir("/api/estado");
    assert.deepEqual(otro.cuerpo.datos.__dark_carrito__, [], "el carrito de Ana no es el de Beto");
    const pagado = await ana.operar({ tipo: "checkout", accion: "pagar" });
    assert.equal(pagado.estado, 200);
    assert.equal(pagado.cuerpo.datos.productos[0].valores.stock, 3);
    assert.equal(pagado.cuerpo.datos.pedidos[0].valores.total, 899.98);
    assert.deepEqual(pagado.cuerpo.datos.__dark_carrito__, []);
    const visto = await beto.pedir("/api/estado");
    assert.equal(visto.cuerpo.datos.productos[0].valores.stock, 3, "el stock es uno solo para todos");
  } finally {
    await cerrar();
  }
});

test("el servidor rechaza lo que la app no permite, aunque el navegador lo pida", async () => {
  const { base, cerrar } = await levantar();
  try {
    const navegador = cliente(base);
    const creado = await navegador.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "GPU", precio: "10", stock: "1" } });
    const id = creado.cuerpo.datos.productos[0].id;
    const borrar = await navegador.operar({ tipo: "eliminar", accion: "gestionar", registro: id });
    assert.equal(borrar.estado, 400, "la acción no permite eliminar");
    const ajeno = await navegador.operar({ tipo: "agregar", modelo: "pedidos",
      valores: { total: 0, fecha: "2026-11-30" } });
    assert.equal(ajeno.estado, 400, "no hay formulario ni crud de pedidos");
    const invalido = await navegador.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "", precio: "-1", stock: "1" } });
    assert.equal(invalido.estado, 400, "la validación es la misma que en el navegador");
    const sinStock = await navegador.operar({ tipo: "carrito-agregar", accion: "carrito", producto: id, cantidad: 9 });
    assert.equal(sinStock.estado, 400);
    const origen = await navegador.pedir("/api/operacion", { operacion: { tipo: "checkout", accion: "pagar" } },
      { Origin: "http://sitio-ajeno.test" });
    assert.equal(origen.estado, 403);
    const recorrido = await fetch(base + "/..%2f..%2fdatos/app.db");
    assert.notEqual(recorrido.status, 200);
  } finally {
    await cerrar();
  }
});

test("las cuentas y los datos sobreviven a reiniciar el servidor", async () => {
  const carpeta = mkdtempSync(join(tmpdir(), "dark-servidor-"));
  const rutaDb = join(carpeta, "datos", "app.db");
  try {
    const primero = await levantar(rutaDb);
    const navegador = cliente(primero.base);
    await navegador.pedir("/api/registro",
      { accion: "acceso", valores: { email: "ana@prueba.test" }, contrasena: "clave-segura" });
    await navegador.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "RAM 32 GB", precio: "99", stock: "4" } });
    await primero.cerrar();

    const segundo = await levantar(rutaDb);
    try {
      const otro = cliente(segundo.base);
      const login = await otro.pedir("/api/login",
        { accion: "acceso", usuario: "ana@prueba.test", contrasena: "clave-segura" });
      assert.equal(login.estado, 200);
      assert.equal(login.cuerpo.datos.productos[0].valores.nombre, "RAM 32 GB");
    } finally {
      await segundo.cerrar();
    }
  } finally {
    rmSync(carpeta, { recursive: true, force: true });
  }
});

async function cuenta(base: string, email: string) {
  const navegador = cliente(base);
  await navegador.pedir("/api/registro", { accion: "acceso", valores: { email }, contrasena: "clave-segura" });
  const login = await navegador.pedir("/api/login", { accion: "acceso", usuario: email, contrasena: "clave-segura" });
  assert.equal(login.estado, 200);
  return { navegador, sesion: login.cuerpo.sesion };
}

test("la primera cuenta administra el catálogo y las demás no pueden tocarlo", async () => {
  const { base, cerrar } = await levantar(":memory:", APP_ADMIN as unknown as AppDatos);
  try {
    const admin = await cuenta(base, "admin@prueba.test");
    const ana = await cuenta(base, "ana@prueba.test");
    assert.equal(admin.sesion.admin, true);
    assert.equal(ana.sesion.admin, false);
    const anonimo = cliente(base);
    const producto = { tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "GPU", precio: "10", stock: "2" } };
    assert.equal((await anonimo.operar(producto)).estado, 400, "sin sesión no se crea");
    assert.equal((await ana.navegador.operar(producto)).estado, 400, "una cuenta normal no administra");
    const creado = await admin.navegador.operar(producto);
    assert.equal(creado.estado, 200);
    const id = creado.cuerpo.datos.productos[0].id;
    assert.equal((await ana.navegador.operar({ tipo: "eliminar", accion: "gestionar", registro: id })).estado, 400);
    assert.equal((await admin.navegador.operar({ tipo: "eliminar", accion: "gestionar", registro: id })).estado, 200);
  } finally {
    await cerrar();
  }
});

test("los pedidos llevan estado y cliente; cada cuenta ve los suyos y cancelar devuelve el stock", async () => {
  const { base, cerrar } = await levantar(":memory:", APP_ADMIN as unknown as AppDatos);
  try {
    const admin = await cuenta(base, "admin@prueba.test");
    const ana = await cuenta(base, "ana@prueba.test");
    const beto = await cuenta(base, "beto@prueba.test");
    const creado = await admin.navegador.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "RAM", precio: "50", stock: "5" } });
    const producto = creado.cuerpo.datos.productos[0].id;

    const anonimo = cliente(base);
    await anonimo.operar({ tipo: "carrito-agregar", accion: "carrito", producto, cantidad: 1 });
    assert.equal((await anonimo.operar({ tipo: "checkout", accion: "pagar" })).estado, 400,
      "comprar exige iniciar sesión");

    await ana.navegador.operar({ tipo: "carrito-agregar", accion: "carrito", producto, cantidad: 2 });
    const pedido = await ana.navegador.operar({ tipo: "checkout", accion: "pagar" });
    assert.equal(pedido.estado, 200);
    const suyo = pedido.cuerpo.datos.pedidos[0];
    assert.equal(suyo.valores.estado, "Pendiente de pago");
    assert.equal(suyo.valores.cliente, "ana@prueba.test");
    assert.equal(pedido.cuerpo.datos.productos[0].valores.stock, 3);

    const deBeto = await beto.navegador.pedir("/api/estado");
    assert.deepEqual(deBeto.cuerpo.datos.pedidos, [], "Beto no ve el pedido de Ana");
    assert.deepEqual(deBeto.cuerpo.datos.lineas, []);
    assert.equal((await ana.navegador.operar({ tipo: "pedido-estado", accion: "pagar", pedido: suyo.id,
      estado: "Pagado" })).estado, 400, "solo la administradora cambia estados");

    const vistoAdmin = await admin.navegador.pedir("/api/estado");
    assert.equal(vistoAdmin.cuerpo.datos.pedidos.length, 1, "la administradora ve todos");
    const pagado = await admin.navegador.operar({ tipo: "pedido-estado", accion: "pagar", pedido: suyo.id, estado: "Pagado" });
    assert.equal(pagado.cuerpo.datos.pedidos[0].valores.estado, "Pagado");
    const cancelado = await admin.navegador.operar({ tipo: "pedido-estado", accion: "pagar", pedido: suyo.id,
      estado: "Cancelado" });
    assert.equal(cancelado.cuerpo.datos.productos[0].valores.stock, 5, "cancelar devuelve las existencias");
    assert.equal((await admin.navegador.operar({ tipo: "pedido-estado", accion: "pagar", pedido: suyo.id,
      estado: "Enviado" })).estado, 400, "un pedido cancelado no cambia");
  } finally {
    await cerrar();
  }
});

test("el carrito de invitado se une al de la cuenta al iniciar sesión, sin pasar del stock", async () => {
  const { base, cerrar } = await levantar(":memory:", APP_ADMIN as unknown as AppDatos);
  try {
    const admin = await cuenta(base, "admin@prueba.test");
    const creado = await admin.navegador.operar({ tipo: "agregar", accion: "gestionar", modelo: "productos",
      valores: { nombre: "SSD", precio: "80", stock: "3" } });
    const producto = creado.cuerpo.datos.productos[0].id;

    // Ana deja 2 en su carrito en un navegador y cierra sesión.
    const ana = await cuenta(base, "ana@prueba.test");
    await ana.navegador.operar({ tipo: "carrito-agregar", accion: "carrito", producto, cantidad: 2 });
    const salida = await ana.navegador.pedir("/api/logout", {});
    assert.deepEqual(salida.cuerpo.datos.__dark_carrito__, [], "el invitado empieza vacío");

    // En otro navegador, como invitada, añade 2 más y luego entra en su cuenta.
    const otro = cliente(base);
    await otro.operar({ tipo: "carrito-agregar", accion: "carrito", producto, cantidad: 2 });
    const antes = (await otro.pedir("/api/estado")).cookieFijada;
    const login = await otro.pedir("/api/login", { accion: "acceso", usuario: "ana@prueba.test",
      contrasena: "clave-segura" });
    assert.ok(login.cookieFijada && login.cookieFijada !== antes, "el token cambia al iniciar sesión");
    assert.deepEqual(login.cuerpo.datos.__dark_carrito__, [{ productoId: producto, cantidad: 3 }],
      "2 + 2 se limitan al stock de 3");
  } finally {
    await cerrar();
  }
});
