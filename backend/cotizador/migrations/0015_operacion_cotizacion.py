from django.db import migrations, models


def completar_operaciones(apps, schema_editor):
    Ruta = apps.get_model("cotizador", "Ruta")
    Cotizacion = apps.get_model("cotizador", "Cotizacion")
    alias = schema_editor.connection.alias
    destinos = {}
    for ruta in Ruta.objects.using(alias).select_related("puerto_origen", "puerto_destino"):
        clave = (ruta.puerto_origen.nombre, ruta.puerto_origen.pais, ruta.puerto_destino.nombre)
        destinos.setdefault(clave, set()).add(ruta.puerto_destino.pais)
    pendientes = []
    for cotizacion in Cotizacion.objects.using(alias).all().iterator(chunk_size=500):
        paises = destinos.get((cotizacion.origen, cotizacion.pais_origen, cotizacion.destino), set())
        if len(paises) != 1:
            continue
        pais = next(iter(paises))
        origen = cotizacion.pais_origen.strip().casefold()
        destino = pais.strip().casefold()
        if not origen or not destino:
            continue
        cotizacion.pais_destino = pais
        cotizacion.tipo_operacion = (
            "EXPORTACION" if origen == "chile" and destino != "chile" else
            "IMPORTACION" if origen != "chile" and destino == "chile" else "OTRA"
        )
        pendientes.append(cotizacion)
        if len(pendientes) >= 500:
            Cotizacion.objects.using(alias).bulk_update(pendientes, ["pais_destino", "tipo_operacion"])
            pendientes.clear()
    if pendientes:
        Cotizacion.objects.using(alias).bulk_update(pendientes, ["pais_destino", "tipo_operacion"])


class Migration(migrations.Migration):
    dependencies = [("cotizador", "0014_edicion_manual_datos_maestros")]

    operations = [
        migrations.AddField(
            model_name="cotizacion", name="pais_destino",
            field=models.CharField(max_length=100, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="cotizacion", name="tipo_operacion",
            field=models.CharField(
                max_length=11, blank=True, default="", db_index=True,
                choices=[("IMPORTACION", "Importación"), ("EXPORTACION", "Exportación"), ("OTRA", "Otra operación")],
            ),
        ),
        migrations.RunPython(completar_operaciones, migrations.RunPython.noop),
    ]
