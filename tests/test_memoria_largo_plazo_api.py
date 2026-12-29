"""Etapa 2 de la memoria a largo plazo: API interna (nodos, aristas, decaimiento).

Las tres pruebas que pidió Samuel al aprobar: no duplicar por clave_canonica,
que la lápida impida resucitar un nodo borrado, y que un volátil vencido no se
devuelva. El almacén de credenciales es de pega; nunca toca el Credential
Manager real.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DARK_PYTHON = ROOT / "dark_python"
if str(DARK_PYTHON) not in sys.path:
    sys.path.insert(0, str(DARK_PYTHON))

from nucleo.memoria.largo_plazo import clave as cl  # noqa: E402
from nucleo.memoria.largo_plazo.almacen import AlmacenMemoria  # noqa: E402
from nucleo.memoria.largo_plazo.api import (  # noqa: E402
    MemoriaLargoPlazo,
    NodoBorradoError,
    clave_canonica,
    normalizar,
)


@pytest.fixture
def mem(tmp_path, monkeypatch):
    datos = {}
    monkeypatch.setattr(cl, "_leer_almacen", lambda: datos.get("clave"))
    monkeypatch.setattr(cl, "_escribir_almacen", lambda c: datos.__setitem__("clave", c))
    with AlmacenMemoria(tmp_path / "memoria.db") as a:
        yield MemoriaLargoPlazo(a)


def _iso(dt):
    return dt.isoformat(timespec="seconds")


# ------------------------------------------------- las tres pruebas exigidas


def test_no_duplica_por_clave_canonica(mem):
    uid1 = mem.crear_nodo("preferencia", "Café", "Le gusta el café")
    uid2 = mem.crear_nodo("preferencia", "cafe", "le gusta el cafe")
    assert uid1 == uid2
    assert len(mem.listar_nodos()) == 1
    assert mem.obtener_nodo(uid1)["peso"] == pytest.approx(0.6)


def test_lapida_impide_resucitar_un_nodo_borrado(mem):
    otro = mem.crear_nodo("persona", "Samuel")
    uid = mem.crear_nodo("hecho", "algo importante", uid="n-borrable")
    mem.crear_arista(uid, otro, "relacionado_con")
    assert mem.borrar_nodo(uid) is True
    assert mem.obtener_nodo(uid) is None
    assert mem.aristas_de(uid) == []
    assert mem._conn.execute("SELECT 1 FROM lapidas WHERE uid=?", (uid,)).fetchone()
    with pytest.raises(NodoBorradoError):
        mem.crear_nodo("hecho", "algo importante", uid="n-borrable")
    with pytest.raises(NodoBorradoError):
        mem.actualizar_nodo("n-borrable", resumen="resucitado")
    assert mem.obtener_nodo(uid) is None


def test_volatil_vencido_no_se_devuelve(mem):
    ahora = datetime.now(timezone.utc)
    vencido = mem.crear_nodo(
        "hecho", "clima de ayer", vigencia="volatil",
        vence_en=_iso(ahora - timedelta(hours=1)),
    )
    vigente = mem.crear_nodo(
        "hecho", "clima de hoy", vigencia="volatil",
        vence_en=_iso(ahora + timedelta(hours=1)),
    )
    assert mem.obtener_nodo(vencido) is None
    assert mem.obtener_nodo(vigente) is not None
    uids = {n["uid"] for n in mem.listar_nodos()}
    assert vencido not in uids and vigente in uids
    assert all(n["uid"] != vencido for n in mem.buscar("clima"))


# --------------------------------------------------------- refuerzo y pesos


def test_refuerzo_con_tope_aprobado(mem):
    uid = mem.crear_nodo("preferencia", "rock")
    for i in range(10):
        pasado = _iso(datetime.now(timezone.utc) - timedelta(days=i + 1))
        mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", (pasado, uid))
        mem._conn.commit()
        mem.crear_nodo("preferencia", "rock")
    assert mem.obtener_nodo(uid)["peso"] == pytest.approx(1.0)
    mem.crear_nodo("preferencia", "rock")
    assert mem.obtener_nodo(uid)["peso"] == pytest.approx(1.0)


def test_refuerzo_una_vez_por_dia(mem):
    uid = mem.crear_nodo("hecho", "dato", origen="inferido")
    for _ in range(5):
        mem.crear_nodo("hecho", "dato", origen="inferido")
    assert mem.obtener_nodo(uid)["peso"] == pytest.approx(0.25)
    ayer = _iso(datetime.now(timezone.utc) - timedelta(days=1))
    mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", (ayer, uid))
    mem._conn.commit()
    mem.crear_nodo("hecho", "dato", origen="inferido")
    assert mem.obtener_nodo(uid)["peso"] == pytest.approx(0.35)
    mem.crear_nodo("hecho", "dato", origen="inferido")
    assert mem.obtener_nodo(uid)["peso"] == pytest.approx(0.35)


def test_peso_inicial_por_origen(mem):
    assert mem.obtener_nodo(mem.crear_nodo("hecho", "a", origen="usuario"))["peso"] == 0.6
    assert mem.obtener_nodo(mem.crear_nodo("hecho", "b", origen="inferido"))["peso"] == 0.25
    assert mem.obtener_nodo(mem.crear_nodo("tema_web", "c", origen="web"))["peso"] == 0.5


def test_peso_fuera_de_rango_rechazado(mem):
    with pytest.raises(ValueError):
        mem.crear_nodo("hecho", "x", peso=1.5)
    uid = mem.crear_nodo("hecho", "y")
    with pytest.raises(ValueError):
        mem.actualizar_nodo(uid, peso=-0.1)


# ------------------------------------------------------------- decaimiento


def test_decaimiento_gustos_a_21_dias(mem):
    uid = mem.crear_nodo("preferencia", "rock", "Le gusta el rock")
    hace_21d = _iso(datetime.now(timezone.utc) - timedelta(days=21))
    mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", (hace_21d, uid))
    mem._conn.commit()
    assert mem.obtener_nodo(uid)["peso_efectivo"] == pytest.approx(0.3, abs=1e-4)


def test_estable_no_decae(mem):
    uid = mem.crear_nodo("hecho", "dato estable")
    hace_100d = _iso(datetime.now(timezone.utc) - timedelta(days=100))
    mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", (hace_100d, uid))
    mem._conn.commit()
    assert mem.obtener_nodo(uid)["peso_efectivo"] == pytest.approx(0.6)


def test_marcar_uso_reinicia_el_decaimiento(mem):
    uid = mem.crear_nodo("preferencia", "rock")
    hace_21d = _iso(datetime.now(timezone.utc) - timedelta(days=21))
    mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", (hace_21d, uid))
    mem._conn.commit()
    mem.marcar_uso(uid)
    assert mem.obtener_nodo(uid)["peso_efectivo"] == pytest.approx(0.6, abs=1e-4)


# ------------------------------------------------- normalizador y clave


def test_normalizador_spec(mem):
    assert normalizar("  Café   CON leche ") == "cafe con leche"
    assert normalizar("D.A.R.K.") == "d a r k"
    assert clave_canonica("preferencia", "Café", None) == "preferencia|cafe|"
    assert clave_canonica("hecho", "X", "ctx-1") == "hecho|x|ctx-1"


def test_enums_invalidos_rechazados(mem):
    with pytest.raises(ValueError):
        mem.crear_nodo("inventado", "x")
    with pytest.raises(ValueError):
        mem.crear_nodo("hecho", "x", origen="desconocido")
    with pytest.raises(ValueError):
        mem.crear_nodo("hecho", "x", vigencia="eterna")


# ------------------------------------------------------------- aristas


def test_arista_idempotente(mem):
    a = mem.crear_nodo("persona", "Samuel")
    b = mem.crear_nodo("proyecto", "D.A.R.K")
    uid1 = mem.crear_arista(a, b, "parte_de")
    uid2 = mem.crear_arista(a, b, "parte_de")
    assert uid1 == uid2
    assert len(mem.aristas_de(a)) == 1


# ------------------------------------------------- historial, FTS, cambios


def test_actualizar_guarda_historial(mem):
    uid = mem.crear_nodo("hecho", "dato", "versión uno")
    assert mem.actualizar_nodo(uid, resumen="versión dos") is True
    nodo = mem.obtener_nodo(uid)
    assert nodo["resumen"] == "versión dos"
    assert nodo["rev"] == 2
    hist = mem._conn.execute(
        "SELECT resumen, motivo FROM nodos_historial WHERE nodo_uid=?", (uid,)
    ).fetchall()
    assert [(h["resumen"], h["motivo"]) for h in hist] == [("versión uno", "actualizacion")]


def test_fts_sigue_al_nodo(mem):
    uid = mem.crear_nodo("preferencia", "rock", "escucha rock clásico")
    assert [n["uid"] for n in mem.buscar("rock")] == [uid]
    mem.actualizar_nodo(uid, resumen="escucha jazz")
    assert mem.buscar("jazz") and not mem.buscar("clásico")
    mem.borrar_nodo(uid)
    assert mem.buscar("jazz") == []


def test_buscar_ordena_por_peso_efectivo(mem):
    bajo = mem.crear_nodo("hecho", "tema común", origen="inferido")
    alto = mem.crear_nodo("hecho", "tema común distinto", origen="usuario")
    uids = [n["uid"] for n in mem.buscar("tema")]
    assert uids.index(alto) < uids.index(bajo)


def test_cambios_registra_operaciones(mem):
    uid = mem.crear_nodo("hecho", "dato")
    mem.actualizar_nodo(uid, resumen="nuevo")
    mem.borrar_nodo(uid)
    ops = [
        f["operacion"]
        for f in mem._conn.execute(
            "SELECT operacion FROM cambios WHERE uid=? ORDER BY seq", (uid,)
        )
    ]
    assert ops == ["crear", "editar", "borrar"]


def test_contexto_agrupa_nodos(mem):
    ctx = mem.crear_contexto("proyecto dark")
    en_ctx = mem.crear_nodo("hecho", "dentro", contexto_uid=ctx)
    mem.crear_nodo("hecho", "fuera")
    assert [n["uid"] for n in mem.listar_nodos(contexto_uid=ctx)] == [en_ctx]

# ------------------------------------------------- grupo y relaciones


def test_grupo_se_guarda_y_el_desconocido_cae_en_otros(mem):
    a = mem.crear_nodo("proyecto", "Robot seguidor", grupo="proyectos")
    b = mem.crear_nodo("hecho", "Vive en Lima", grupo="xx")
    assert mem.obtener_nodo(a)["grupo"] == "proyectos"
    assert mem.obtener_nodo(b)["grupo"] == "otros"


def test_base_antigua_gana_la_columna_sin_perder_recuerdos(mem):
    uid = mem.crear_nodo("hecho", "Vive en Lima")
    ruta = mem._a.ruta
    mem._conn.execute("ALTER TABLE nodos DROP COLUMN grupo")
    mem._conn.commit()
    with AlmacenMemoria(ruta) as otro:
        nodo = MemoriaLargoPlazo(otro).obtener_nodo(uid)
    assert nodo["nombre"] == "Vive en Lima" and nodo["grupo"] == "otros"


def test_relacionar_mismo_segmento_sin_duplicar(mem):
    a = mem.crear_nodo("hecho", "Vive en Lima")
    b = mem.crear_nodo("preferencia", "Café solo")
    assert mem.relacionar([a, b]) == 1
    assert mem.relacionar([b, a]) == 0
    assert [x["relacion"] for x in mem.aristas_de(a)] == ["mismo_contexto"]


def test_relacionar_por_nombre_con_recuerdos_anteriores(mem):
    viejo = mem.crear_nodo("objeto", "Sensor del robot")
    ajeno = mem.crear_nodo("hecho", "Vive en Lima")
    nuevo = mem.crear_nodo("proyecto", "Robot seguidor")
    otro = mem.crear_nodo("hecho", "Vive cerca del mar")
    mem.relacionar([nuevo])
    mem.relacionar([otro])
    assert [x["relacion"] for x in mem.aristas_de(nuevo)] == ["relacionado_con"]
    assert mem.aristas_de(viejo)
    assert not mem.aristas_de(ajeno)  # «vive» no basta para relacionar
    mem.borrar_nodo(nuevo)
    assert not mem.aristas_de(viejo)


def test_vaciar_cola_borra_los_turnos_pendientes(mem):
    from nucleo.memoria.largo_plazo.cola import ColaExtraccion

    cola = ColaExtraccion(mem._a)
    cola.encolar("Usuario: vivo en Cali")
    mem.vaciar_cola()
    assert cola.contar() == 0


@pytest.mark.parametrize("pregunta", [
    "¿dónde vivo?", "¿sabes en qué ciudad vivo?", "¿qué sabes de Pereira?",
    "¿cómo se llaman mis gatos?",
])
def test_la_pregunta_encuentra_el_recuerdo_aunque_cambie_la_forma(mem, monkeypatch, pregunta):
    from types import SimpleNamespace

    from centro import memoria as centro_memoria

    monkeypatch.delenv("DARK_MEMORIA_ACTIVA", raising=False)
    mem.crear_nodo("hecho", "Vive en Pereira", "El usuario vive en Pereira")
    mem.crear_nodo("hecho", "Tiene un gato Michi", "El usuario tiene un gato llamado Michi")
    monkeypatch.setattr(centro_memoria, "abrir_memoria_real",
                        lambda: (SimpleNamespace(cerrar=lambda: None), mem))
    texto = centro_memoria.recuperar_para_prompt(pregunta)
    assert ("Michi" if "gatos" in pregunta else "Pereira") in texto


def test_una_charla_ajena_no_arrastra_recuerdos(mem, monkeypatch):
    from types import SimpleNamespace

    from centro import memoria as centro_memoria

    monkeypatch.delenv("DARK_MEMORIA_ACTIVA", raising=False)
    mem.crear_nodo("hecho", "Vive en Pereira", "El usuario vive en Pereira")
    monkeypatch.setattr(centro_memoria, "abrir_memoria_real",
                        lambda: (SimpleNamespace(cerrar=lambda: None), mem))
    assert centro_memoria.recuperar_para_prompt("pon música de rock en la sala") == ""


def _con_memoria(monkeypatch, mem):
    from types import SimpleNamespace

    from centro import memoria as centro_memoria

    monkeypatch.delenv("DARK_MEMORIA_ACTIVA", raising=False)
    monkeypatch.setattr(centro_memoria, "abrir_memoria_real",
                        lambda: (SimpleNamespace(cerrar=lambda: None), mem))
    return centro_memoria.recuperar_para_prompt


@pytest.mark.parametrize("pregunta", [
    "cual es mi nombre completo", "dime mi nombre", "¿cómo me llamo?",
    "hey tell me my name", "quién soy", "pon música",
])
def test_la_ficha_personal_va_en_cada_turno(mem, monkeypatch, pregunta):
    # La pregunta no comparte palabras con lo guardado: el modelo necesita los dos datos igual.
    recuperar = _con_memoria(monkeypatch, mem)
    mem.crear_nodo("hecho", "Se llama Ana", "El usuario se llama Ana", grupo="personal")
    mem.crear_nodo("hecho", "Apellido Vega Luna", "El usuario tiene el apellido Vega Luna")
    mem.crear_nodo("hecho", "Vive en Pereira", "El usuario vive en Pereira", grupo="personal")
    mem.crear_nodo("proyecto", "Tienda de piezas", "El usuario tiene una tienda", grupo="proyectos")

    texto = recuperar(pregunta)

    assert "Ana" in texto and "Vega Luna" in texto and "Pereira" in texto
    assert "tienda" not in texto  # lo que no es personal solo va si viene al caso


def test_la_ficha_no_repite_titulo_y_resumen_ni_se_pasa_de_largo(mem, monkeypatch):
    recuperar = _con_memoria(monkeypatch, mem)
    mem.crear_nodo("hecho", "Se llama Ana", "El usuario se llama Ana", grupo="personal")
    for i in range(40):
        mem.crear_nodo("preferencia", f"Gusto {i}", f"Al usuario le gusta la cosa número {i}",
                       grupo="personal")

    texto = recuperar("hola")

    assert len(texto) <= 1400
    assert "se llama Ana" in texto and "Se llama Ana:" not in texto


def test_la_ficha_no_cuenta_como_uso_del_recuerdo(mem, monkeypatch):
    # Si contara, un gusto no decaería nunca ni se reforzaría al repetirlo.
    recuperar = _con_memoria(monkeypatch, mem)
    uid = mem.crear_nodo("preferencia", "Café solo", "Al usuario le gusta el café solo", grupo="personal")
    mem._conn.execute("UPDATE nodos SET ultimo_uso=? WHERE uid=?", ("2020-01-01T00:00:00+00:00", uid))
    mem._conn.commit()

    recuperar("hola")

    assert mem.obtener_nodo(uid)["ultimo_uso"].startswith("2020")


def test_relacionar_une_nombre_y_apellido_aunque_no_compartan_palabras(mem):
    nombre = mem.crear_nodo("hecho", "Se llama Ana", "El usuario se llama Ana")
    apellido = mem.crear_nodo("hecho", "Apellido Vega", "El usuario tiene el apellido Vega")
    hermana = mem.crear_nodo("persona", "Se llama Eva", "Hermana del usuario")
    gato = mem.crear_nodo("hecho", "Nombre del gato: Michi", "El usuario tiene un gato llamado Michi")

    # Sin recuerdos nuevos en el segmento también: así se unen los que ya estaban guardados.
    assert mem.relacionar([]) == 1
    assert mem.relacionar([nombre, apellido]) == 0
    assert [a["relacion"] for a in mem.aristas_de(apellido)] == ["identidad"]
    assert not mem.aristas_de(hermana) and not mem.aristas_de(gato)


def test_el_espacio_de_recuerdos_borra_y_une_a_los_vecinos(tmp_path):
    from centro.memoria import borrar_del_espacio, grafo_de_recuerdos
    from nucleo.memoria.largo_plazo.almacen import AlmacenMemoria
    from nucleo.memoria.largo_plazo.api import MemoriaLargoPlazo

    almacen = AlmacenMemoria(tmp_path / "m.db")
    almacen.abrir()
    api = MemoriaLargoPlazo(almacen)
    a, b, c = (api.crear_nodo("preferencia", n, resumen=n, grupo="personal", origen="usuario") for n in "abc")
    api.crear_arista(a, b, "relacionado")
    api.crear_arista(b, c, "relacionado")
    abrir = lambda: (type("A", (), {"cerrar": lambda self: None})(), api)

    grafo = grafo_de_recuerdos(abrir)
    assert {n["uid"] for n in grafo["nodos"]} == {a, b, c}
    assert grafo["nodos"][0]["grupo"] == "personal"
    assert len(grafo["aristas"]) == 2

    borrar_del_espacio([b, "no-existe"], abrir)
    grafo = grafo_de_recuerdos(abrir)
    assert {n["uid"] for n in grafo["nodos"]} == {a, c}
    assert [sorted(x) for x in grafo["aristas"]] == [sorted([a, c])]
    almacen.cerrar()


def test_el_espacio_sin_memoria_sale_vacio():
    from centro.memoria import MemoriaNoDisponible, grafo_de_recuerdos

    def abrir():
        raise MemoriaNoDisponible("Todavía no hay recuerdos guardados.")

    assert grafo_de_recuerdos(abrir) == {"nodos": [], "aristas": [], "aviso": "Todavía no hay recuerdos guardados."}
