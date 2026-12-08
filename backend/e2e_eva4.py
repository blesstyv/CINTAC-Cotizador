import csv
from concurrent.futures import ThreadPoolExecutor
import json
import os
from ipaddress import ip_address, ip_network
from pathlib import Path

import django
from playwright.sync_api import expect, sync_playwright
from openpyxl import load_workbook

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth import get_user_model
from django.db import connection, connections
from django.core.management import call_command
from cotizador.models import PerfilUsuario, Cotizacion, Tarifa

BASE = "http://127.0.0.1:5173"
PASSWORD = "CintacE2E-ci-only-2026!"


def preparar():
    config = connection.settings_dict
    if (
        config["ENGINE"] != "django.db.backends.postgresql"
        or config["HOST"] != "127.0.0.1"
        or config["NAME"] != "cintac_e2e"
        or os.getenv("CI") != "true"
    ):
        raise RuntimeError("La prueba E2E solo admite la base aislada de CI.")
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), inet_server_addr()")
        nombre, servidor = cursor.fetchone()
    redes_ci = tuple(ip_network(red) for red in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
    if nombre != "cintac_e2e" or servidor is None or not any(ip_address(str(servidor)) in red for red in redes_ci):
        raise RuntimeError("Conexión de prueba no verificada.")
    call_command("cargar_datos", solo_faltantes=True)
    call_command("incorporar_rutas_callao")
    for nombre, rol in (
        ("e2e_admin", PerfilUsuario.Rol.ADMINISTRADOR),
        ("e2e_encargado", PerfilUsuario.Rol.ENCARGADO),
        ("e2e_usuario", PerfilUsuario.Rol.USUARIO),
    ):
        usuario, _ = get_user_model().objects.get_or_create(username=nombre)
        usuario.set_password(PASSWORD)
        usuario.save()
        perfil = usuario.perfil_cintac
        perfil.rol = rol
        perfil.autorizado = True
        perfil.puede_gestionar_datos = rol != PerfilUsuario.Rol.USUARIO
        perfil.save()


def iniciar(page, usuario):
    page.goto(BASE)
    page.locator("#login-usuario").fill(usuario)
    page.locator("#login-password").fill(PASSWORD)
    page.get_by_role("button", name="INGRESAR", exact=True).click()
    expect(page.locator("#tipo-operacion")).to_be_visible()


def seleccionar_puerto(page, selector, nombre):
    opciones = page.locator(selector).locator("option")
    expect(opciones).not_to_have_count(1)
    candidatos = [
        opcion.get_attribute("value")
        for opcion in opciones.all()
        if nombre in (opcion.text_content() or "")
    ]
    assert len(candidatos) == 1, (nombre, candidatos)
    page.locator(selector).select_option(candidatos[0])


def cotizar_importacion(page):
    page.locator("#tipo-operacion").select_option("IMPORTACION")
    expect(page.locator("#origen option")).to_have_count(9)
    seleccionar_puerto(page, "#origen", "Shanghai")
    expect(page.locator("#destino option")).to_have_count(3)
    seleccionar_puerto(page, "#destino", "San Antonio")
    page.get_by_label("Unidad de peso").select_option("tn")
    page.locator("#peso-carga").fill("23")
    expect(page.locator(".recommendation-option[aria-pressed=true]")).to_contain_text("20")
    with page.expect_response(lambda r: r.url.endswith("/api/cotizar/") and r.request.method == "POST") as evento:
        page.get_by_role("button", name="COTIZAR OPERACIÓN").click()
    respuesta = evento.value
    assert respuesta.status == 200, respuesta.text()
    datos = respuesta.json()
    assert datos["tipoContenedor"] == "20"
    expect(page.locator("#titulo-resultado-cintac")).to_contain_text(str(datos["historialId"]))
    page.get_by_role("button", name="NUEVA COTIZACIÓN", exact=True).click()


def cotizar_exportacion(page):
    page.locator("#tipo-operacion").select_option("EXPORTACION")
    expect(page.locator("#origen option")).to_have_count(3)
    seleccionar_puerto(page, "#origen", "San Antonio")
    seleccionar_puerto(page, "#destino", "Callao")
    page.get_by_label("Unidad de peso").select_option("tn")
    page.locator("#peso-carga").fill("47")
    mixta = page.locator(".recommendation-option.mixed-option")
    expect(mixta).to_have_attribute("aria-pressed", "true")
    expect(mixta).to_contain_text("1.870")
    page.locator("#incluir-valor-carga").click()
    page.locator("#valor-carga").fill("1000")
    page.locator("#flete-local").fill("150")
    page.locator("#gastos-puerto").fill("80")
    page.locator("#contingencia").fill("2")
    with page.expect_response(lambda r: r.url.endswith("/api/cotizar/") and r.request.method == "POST") as evento:
        page.get_by_role("button", name="COTIZAR OPERACIÓN").click()
    respuesta = evento.value
    assert respuesta.status == 200, respuesta.text()
    datos = respuesta.json()
    referencia = str(datos["historialId"])
    expect(page.locator("#titulo-resultado-cintac")).to_contain_text(referencia)
    expect(page.get_by_text("US$ 3.100", exact=True).first).to_be_visible()
    return referencia


def verificar_historial(page, referencia):
    page.get_by_role("button", name="VER HISTORIAL", exact=True).click()
    page.locator("#filtro-referencia").fill(referencia)
    page.get_by_role("button", name="BUSCAR", exact=True).click()
    detalle = page.get_by_role("button", name="VER DETALLE", exact=True)
    expect(detalle).to_have_count(1)
    detalle.click()
    expect(page.locator("#detalle-historial")).to_contain_text("US$ 3.100")
    expect(page.locator("#detalle-historial")).to_contain_text("48 TN")
    with page.expect_download() as evento:
        page.get_by_role("button", name="EXPORTAR CSV", exact=True).click()
    descarga = evento.value
    with open(descarga.path(), encoding="utf-8-sig", newline="") as archivo:
        filas = list(csv.DictReader(archivo, delimiter=";"))
    assert len(filas) == 1
    assert len(json.loads(filas[0]["Detalle contenedores mixtos"])) == 2


def verificar_persistencia_importador(filtro, referencia, tarifa_esperada):
    def consultar():
        try:
            assert Tarifa.objects.get(**filtro).valor_minimo == tarifa_esperada
            assert Cotizacion.objects.get(pk=referencia).total_final_min == 3100
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        executor.submit(consultar).result()


def verificar_importador(page, descarga, referencia):
    from io import BytesIO
    libro = load_workbook(BytesIO(Path(descarga.path()).read_bytes()))
    hoja = libro["Tarifas Referencia"]
    hoja.append(["San Antonio|Callao", "San Antonio", "Chile", "Callao", "Peru",
                 "Directo", 910, 910, 980, 980, 3, 5, "Prueba E2E"])
    archivo = BytesIO()
    libro.save(archivo)
    libro.close()
    page.locator("#archivo-datos-cintac").set_input_files({
        "name": "prueba-e2e.xlsx",
        "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "buffer": archivo.getvalue(),
    })
    with page.expect_response(lambda r: r.url.endswith("/administracion/validar-excel/")) as evento:
        page.get_by_role("button", name="VALIDAR ARCHIVO", exact=True).click()
    respuesta = evento.value
    assert respuesta.status == 200, respuesta.text()
    resumen = respuesta.json()["resumenCambios"]
    assert resumen["modificadas"] == 1 and resumen["nuevas"] == 0
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(lambda r: r.url.endswith("/administracion/importar-excel/")) as evento:
        page.get_by_role("button", name="APLICAR ACTUALIZACIÓN", exact=True).click()
    respuesta = evento.value
    assert respuesta.status == 200, respuesta.text()
    operacion = respuesta.json()["operacionId"]
    filtro = dict(ruta__puerto_origen__nombre="San Antonio",
                  ruta__puerto_destino__nombre="Callao", tipo_contenedor="20")
    verificar_persistencia_importador(filtro, referencia, 910)
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_response(lambda r: r.url.endswith(f"/operaciones/{operacion}/restaurar/")) as evento:
        page.get_by_role("button", name=f"Restaurar el estado anterior a la operación {operacion}", exact=True).click()
    assert evento.value.status == 200, evento.value.text()
    verificar_persistencia_importador(filtro, referencia, 900)


def main():
    preparar()
    evidencia = Path(os.environ.get("E2E_ARTIFACTS", "../e2e-artifacts"))
    evidencia.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        contexto = navegador.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
        page = contexto.new_page()
        page.set_default_timeout(15000)
        errores = []
        page.on("pageerror", lambda error: errores.append(str(error)))
        try:
            iniciar(page, "e2e_admin")
            cotizar_importacion(page)
            referencia = cotizar_exportacion(page)
            verificar_historial(page, referencia)
            page.get_by_role("button", name="VOLVER AL COTIZADOR", exact=True).click()
            page.get_by_role("button", name="ADMINISTRACIÓN", exact=True).click()
            with page.expect_download() as evento:
                page.get_by_role("button", name="DESCARGAR PLANTILLA", exact=True).click()
            assert evento.value.suggested_filename == "CINTAC_Plantilla_Rutas.xlsx"
            verificar_importador(page, evento.value, referencia)
            page.get_by_role("button", name="CERRAR SESIÓN", exact=True).click()
            iniciar(page, "e2e_encargado")
            page.get_by_role("button", name="ADMINISTRACIÓN", exact=True).click()
            expect(page.get_by_role("button", name="DESCARGAR PLANTILLA", exact=True)).to_be_visible()
            expect(page.get_by_role("heading", name="Gestión de usuarios")).to_have_count(0)
            page.get_by_role("button", name="CERRAR SESIÓN", exact=True).click()
            iniciar(page, "e2e_usuario")
            expect(page.get_by_role("button", name="ADMINISTRACIÓN", exact=True)).to_have_count(0)
            with page.expect_response(lambda r: "/api/historial/" in r.url and r.request.method == "GET") as evento:
                page.get_by_role("button", name="HISTORIAL", exact=True).click()
            assert evento.value.status == 200
            expect(page.get_by_role("button", name="VER DETALLE", exact=True)).to_have_count(0)
            assert not errores, errores
            print("E2E: cotizador, historial, CSV, plantilla y permisos aprobados.")
        except Exception:
            page.screenshot(path=str(evidencia / "fallo.png"), full_page=True)
            raise
        finally:
            contexto.close()
            navegador.close()


if __name__ == "__main__":
    main()
