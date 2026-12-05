from decimal import (
    Decimal,
    ROUND_CEILING,
)

from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import (
    Cotizacion,
    DetalleCotizacionContenedor,
    Ruta,
    Tarifa,
    TiempoTransito,
    TipoContenedor,
    clasificar_operacion,
)

from .serializers import (
    CotizacionOperacionSerializer,
    OpcionesOperacionSerializer,
    RutaSerializer,
    TipoContenedorSerializer,
)

from .services.calculo_cotizacion import (
    ConversionNoDisponible,
    calcular_totales_finales,
    desglose_costos_adicionales,
    normalizar_valor_carga,
    redondear_clp,
)

from .services.optimizar_contenedores import optimizar_combinacion_mixta

from .services.tipo_cambio import (
    TipoCambioNoDisponible,
    convertir_usd_a_clp,
    obtener_tipo_cambio,
)


def convertir_peso(
    peso_carga,
    unidad_peso,
):
    if unidad_peso == "kg":
        peso_kg = peso_carga

        peso_tn = (
            peso_carga
            / Decimal("1000")
        )

    else:
        peso_tn = peso_carga

        peso_kg = (
            peso_carga
            * Decimal("1000")
        )

    return (
        peso_kg,
        peso_tn,
    )


def obtener_opciones(
    ruta,
    peso_tn,
    incluir_mixta=False,
):
    tipos = (
        TipoContenedor.objects
        .filter(
            activo=True
        )
        .order_by("id")
    )

    tarifas = {
        tarifa.tipo_contenedor:
            tarifa

        for tarifa in (
            Tarifa.objects
            .filter(
                ruta=ruta
            )
            .order_by("id")
        )
    }

    opciones = []

    for contenedor in tipos:
        capacidad_tn = (
            contenedor.capacidad_tn
        )

        if capacidad_tn <= 0 or contenedor.codigo == "MX":
            continue

        tarifa = tarifas.get(
            contenedor.codigo
        )

        if not tarifa:
            continue

        cantidad = int(
            (
                peso_tn
                / capacidad_tn
            ).to_integral_value(
                rounding=ROUND_CEILING
            )
        )

        total_min = (
            tarifa.valor_minimo
            * cantidad
        )

        total_max = (
            tarifa.valor_maximo
            * cantidad
        )

        costo_promedio = (
            total_min
            + total_max
        ) / Decimal("2")

        opciones.append(
            {
                "id":
                    contenedor.id,

                "codigo":
                    contenedor.codigo,

                "nombre":
                    contenedor.nombre,

                "capacidadTN":
                    str(
                        capacidad_tn
                    ),

                "cantidad":
                    cantidad,

                "tarifaMin":
                    str(
                        tarifa.valor_minimo
                    ),

                "tarifaMax":
                    str(
                        tarifa.valor_maximo
                    ),

                "totalMin":
                    str(
                        total_min
                    ),

                "totalMax":
                    str(
                        total_max
                    ),

                "fuente":
                    tarifa.fuente,

                "_costoPromedio":
                    costo_promedio,

                "_totalMax":
                    total_max,
            }
        )

    por_codigo = {opcion["codigo"]: opcion for opcion in opciones}
    if incluir_mixta and {"20", "40"} <= por_codigo.keys():
        veinte, cuarenta = por_codigo["20"], por_codigo["40"]
        mixta = optimizar_combinacion_mixta(
            peso_tn, veinte["capacidadTN"], cuarenta["capacidadTN"],
            veinte["tarifaMin"], veinte["tarifaMax"],
            cuarenta["tarifaMin"], cuarenta["tarifaMax"],
        )
        if mixta.total_max < Decimal("1e18"):
            detalles = []
            for opcion, cantidad in (
                (veinte, mixta.cantidad_20), (cuarenta, mixta.cantidad_40)
            ):
                detalles.append({
                    "codigo": opcion["codigo"],
                    "nombre": opcion["nombre"],
                    "capacidadTN": opcion["capacidadTN"],
                    "cantidad": cantidad,
                    "tarifaMin": opcion["tarifaMin"],
                    "tarifaMax": opcion["tarifaMax"],
                    "totalMin": str(Decimal(opcion["tarifaMin"]) * cantidad),
                    "totalMax": str(Decimal(opcion["tarifaMax"]) * cantidad),
                    "fuente": opcion["fuente"],
                })
            opciones.append({
                "id": max(opcion["id"] for opcion in opciones) + 1,
                "codigo": "MX",
                "nombre": "Combinación 20 y 40 pies",
                "capacidadTN": None,
                "capacidadTotalTN": str(mixta.capacidad_total_tn),
                "cantidad": mixta.cantidad_total,
                "tarifaMin": None,
                "tarifaMax": None,
                "totalMin": str(mixta.total_min),
                "totalMax": str(mixta.total_max),
                "fuente": "Ver detalle por contenedor",
                "detalleContenedores": detalles,
                "_costoPromedio": mixta.costo_promedio,
                "_totalMax": mixta.total_max,
            })

    if not opciones:
        return (
            [],
            None,
        )

    sugerida = min(
        opciones,
        key=lambda opcion: (
            opcion[
                "_costoPromedio"
            ],
            opcion[
                "_totalMax"
            ],
            opcion["id"],
        ),
    )

    codigo_sugerido = (
        sugerida["codigo"]
    )

    opciones_publicas = []

    for opcion in opciones:
        opciones_publicas.append(
            {
                clave: valor

                for clave, valor
                in opcion.items()

                if not clave.startswith(
                    "_"
                )
            }
        )

    return (
        opciones_publicas,
        codigo_sugerido,
    )


def _texto_o_nulo(valor):
    return (
        str(valor)
        if valor is not None
        else None
    )


@api_view(["GET"])
def listar_tipos_contenedor(
    request
):
    tipos = (
        TipoContenedor.objects
        .filter(
            activo=True
        )
        .order_by("id")
    )

    serializer = (
        TipoContenedorSerializer(
            tipos,
            many=True,
        )
    )

    return Response(
        serializer.data
    )


@api_view(["GET"])
def listar_rutas(
    request
):
    tarifas_ordenadas = (
        Tarifa.objects.order_by(
            "id"
        )
    )

    rutas = (
        Ruta.objects
        .select_related(
            "puerto_origen",
            "puerto_destino",
            "tiempo_transito",
        )
        .prefetch_related(
            Prefetch(
                "tarifas",
                queryset=
                    tarifas_ordenadas,
            )
        )
        .order_by("id")
    )

    serializer = RutaSerializer(
        rutas,
        many=True,
    )

    return Response(
        serializer.data
    )


@api_view(["POST"])
def obtener_opciones_contenedor(
    request
):
    serializer = (
        OpcionesOperacionSerializer(
            data=request.data
        )
    )

    serializer.is_valid(
        raise_exception=True
    )

    datos = (
        serializer.validated_data
    )

    ruta = get_object_or_404(
        Ruta.objects.select_related(
            "puerto_origen",
            "puerto_destino",
        ),
        id=datos["ruta_id"],
    )

    peso_kg, peso_tn = (
        convertir_peso(
            datos["peso_carga"],
            datos["unidad_peso"],
        )
    )

    opciones, sugerida = (
        obtener_opciones(
            ruta,
            peso_tn,
            incluir_mixta=datos.get("incluir_mixta", False),
        )
    )

    if not opciones:
        return Response(
            {
                "detail":
                    (
                        "No existen opciones "
                        "de contenedor disponibles "
                        "para esta ruta."
                    )
            },
            status=
                status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "pesoKg":
                str(peso_kg),

            "pesoTN":
                str(peso_tn),

            "sugerida":
                sugerida,

            "opciones":
                opciones,
        }
    )


@api_view(["POST"])
def cotizar_operacion(
    request
):
    serializer = (
        CotizacionOperacionSerializer(
            data=request.data
        )
    )

    serializer.is_valid(
        raise_exception=True
    )

    datos = (
        serializer.validated_data
    )

    ruta = get_object_or_404(
        Ruta.objects.select_related(
            "puerto_origen",
            "puerto_destino",
            "tiempo_transito",
        ),
        id=datos["ruta_id"],
    )

    peso_kg, peso_tn = (
        convertir_peso(
            datos["peso_carga"],
            datos["unidad_peso"],
        )
    )

    opciones, sugerida = (
        obtener_opciones(
            ruta,
            peso_tn,
            incluir_mixta=(
                datos.get("incluir_mixta", False)
                or datos["tipo_contenedor"] == "MX"
            ),
        )
    )

    opcion_seleccionada = next(
        (
            opcion

            for opcion
            in opciones

            if opcion["codigo"]
            == datos[
                "tipo_contenedor"
            ]
        ),
        None,
    )

    if not opcion_seleccionada:
        return Response(
            {
                "detail":
                    (
                        "El tipo de contenedor "
                        "seleccionado no está "
                        "disponible para esta ruta."
                    )
            },
            status=
                status.HTTP_400_BAD_REQUEST,
        )

    contingencia = datos.get(
        "contingencia",
        0,
    )

    total_min = Decimal(
        opcion_seleccionada[
            "totalMin"
        ]
    )

    total_max = Decimal(
        opcion_seleccionada[
            "totalMax"
        ]
    )

    valor_carga_moneda = datos.get(
        "moneda_valor_carga",
        "USD",
    )

    incluir_valor_carga = datos.get(
        "incluir_valor_carga",
        True,
    )

    cambio = None
    total_min_clp = None
    total_max_clp = None
    mensaje_conversion = None

    try:
        cambio = obtener_tipo_cambio()

    except TipoCambioNoDisponible:
        mensaje_conversion = (
            "La cotización en USD fue "
            "generada correctamente, pero "
            "la conversión automática a CLP "
            "no está disponible temporalmente."
        )

    conversion_disponible = cambio is not None

    tipo_cambio = (
        cambio["valor"]
        if cambio
        else None
    )

    if conversion_disponible:
        total_min_clp = redondear_clp(
            convertir_usd_a_clp(
                total_min,
                tipo_cambio,
            )
        )

        total_max_clp = redondear_clp(
            convertir_usd_a_clp(
                total_max,
                tipo_cambio,
            )
        )

    # Valor monetario de la carga: se suma una sola vez al flete.
    # Inactivo, vacío o 0 => 0 (el total final es el flete).
    try:
        valor_carga = normalizar_valor_carga(
            datos.get("valor_carga"),
            valor_carga_moneda,
            incluir=incluir_valor_carga,
            tipo_cambio=tipo_cambio,
        )

    except ConversionNoDisponible:
        return Response(
            {
                "valor_carga": [
                    (
                        "No es posible convertir el "
                        "valor de carga en CLP porque "
                        "no hay un tipo de cambio "
                        "disponible. Ingréselo en USD."
                    )
                ]
            },
            status=
                status.HTTP_400_BAD_REQUEST,
        )

    costos = {}
    for campo in ("flete_local", "gastos_puerto"):
        try:
            costos[campo] = normalizar_valor_carga(
                datos.get(campo), datos.get(f"moneda_{campo}", "USD"),
                tipo_cambio=tipo_cambio,
            )
        except ConversionNoDisponible:
            return Response(
                {campo: ["No hay tipo de cambio disponible. Ingrese el costo en USD."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

    totales = calcular_totales_finales(
        total_min,
        total_max,
        valor_carga,
        total_min_clp,
        total_max_clp,
        tipo_cambio,
        costos_adicionales=tuple(costos.values()),
    )

    fecha_tipo_cambio = (
        cambio["fecha"]
        if cambio
        else None
    )

    fuente_tipo_cambio = (
        cambio["fuente"]
        if cambio
        else None
    )

    modo_tipo_cambio = (
        cambio["modo"]
        if cambio
        else None
    )

    transito_original_min = None
    transito_original_max = None

    transito_min = None
    transito_max = None

    try:
        tiempo = (
            ruta.tiempo_transito
        )

        transito_original_min = (
            tiempo.dias_minimos
        )

        transito_original_max = (
            tiempo.dias_maximos
        )

        transito_min = (
            transito_original_min
            + contingencia
        )

        transito_max = (
            transito_original_max
            + contingencia
        )

    except TiempoTransito.DoesNotExist:
        pass

    es_sugerida = (
        opcion_seleccionada[
            "codigo"
        ]
        == sugerida
    )

    es_mixta = opcion_seleccionada["codigo"] == "MX"
    if es_mixta:
        valores = (
            (peso_tn, Decimal("0.0005"), Decimal("1e15")),
            (total_max, Decimal(0), Decimal("1e18")),
            (totales.total_final_max, Decimal(0), Decimal("1e19")),
            (total_max_clp, Decimal(0), Decimal("1e22")),
            (totales.total_final_max_clp, Decimal(0), Decimal("1e23")),
        )
        if any(valor is not None and not minimo <= valor < maximo
               for valor, minimo, maximo in valores):
            return Response(
                {"detail": "La cotización mixta excede el rango de almacenamiento."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    with transaction.atomic():
        cotizacion = (
            Cotizacion.objects.create(
                usuario=
                    request.user,

                origen=
                    ruta
                    .puerto_origen
                    .nombre,

                pais_origen=
                    ruta
                    .puerto_origen
                    .pais,

                destino=
                    ruta
                    .puerto_destino
                    .nombre,

                pais_destino=ruta.puerto_destino.pais,
                tipo_operacion=clasificar_operacion(
                    ruta.puerto_origen.pais, ruta.puerto_destino.pais
                ),

                tipo_ruta=
                    ruta.tipo_ruta,

                peso_kg=
                    peso_kg,

                peso_tn=
                    peso_tn,

                tipo_contenedor=
                    opcion_seleccionada[
                        "codigo"
                    ],

                nombre_contenedor=
                    opcion_seleccionada[
                        "nombre"
                    ],

                capacidad_tn=
                    Decimal(
                        opcion_seleccionada[
                            "capacidadTN"
                        ] if not es_mixta else "0"
                    ),

                cantidad=
                    opcion_seleccionada[
                        "cantidad"
                    ],

                tarifa_min=
                    Decimal(
                        opcion_seleccionada[
                            "tarifaMin"
                        ] if not es_mixta else "0"
                    ),

                tarifa_max=
                    Decimal(
                        opcion_seleccionada[
                            "tarifaMax"
                        ] if not es_mixta else "0"
                    ),

                total_min=
                    total_min,

                total_max=
                    total_max,

                es_sugerida=
                    es_sugerida,

                contingencia=
                    contingencia,

                transito_original_min=
                    transito_original_min,

                transito_original_max=
                    transito_original_max,

                transito_min=
                    transito_min,

                transito_max=
                    transito_max,

                fuente_tarifa=
                    opcion_seleccionada[
                        "fuente"
                    ]
                    or "",

                valor_carga=
                    valor_carga.usd,

                valor_carga_moneda=
                    valor_carga.moneda,

                valor_carga_ingresado=
                    valor_carga.ingresado,

                flete_local=costos["flete_local"].usd,
                flete_local_ingresado=costos["flete_local"].ingresado,
                flete_local_moneda=costos["flete_local"].moneda,
                gastos_puerto=costos["gastos_puerto"].usd,
                gastos_puerto_ingresado=costos["gastos_puerto"].ingresado,
                gastos_puerto_moneda=costos["gastos_puerto"].moneda,

                conversion_disponible=
                    conversion_disponible,

                tipo_cambio=
                    tipo_cambio,

                fecha_tipo_cambio=
                    fecha_tipo_cambio,

                fuente_tipo_cambio=
                    (
                        fuente_tipo_cambio
                        or ""
                    ),

                modo_tipo_cambio=
                    (
                        modo_tipo_cambio
                        or ""
                    ),

                total_min_clp=
                    total_min_clp,

                total_max_clp=
                    total_max_clp,

                total_final_min=
                    totales.total_final_min,

                total_final_max=
                    totales.total_final_max,

                total_final_min_clp=
                    totales.total_final_min_clp,

                total_final_max_clp=
                    totales.total_final_max_clp,
        )
        )
        detalles = opcion_seleccionada.get("detalleContenedores", [opcion_seleccionada])
        DetalleCotizacionContenedor.objects.bulk_create([
            DetalleCotizacionContenedor(
                cotizacion=cotizacion,
                tipo_contenedor=detalle["codigo"],
                nombre_contenedor=detalle["nombre"],
                capacidad_tn=Decimal(detalle["capacidadTN"]),
                cantidad=detalle["cantidad"],
                tarifa_min=Decimal(detalle["tarifaMin"]),
                tarifa_max=Decimal(detalle["tarifaMax"]),
                total_min=Decimal(detalle["totalMin"]),
                total_max=Decimal(detalle["totalMax"]),
                fuente_tarifa=detalle["fuente"] or "",
            )
            for detalle in detalles
        ])

    return Response(
        {
            **({
                "detalleContenedores": detalles,
                "capacidadTotalTN": opcion_seleccionada["capacidadTotalTN"],
            } if es_mixta else {}),
            "historialId":
                cotizacion.id,

            "rutaId":
                ruta.id,

            "origen":
                ruta.puerto_origen.nombre,

            "destino":
                ruta.puerto_destino.nombre,

            "pais":
                ruta.puerto_origen.pais,

            "paisDestino": cotizacion.pais_destino,
            "tipoOperacion": cotizacion.tipo_operacion,

            "tipoRuta":
                ruta.tipo_ruta,

            "pesoKg":
                str(peso_kg),

            "pesoTN":
                str(peso_tn),

            "tipoContenedor":
                opcion_seleccionada[
                    "codigo"
                ],

            "nombreContenedor":
                opcion_seleccionada[
                    "nombre"
                ],

            "capacidadTN":
                opcion_seleccionada[
                    "capacidadTN"
                ],

            "cantidad":
                opcion_seleccionada[
                    "cantidad"
                ],

            "tarifaMin":
                opcion_seleccionada[
                    "tarifaMin"
                ],

            "tarifaMax":
                opcion_seleccionada[
                    "tarifaMax"
                ],

            "totalMin":
                opcion_seleccionada[
                    "totalMin"
                ],

            "totalMax":
                opcion_seleccionada[
                    "totalMax"
                ],

            "esSugerida":
                es_sugerida,

            "transitoOriginalMin":
                transito_original_min,

            "transitoOriginalMax":
                transito_original_max,

            "transitoMin":
                transito_min,

            "transitoMax":
                transito_max,

            "contingencia":
                contingencia,

            "fuente":
                opcion_seleccionada[
                    "fuente"
                ],

            "conversionDisponible":
                conversion_disponible,

            "tipoCambio":
                (
                    str(tipo_cambio)
                    if tipo_cambio
                    is not None
                    else None
                ),

            "fechaTipoCambio":
                (
                    fecha_tipo_cambio
                    .isoformat()
                    if fecha_tipo_cambio
                    is not None
                    else None
                ),

            "fuenteTipoCambio":
                fuente_tipo_cambio,

            "modoTipoCambio":
                modo_tipo_cambio,

            "totalMinCLP":
                (
                    str(total_min_clp)
                    if total_min_clp
                    is not None
                    else None
                ),

            "totalMaxCLP":
                (
                    str(total_max_clp)
                    if total_max_clp
                    is not None
                    else None
                ),

            "mensajeConversion":
                mensaje_conversion,

            "incluyeValorCarga":
                valor_carga.incluido,

            "valorCarga":
                str(valor_carga.usd),

            "monedaValorCarga":
                valor_carga.moneda,

            "valorCargaIngresado":
                str(valor_carga.ingresado),

            **desglose_costos_adicionales(cotizacion),

            "totalFinalMin":
                str(totales.total_final_min),

            "totalFinalMax":
                str(totales.total_final_max),

            "totalFinalMinCLP":
                _texto_o_nulo(
                    totales.total_final_min_clp
                ),

            "totalFinalMaxCLP":
                _texto_o_nulo(
                    totales.total_final_max_clp
                ),

            "antiguedadTipoCambioDias":
                (
                    cambio.get("antiguedadDias")
                    if cambio
                    else None
                ),

            "tipoCambioDesactualizado":
                (
                    bool(cambio.get("desactualizado"))
                    if cambio
                    else False
                ),
        }
    )