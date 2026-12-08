from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cotizador", "0015_operacion_cotizacion")]
    operations = [
        migrations.AddField(model_name="cotizacion", name="flete_local", field=models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0.00"))),
        migrations.AddField(model_name="cotizacion", name="flete_local_ingresado", field=models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))),
        migrations.AddField(model_name="cotizacion", name="flete_local_moneda", field=models.CharField(max_length=3, choices=[("USD", "Dólar estadounidense"), ("CLP", "Peso chileno")], default="USD")),
        migrations.AddField(model_name="cotizacion", name="gastos_puerto", field=models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0.00"))),
        migrations.AddField(model_name="cotizacion", name="gastos_puerto_ingresado", field=models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))),
        migrations.AddField(model_name="cotizacion", name="gastos_puerto_moneda", field=models.CharField(max_length=3, choices=[("USD", "Dólar estadounidense"), ("CLP", "Peso chileno")], default="USD")),
        migrations.AddConstraint(model_name="cotizacion", constraint=models.CheckConstraint(
            condition=(
                models.Q(flete_local__gte=0, flete_local_ingresado__gte=0, flete_local_moneda__in=["USD", "CLP"])
                & (models.Q(flete_local_ingresado__gt=0) | models.Q(flete_local=0))
                & (models.Q(flete_local_moneda="CLP") | models.Q(flete_local=models.F("flete_local_ingresado")))
            ), name="cot_flete_local_coherente",
        )),
        migrations.AddConstraint(model_name="cotizacion", constraint=models.CheckConstraint(
            condition=(
                models.Q(gastos_puerto__gte=0, gastos_puerto_ingresado__gte=0, gastos_puerto_moneda__in=["USD", "CLP"])
                & (models.Q(gastos_puerto_ingresado__gt=0) | models.Q(gastos_puerto=0))
                & (models.Q(gastos_puerto_moneda="CLP") | models.Q(gastos_puerto=models.F("gastos_puerto_ingresado")))
            ), name="cot_gastos_puerto_coherente",
        )),
    ]
