from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


def clasificar_operacion(pais_origen, pais_destino):
    origen = pais_origen.strip().casefold()
    destino = pais_destino.strip().casefold()
    if not origen or not destino:
        return ""
    if origen == "chile" and destino != "chile":
        return "EXPORTACION"
    if origen != "chile" and destino == "chile":
        return "IMPORTACION"
    return "OTRA"


class PerfilUsuario(models.Model):
    class Rol(models.TextChoices):
        USUARIO = (
            "USUARIO",
            "Usuario",
        )

        ENCARGADO = (
            "ENCARGADO",
            "Encargado",
        )

        ADMINISTRADOR = (
            "ADMINISTRADOR",
            "Administrador",
        )

    usuario = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="perfil_cintac",
    )

    rol = models.CharField(
        max_length=20,
        choices=Rol.choices,
        default=Rol.USUARIO,
        db_index=True,
    )

    autorizado = models.BooleanField(
        default=False,
    )

    puede_gestionar_datos = models.BooleanField(
        default=False,
    )

    class Meta:
        indexes = [
            models.Index(
                fields=[
                    "rol",
                    "autorizado",
                ],
                name="perfil_rol_aut_idx",
            ),
        ]

    @property
    def es_administrador(self):
        return (
            self.rol
            == self.Rol.ADMINISTRADOR
        )

    @property
    def es_encargado(self):
        return (
            self.rol
            == self.Rol.ENCARGADO
        )

    def __str__(self):
        estado = (
            "Autorizado"
            if self.autorizado
            else "No autorizado"
        )

        return (
            f"{self.usuario.username} - "
            f"{self.get_rol_display()} - "
            f"{estado}"
        )


class Puerto(models.Model):
    nombre = models.CharField(
        max_length=100,
    )

    pais = models.CharField(
        max_length=100,
    )

    class Meta:
        ordering = ["nombre"]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "nombre",
                    "pais",
                ],
                name="puerto_nombre_pais_unico",
            )
        ]

    def __str__(self):
        return (
            f"{self.nombre} - "
            f"{self.pais}"
        )


class TipoContenedor(models.Model):
    codigo = models.CharField(
        max_length=2,
        unique=True,
    )

    nombre = models.CharField(
        max_length=50,
    )

    capacidad_tn = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        default=Decimal("25.00"),
        validators=[
            MinValueValidator(
                Decimal("0.01")
            )
        ],
    )

    activo = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["codigo"]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    capacidad_tn__gt=0
                ),
                name=(
                    "tipo_contenedor_"
                    "capacidad_positiva"
                ),
            )
        ]

    def clean(self):
        super().clean()

        if (
            self.capacidad_tn is not None
            and self.capacidad_tn <= 0
        ):
            raise ValidationError(
                {
                    "capacidad_tn":
                        (
                            "La capacidad debe "
                            "ser mayor que cero."
                        )
                }
            )

    def __str__(self):
        return (
            f"{self.nombre} - "
            f"{self.capacidad_tn} TN"
        )


class Ruta(models.Model):
    TIPO_RUTA_CHOICES = [
        (
            "Directo",
            "Directo",
        ),
        (
            "Transbordo",
            "Transbordo",
        ),
        (
            "Directo / Transbordo",
            "Directo / Transbordo",
        ),
    ]

    puerto_origen = models.ForeignKey(
        Puerto,
        on_delete=models.PROTECT,
        related_name="rutas_origen",
    )

    puerto_destino = models.ForeignKey(
        Puerto,
        on_delete=models.PROTECT,
        related_name="rutas_destino",
    )

    tipo_ruta = models.CharField(
        max_length=30,
        choices=TIPO_RUTA_CHOICES,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "puerto_origen",
                    "puerto_destino",
                ],
                name=(
                    "ruta_origen_"
                    "destino_unica"
                ),
            ),

            models.CheckConstraint(
                condition=~models.Q(
                    puerto_origen=models.F(
                        "puerto_destino"
                    )
                ),
                name=(
                    "ruta_origen_"
                    "destino_distintos"
                ),
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.puerto_origen_id is not None
            and self.puerto_destino_id is not None
            and self.puerto_origen_id
            == self.puerto_destino_id
        ):
            raise ValidationError(
                {
                    "puerto_destino":
                        (
                            "El puerto de destino "
                            "debe ser distinto al "
                            "puerto de origen."
                        )
                }
            )

    def __str__(self):
        return (
            f"{self.puerto_origen.nombre} "
            f"→ "
            f"{self.puerto_destino.nombre}"
        )


class Tarifa(models.Model):
    TIPO_CONTENEDOR_CHOICES = [
        (
            "20",
            "20 pies",
        ),
        (
            "40",
            "40 pies",
        ),
    ]

    ruta = models.ForeignKey(
        Ruta,
        on_delete=models.CASCADE,
        related_name="tarifas",
    )

    tipo_contenedor = models.CharField(
        max_length=2,
        choices=TIPO_CONTENEDOR_CHOICES,
    )

    valor_minimo = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.01")
            )
        ],
    )

    valor_maximo = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[
            MinValueValidator(
                Decimal("0.01")
            )
        ],
    )

    fuente = models.CharField(
        max_length=200,
        blank=True,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "ruta",
                    "tipo_contenedor",
                ],
                name=(
                    "tarifa_ruta_"
                    "contenedor_unica"
                ),
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_minimo__gt=0
                ),
                name=(
                    "tarifa_minima_"
                    "positiva"
                ),
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_maximo__gt=0
                ),
                name=(
                    "tarifa_maxima_"
                    "positiva"
                ),
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_maximo__gte=models.F(
                        "valor_minimo"
                    )
                ),
                name=(
                    "tarifa_maxima_"
                    "mayor_igual_minima"
                ),
            ),
        ]

    def clean(self):
        super().clean()

        errores = {}

        if (
            self.valor_minimo is not None
            and self.valor_minimo <= 0
        ):
            errores["valor_minimo"] = (
                "La tarifa mínima debe "
                "ser mayor que cero."
            )

        if (
            self.valor_maximo is not None
            and self.valor_maximo <= 0
        ):
            errores["valor_maximo"] = (
                "La tarifa máxima debe "
                "ser mayor que cero."
            )

        if (
            self.valor_minimo is not None
            and self.valor_maximo is not None
            and self.valor_maximo
            < self.valor_minimo
        ):
            errores["valor_maximo"] = (
                "La tarifa máxima no "
                "puede ser menor que "
                "la tarifa mínima."
            )

        if errores:
            raise ValidationError(
                errores
            )

    def __str__(self):
        return (
            f"{self.ruta} - "
            f"{self.tipo_contenedor} pies"
        )


class TiempoTransito(models.Model):
    ruta = models.OneToOneField(
        Ruta,
        on_delete=models.CASCADE,
        related_name="tiempo_transito",
    )

    dias_minimos = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1)
        ],
    )

    dias_maximos = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1)
        ],
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    dias_minimos__gte=1
                ),
                name=(
                    "transito_minimo_"
                    "positivo"
                ),
            ),

            models.CheckConstraint(
                condition=models.Q(
                    dias_maximos__gte=1
                ),
                name=(
                    "transito_maximo_"
                    "positivo"
                ),
            ),

            models.CheckConstraint(
                condition=models.Q(
                    dias_maximos__gte=models.F(
                        "dias_minimos"
                    )
                ),
                name=(
                    "transito_maximo_"
                    "mayor_igual_minimo"
                ),
            ),
        ]

    def clean(self):
        super().clean()

        errores = {}

        if (
            self.dias_minimos is not None
            and self.dias_minimos < 1
        ):
            errores["dias_minimos"] = (
                "El tránsito mínimo "
                "debe ser mayor que cero."
            )

        if (
            self.dias_maximos is not None
            and self.dias_maximos < 1
        ):
            errores["dias_maximos"] = (
                "El tránsito máximo "
                "debe ser mayor que cero."
            )

        if (
            self.dias_minimos is not None
            and self.dias_maximos is not None
            and self.dias_maximos
            < self.dias_minimos
        ):
            errores["dias_maximos"] = (
                "El tránsito máximo no "
                "puede ser menor que "
                "el tránsito mínimo."
            )

        if errores:
            raise ValidationError(
                errores
            )

    def __str__(self):
        return (
            f"{self.ruta} - "
            f"{self.dias_minimos} a "
            f"{self.dias_maximos} días"
        )


class TipoCambio(models.Model):
    moneda_origen = models.CharField(
        max_length=3,
        default="USD",
    )

    moneda_destino = models.CharField(
        max_length=3,
        default="CLP",
    )

    valor = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        validators=[
            MinValueValidator(
                Decimal("0.0001")
            )
        ],
    )

    fecha_referencia = models.DateField()

    fuente = models.CharField(
        max_length=100,
    )

    obtenido_en = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = [
            "-fecha_referencia",
            "-obtenido_en",
        ]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    valor__gt=0
                ),
                name=(
                    "tipo_cambio_"
                    "valor_positivo"
                ),
            ),

            models.UniqueConstraint(
                fields=[
                    "moneda_origen",
                    "moneda_destino",
                    "fecha_referencia",
                ],
                name=(
                    "tipo_cambio_"
                    "monedas_fecha_unica"
                ),
            ),
        ]

    def clean(self):
        super().clean()

        errores = {}

        if (
            self.valor is not None
            and self.valor <= 0
        ):
            errores["valor"] = (
                "El tipo de cambio "
                "debe ser mayor que cero."
            )

        if (
            self.moneda_origen
            and self.moneda_destino
            and self.moneda_origen
            == self.moneda_destino
        ):
            errores["moneda_destino"] = (
                "Las monedas deben ser distintas."
            )

        if errores:
            raise ValidationError(
                errores
            )

    def __str__(self):
        return (
            f"{self.moneda_origen}/"
            f"{self.moneda_destino} - "
            f"{self.valor} - "
            f"{self.fecha_referencia}"
        )


class Cotizacion(models.Model):
    usuario = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="cotizaciones_cintac",
    )

    creada_en = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    origen = models.CharField(
        max_length=100,
        db_index=True,
    )

    pais_origen = models.CharField(
        max_length=100,
    )

    destino = models.CharField(
        max_length=100,
        db_index=True,
    )

    pais_destino = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    tipo_operacion = models.CharField(
        max_length=11,
        choices=[
            ("IMPORTACION", "Importación"),
            ("EXPORTACION", "Exportación"),
            ("OTRA", "Otra operación"),
        ],
        blank=True,
        default="",
        db_index=True,
    )

    tipo_ruta = models.CharField(
        max_length=30,
    )

    peso_kg = models.DecimalField(
        max_digits=21,
        decimal_places=3,
    )

    peso_tn = models.DecimalField(
        max_digits=18,
        decimal_places=3,
    )

    tipo_contenedor = models.CharField(
        max_length=2,
        db_index=True,
    )

    nombre_contenedor = models.CharField(
        max_length=50,
    )

    capacidad_tn = models.DecimalField(
        max_digits=6,
        decimal_places=2,
    )

    cantidad = models.PositiveBigIntegerField()

    tarifa_min = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    tarifa_max = models.DecimalField(
        max_digits=12,
        decimal_places=2,
    )

    total_min = models.DecimalField(
        max_digits=20,
        decimal_places=2,
    )

    total_max = models.DecimalField(
        max_digits=20,
        decimal_places=2,
    )

    es_sugerida = models.BooleanField(
        default=False,
    )

    contingencia = models.PositiveIntegerField(
        default=0,
    )

    transito_original_min = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    transito_original_max = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    transito_min = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    transito_max = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    fuente_tarifa = models.CharField(
        max_length=200,
        blank=True,
    )

    valor_carga = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "Valor de carga opcional en USD sumado "
            "una vez al total estimado del flete."
        ),
    )

    class MonedaValorCarga(models.TextChoices):
        USD = "USD", "Dólar estadounidense"
        CLP = "CLP", "Peso chileno"

    valor_carga_moneda = models.CharField(
        max_length=3,
        choices=MonedaValorCarga.choices,
        default=MonedaValorCarga.USD,
        help_text=(
            "Moneda en que el usuario ingresó "
            "el valor de carga."
        ),
    )

    valor_carga_ingresado = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text=(
            "Valor de carga tal como fue ingresado, "
            "en la moneda indicada. valor_carga guarda "
            "su equivalente en USD."
        ),
    )

    flete_local = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0.00"))
    flete_local_ingresado = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    flete_local_moneda = models.CharField(max_length=3, choices=[("USD", "Dólar estadounidense"), ("CLP", "Peso chileno")], default="USD")

    gastos_puerto = models.DecimalField(max_digits=20, decimal_places=2, default=Decimal("0.00"))
    gastos_puerto_ingresado = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    gastos_puerto_moneda = models.CharField(max_length=3, choices=[("USD", "Dólar estadounidense"), ("CLP", "Peso chileno")], default="USD")

    conversion_disponible = models.BooleanField(
        default=False,
    )

    tipo_cambio = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        null=True,
        blank=True,
    )

    fecha_tipo_cambio = models.DateField(
        null=True,
        blank=True,
    )

    fuente_tipo_cambio = models.CharField(
        max_length=100,
        blank=True,
    )

    modo_tipo_cambio = models.CharField(
        max_length=30,
        blank=True,
    )

    total_min_clp = models.DecimalField(
        max_digits=24,
        decimal_places=2,
        null=True,
        blank=True,
    )

    total_max_clp = models.DecimalField(
        max_digits=24,
        decimal_places=2,
        null=True,
        blank=True,
    )

    # Instantánea del total final (flete + valor de carga) tal como
    # se informó al usuario. Se persiste para que el historial nunca
    # dependa de recalcular con reglas, tarifas o dólares posteriores.
    total_final_min = models.DecimalField(
        max_digits=21,
        decimal_places=2,
        null=True,
        blank=True,
    )

    total_final_max = models.DecimalField(
        max_digits=21,
        decimal_places=2,
        null=True,
        blank=True,
    )

    total_final_min_clp = models.DecimalField(
        max_digits=25,
        decimal_places=2,
        null=True,
        blank=True,
    )

    total_final_max_clp = models.DecimalField(
        max_digits=25,
        decimal_places=2,
        null=True,
        blank=True,
    )

    class Meta:
        ordering = [
            "-creada_en",
            "-id",
        ]

        indexes = [
            models.Index(
                fields=[
                    "usuario",
                    "-creada_en",
                ],
                name="cot_usuario_fecha_idx",
            ),

            models.Index(
                fields=[
                    "tipo_contenedor",
                    "-creada_en",
                ],
                name="cot_contenedor_fecha_idx",
            ),

            models.Index(
                fields=[
                    "origen",
                    "destino",
                ],
                name="cot_ruta_snapshot_idx",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    peso_kg__gt=0
                ),
                name="cot_peso_kg_positivo",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    peso_tn__gt=0
                ),
                name="cot_peso_tn_positivo",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    cantidad__gte=1
                ),
                name="cot_cantidad_positiva",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    tarifa_max__gte=models.F(
                        "tarifa_min"
                    )
                ),
                name="cot_tarifa_rango_valido",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    total_max__gte=models.F(
                        "total_min"
                    )
                ),
                name="cot_total_rango_valido",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_carga__gte=0
                ),
                name="cot_valor_carga_no_negativo",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_carga_ingresado__gte=0
                ),
                name="cot_valor_carga_ing_no_neg",
            ),

            models.CheckConstraint(
                condition=models.Q(
                    valor_carga_moneda__in=[
                        "USD",
                        "CLP",
                    ]
                ),
                name="cot_valor_carga_moneda_valida",
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(total_final_min__isnull=True)
                    | models.Q(
                        total_final_min__gte=models.F("total_min")
                    )
                ),
                name="cot_total_final_min_ge_flete",
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(total_final_max__isnull=True)
                    | models.Q(
                        total_final_max__gte=models.F("total_max")
                    )
                ),
                name="cot_total_final_max_ge_flete",
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(flete_local__gte=0, flete_local_ingresado__gte=0, flete_local_moneda__in=["USD", "CLP"])
                    & (models.Q(flete_local_ingresado__gt=0) | models.Q(flete_local=0))
                    & (models.Q(flete_local_moneda="CLP") | models.Q(flete_local=models.F("flete_local_ingresado")))
                ),
                name="cot_flete_local_coherente",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(gastos_puerto__gte=0, gastos_puerto_ingresado__gte=0, gastos_puerto_moneda__in=["USD", "CLP"])
                    & (models.Q(gastos_puerto_ingresado__gt=0) | models.Q(gastos_puerto=0))
                    & (models.Q(gastos_puerto_moneda="CLP") | models.Q(gastos_puerto=models.F("gastos_puerto_ingresado")))
                ),
                name="cot_gastos_puerto_coherente",
            ),

            # Sin monto ingresado no puede existir cargo en USD.
            models.CheckConstraint(
                condition=(
                    models.Q(valor_carga_ingresado__gt=0)
                    | models.Q(valor_carga=0)
                ),
                name="cot_valor_carga_sin_monto_cero",
            ),

            # En USD el equivalente es el mismo monto ingresado.
            models.CheckConstraint(
                condition=(
                    models.Q(valor_carga_moneda="CLP")
                    | models.Q(
                        valor_carga=models.F("valor_carga_ingresado")
                    )
                ),
                name="cot_valor_carga_usd_coherente",
            ),
        ]

    def __str__(self):
        return (
            f"Cotización #{self.id} - "
            f"{self.usuario.username} - "
            f"{self.origen} → {self.destino}"
        )

class OperacionDatosMaestros(models.Model):
    """
    Bitácora de cambios administrativos sobre los datos maestros.

    Cada importación o restauración guarda quién la realizó, cuándo,
    con qué archivo (nombre y SHA-256), un resumen del resultado y una
    instantánea completa del estado ANTERIOR. Esa instantánea permite
    recuperar los datos maestros previos de forma controlada; la propia
    restauración vuelve a registrar el estado que reemplaza, por lo
    que también puede revertirse.
    """

    class Tipo(models.TextChoices):
        IMPORTACION_EXCEL = (
            "IMPORTACION_EXCEL",
            "Importación Excel",
        )
        RESTAURACION = (
            "RESTAURACION",
            "Restauración",
        )
        EDICION_MANUAL = (
            "EDICION_MANUAL",
            "Edición manual",
        )

    class Estado(models.TextChoices):
        COMPLETADA = "COMPLETADA", "Completada"
        FALLIDA = "FALLIDA", "Fallida"

    tipo = models.CharField(
        max_length=20,
        choices=Tipo.choices,
    )

    estado = models.CharField(
        max_length=12,
        choices=Estado.choices,
        default=Estado.COMPLETADA,
    )

    usuario = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="operaciones_datos_cintac",
    )

    usuario_username = models.CharField(
        max_length=150,
        help_text="Nombre de usuario conservado aunque la cuenta cambie.",
    )

    creada_en = models.DateTimeField(
        auto_now_add=True,
    )

    archivo_nombre = models.CharField(
        max_length=255,
        blank=True,
    )

    archivo_sha256 = models.CharField(
        max_length=64,
        blank=True,
    )

    resumen = models.JSONField(
        default=dict,
        blank=True,
    )

    estado_previo = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Instantánea de los datos maestros antes de la operación."
        ),
    )

    restaurada_desde = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="restauraciones",
    )

    detalle = models.TextField(
        blank=True,
    )

    class Meta:
        ordering = [
            "-creada_en",
            "-id",
        ]

        indexes = [
            models.Index(
                fields=["-creada_en"],
                name="op_datos_fecha_idx",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    tipo__in=[
                        "IMPORTACION_EXCEL",
                        "RESTAURACION",
                        "EDICION_MANUAL",
                    ]
                ),
                name="op_datos_tipo_valido",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(tipo="RESTAURACION")
                    | ~models.Q(estado="COMPLETADA")
                    | models.Q(restaurada_desde__isnull=False)
                ),
                name="op_datos_restauracion_con_origen",
            ),
        ]

    def __str__(self):
        return (
            f"{self.get_tipo_display()} #{self.id} - "
            f"{self.usuario_username} - "
            f"{self.get_estado_display()}"
        )


class DetalleCotizacionContenedor(models.Model):
    cotizacion = models.ForeignKey(
        Cotizacion,
        on_delete=models.CASCADE,
        related_name="detalle_contenedores",
    )
    tipo_contenedor = models.CharField(max_length=2)
    nombre_contenedor = models.CharField(max_length=50)
    capacidad_tn = models.DecimalField(max_digits=6, decimal_places=2)
    cantidad = models.PositiveBigIntegerField()
    tarifa_min = models.DecimalField(max_digits=12, decimal_places=2)
    tarifa_max = models.DecimalField(max_digits=12, decimal_places=2)
    total_min = models.DecimalField(max_digits=20, decimal_places=2)
    total_max = models.DecimalField(max_digits=20, decimal_places=2)
    fuente_tarifa = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["tipo_contenedor"]
        constraints = [
            models.UniqueConstraint(
                fields=["cotizacion", "tipo_contenedor"],
                name="detalle_cot_tipo_unico",
            ),
            models.CheckConstraint(
                condition=models.Q(cantidad__gte=1),
                name="detalle_cot_cantidad_positiva",
            ),
            models.CheckConstraint(
                condition=models.Q(tarifa_max__gte=models.F("tarifa_min")),
                name="detalle_cot_tarifa_rango",
            ),
            models.CheckConstraint(
                condition=models.Q(total_max__gte=models.F("total_min")),
                name="detalle_cot_total_rango",
            ),
        ]

    def __str__(self):
        return f"Cotización #{self.cotizacion_id} - {self.cantidad} x {self.tipo_contenedor}"
