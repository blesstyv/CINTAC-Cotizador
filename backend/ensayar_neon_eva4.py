import argparse
import os
from getpass import getpass
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit


NUEVOS_CAMPOS = [
    "pais_destino", "tipo_operacion", "flete_local", "flete_local_ingresado",
    "flete_local_moneda", "gastos_puerto", "gastos_puerto_ingresado",
    "gastos_puerto_moneda",
]
EXCEPCIONES = {"django_migrations", "django_content_type", "auth_permission"}


def exigir(condicion, mensaje):
    if not condicion:
        raise RuntimeError(mensaje)


def main():
    parser = argparse.ArgumentParser(description="Ensayo automatizado EVA4 solo en staging Neon.")
    parser.add_argument("--staging-host", required=True)
    parser.add_argument("--production-host", required=True)
    args = parser.parse_args()

    url = getpass("Cadena de conexion DIRECTA de staging Neon (entrada oculta): ")
    partes = urlsplit(url)
    exigir(args.staging_host != args.production_host, "Los endpoints deben ser diferentes.")
    exigir(partes.scheme in {"postgresql", "postgres"}, "Esquema de conexion no valido.")
    exigir(partes.hostname == args.staging_host, "El endpoint no corresponde a staging.")
    exigir(partes.hostname != args.production_host, "Produccion esta prohibida.")
    exigir(partes.path == "/cintac_cotizador", "Base inesperada.")
    exigir("-pooler" not in partes.hostname, "Utilice la conexion directa, no el pooler.")
    exigir(parse_qs(partes.query).get("sslmode", [""])[0] in {"require", "verify-ca", "verify-full"},
           "La conexion debe exigir TLS.")

    os.environ["DATABASE_URL"] = url
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["DJANGO_SECRET_KEY"] = token_urlsafe(64)
    os.environ["DJANGO_DEBUG"] = "False"

    import django
    django.setup()
    from django.db import connection
    from django.core.management import call_command
    from django.db.migrations.recorder import MigrationRecorder

    exigir(connection.settings_dict["HOST"] == args.staging_host, "Django no usa staging.")
    exigir(connection.settings_dict["NAME"] == "cintac_cotizador", "Base Django inesperada.")

    def huellas(tablas, excluir_campos=False):
        resultado = {}
        with connection.cursor() as cursor:
            for tabla in tablas:
                identificador = connection.ops.quote_name(tabla)
                fila = "to_jsonb(t)"
                parametros = []
                if tabla == "cotizador_cotizacion" and excluir_campos:
                    fila += " - %s::text[]"
                    parametros = [NUEVOS_CAMPOS, NUEVOS_CAMPOS]
                cursor.execute(
                    f"SELECT count(*), md5(coalesce(string_agg(({fila})::text, "
                    f"'|' ORDER BY ({fila})::text COLLATE \"C\"), '')) "
                    f"FROM public.{identificador} t",
                    parametros,
                )
                resultado[tabla] = cursor.fetchone()
        return resultado

    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        exigir(cursor.fetchone()[0] == "cintac_cotizador", "Base conectada inesperada.")
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        tablas = [fila[0] for fila in cursor.fetchall() if fila[0] not in EXCEPCIONES]

    aplicadas = MigrationRecorder(connection).applied_migrations()
    exigir(("cotizador", "0014_edicion_manual_datos_maestros") in aplicadas,
           "Falta la migracion de partida 0014.")
    exigir(not any(app == "cotizador" and nombre[:4] >= "0015" for app, nombre in aplicadas),
           "Staging ya fue migrado o tiene un estado diferente; no se modifica.")

    antes = huellas(tablas)
    print("STAGING VALIDADO. Tablas a conservar:", len(tablas))
    call_command("check")
    call_command("makemigrations", check=True, dry_run=True)
    call_command("migrate", plan=True)
    call_command("migrate", interactive=False)
    call_command("check")
    call_command("makemigrations", check=True, dry_run=True)
    despues = huellas(tablas, excluir_campos=True)
    diferencias = [tabla for tabla in tablas if antes[tabla] != despues[tabla]]
    exigir(not diferencias, "Cambio inesperado en datos historicos: " + ", ".join(diferencias))

    from cotizador.models import Cotizacion, DetalleCotizacionContenedor
    campos = ("tipo_contenedor", "nombre_contenedor", "capacidad_tn", "cantidad",
              "tarifa_min", "tarifa_max", "total_min", "total_max", "fuente_tarifa")
    total = Cotizacion.objects.count()
    exigir(DetalleCotizacionContenedor.objects.count() == total, "Cantidad de detalles incorrecta.")
    for cotizacion in Cotizacion.objects.all().iterator(chunk_size=500):
        detalle = DetalleCotizacionContenedor.objects.get(cotizacion=cotizacion)
        exigir(all(getattr(cotizacion, c) == getattr(detalle, c) for c in campos),
               "Detalle historico no coincide.")
        exigir(cotizacion.flete_local == cotizacion.flete_local_ingresado == 0
               and cotizacion.gastos_puerto == cotizacion.gastos_puerto_ingresado == 0
               and cotizacion.flete_local_moneda == cotizacion.gastos_puerto_moneda == "USD",
               "Costos opcionales historicos incorrectos.")

    antes_catalogo = huellas(tablas, excluir_campos=True)
    call_command("incorporar_rutas_callao")
    exigir(antes_catalogo == huellas(tablas, excluir_campos=True),
           "El comando de Callao modifico el catalogo existente; revisar antes de publicar.")
    call_command("showmigrations", "cotizador")
    print("ENSAYO EVA4 APROBADO")
    print("Tablas historicas conservadas:", len(tablas))
    print("Cotizaciones y detalles verificados:", total)
    print("Catalogo existente conservado.")
    connection.close()


if __name__ == "__main__":
    main()
