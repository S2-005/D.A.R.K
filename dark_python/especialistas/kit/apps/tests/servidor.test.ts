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

async function levantar(rutaDb = ":memory:") {
  const servidor = crearServidor({ app: APP, rutaDb });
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
