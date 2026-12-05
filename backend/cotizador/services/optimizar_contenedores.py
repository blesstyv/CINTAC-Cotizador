from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from math import gcd


@dataclass(frozen=True)
class CombinacionContenedores:
    cantidad_20: int
    cantidad_40: int
    capacidad_total_tn: Decimal
    total_min: Decimal
    total_max: Decimal

    @property
    def cantidad_total(self):
        return self.cantidad_20 + self.cantidad_40

    @property
    def costo_promedio(self):
        with localcontext() as contexto:
            contexto.prec = 40
            return (self.total_min + self.total_max) / Decimal(2)


def _entero(valor, decimales, enteros):
    try:
        numero = Decimal(str(valor))
        if not numero.is_finite() or numero <= 0 or numero.adjusted() >= enteros:
            raise ValueError('Valor fuera de rango.')
        _, digitos, exponente = numero.as_tuple()
        desplazamiento = exponente + decimales
        if desplazamiento < 0:
            if -desplazamiento >= len(digitos) or any(digitos[desplazamiento:]):
                raise ValueError('Precision decimal no permitida.')
            digitos = digitos[:desplazamiento]
            desplazamiento = 0
        return int(''.join(map(str, digitos))) * 10 ** desplazamiento
    except (InvalidOperation, TypeError, OverflowError) as error:
        raise ValueError('Valor numerico invalido.') from error


def _decimal(valor, decimales):
    escala = 10 ** decimales
    return Decimal(f'{valor // escala}.{valor % escala:0{decimales}d}')


def _techo(numerador, denominador):
    return -(-numerador // denominador)


def optimizar_combinacion_mixta(
    peso_tn, capacidad_20, capacidad_40,
    tarifa_min_20, tarifa_max_20, tarifa_min_40, tarifa_max_40,
):
    peso = _entero(peso_tn, 6, 15)
    capacidades = (_entero(capacidad_20, 2, 4) * 10000,
                   _entero(capacidad_40, 2, 4) * 10000)
    minimos = (_entero(tarifa_min_20, 2, 10), _entero(tarifa_min_40, 2, 10))
    maximos = (_entero(tarifa_max_20, 2, 10), _entero(tarifa_max_40, 2, 10))
    if any(a > b for a, b in zip(minimos, maximos)):
        raise ValueError('El rango de tarifas es invalido.')

    def clave(a, b):
        minimo = a * minimos[0] + b * minimos[1]
        maximo = a * maximos[0] + b * maximos[1]
        return (minimo + maximo, maximo, a + b, a)

    divisor = gcd(*capacidades)
    bloque20 = capacidades[1] // divisor
    bloque40 = capacidades[0] // divisor
    preferido = 0 if clave(bloque20, 0) <= clave(0, bloque40) else 1
    otro = 1 - preferido
    periodo = capacidades[preferido] // divisor
    restante = max(0, peso - sum(capacidades))
    limite = min(periodo - 1, _techo(restante, capacidades[otro]))

    mejor = None
    cantidades = None
    for extra_otro in range(limite + 1):
        extra_preferido = max(0, _techo(
            restante - extra_otro * capacidades[otro], capacidades[preferido]
        ))
        candidato = [1, 1]
        candidato[preferido] += extra_preferido
        candidato[otro] += extra_otro
        costo = clave(*candidato)
        if mejor is None or costo < mejor:
            mejor, cantidades = costo, candidato

    a, b = cantidades
    return CombinacionContenedores(
        a, b,
        _decimal(a * capacidades[0] + b * capacidades[1], 6),
        _decimal(mejor[0] - mejor[1], 2),
        _decimal(mejor[1], 2),
    )
