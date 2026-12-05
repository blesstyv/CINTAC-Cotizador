import django.db.models.deletion
from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


CAMPOS = (
    "tipo_contenedor", "nombre_contenedor", "capacidad_tn", "cantidad",
    "tarifa_min", "tarifa_max", "total_min", "total_max", "fuente_tarifa",
)


def copiar_instantaneas(apps, schema_editor):
    Cotizacion = apps.get_model("cotizador", "Cotizacion")
    Detalle = apps.get_model("cotizador", "DetalleCotizacionContenedor")
    alias = schema_editor.connection.alias
    pendientes = []
    for fila in Cotizacion.objects.using(alias).order_by("pk").values("id", *CAMPOS).iterator(chunk_size=500):
        pendientes.append(Detalle(cotizacion_id=fila["id"], **{
            campo: fila[campo] for campo in CAMPOS
        }))
        if len(pendientes) >= 500:
            Detalle.objects.using(alias).bulk_create(pendientes, batch_size=500)
            pendientes.clear()
    if pendientes:
        Detalle.objects.using(alias).bulk_create(pendientes, batch_size=500)


def impedir_reversion_con_mixtas(apps, schema_editor):
    Cotizacion = apps.get_model("cotizador", "Cotizacion")
    Detalle = apps.get_model("cotizador", "DetalleCotizacionContenedor")
    alias = schema_editor.connection.alias
    multiples = (
        Detalle.objects.using(alias).values("cotizacion_id")
        .annotate(total=models.Count("id")).filter(total__gt=1)
    )
    if Cotizacion.objects.using(alias).filter(tipo_contenedor="MX").exists() or multiples.exists():
        raise IrreversibleError(
            "Existen cotizaciones mixtas; revertir 0017 perdería su composición."
        )


class Migration(migrations.Migration):
    dependencies = [("cotizador", "0016_costos_opcionales")]
    operations = [
        migrations.CreateModel(
            name="DetalleCotizacionContenedor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo_contenedor", models.CharField(max_length=2)),
                ("nombre_contenedor", models.CharField(max_length=50)),
                ("capacidad_tn", models.DecimalField(max_digits=6, decimal_places=2)),
                ("cantidad", models.PositiveBigIntegerField()),
                ("tarifa_min", models.DecimalField(max_digits=12, decimal_places=2)),
                ("tarifa_max", models.DecimalField(max_digits=12, decimal_places=2)),
                ("total_min", models.DecimalField(max_digits=20, decimal_places=2)),
                ("total_max", models.DecimalField(max_digits=20, decimal_places=2)),
                ("fuente_tarifa", models.CharField(max_length=200, blank=True)),
                ("cotizacion", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="detalle_contenedores", to="cotizador.cotizacion")),
            ],
            options={
                "ordering": ["tipo_contenedor"],
                "constraints": [
                    models.UniqueConstraint(fields=["cotizacion", "tipo_contenedor"], name="detalle_cot_tipo_unico"),
                    models.CheckConstraint(condition=models.Q(cantidad__gte=1), name="detalle_cot_cantidad_positiva"),
                    models.CheckConstraint(condition=models.Q(tarifa_max__gte=models.F("tarifa_min")), name="detalle_cot_tarifa_rango"),
                    models.CheckConstraint(condition=models.Q(total_max__gte=models.F("total_min")), name="detalle_cot_total_rango"),
                ],
            },
        ),
        migrations.RunPython(copiar_instantaneas, impedir_reversion_con_mixtas),
    ]
