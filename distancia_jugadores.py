from math import dist, isfinite


def distancia_euclidea(vector_jugador_1, vector_jugador_2):
    """Calcula la distancia entre dos vectores originales de 108 características.

    Ambos vectores deben tener las mismas categorías y zonas en el mismo orden.
    Cuanto menor es la distancia, más similares son los perfiles de acciones.
    """
    vector_1 = tuple(vector_jugador_1)
    vector_2 = tuple(vector_jugador_2)

    if len(vector_1) != 108 or len(vector_2) != 108:
        raise ValueError("Cada vector debe contener 108 características.")
    if not all(isfinite(valor) for valor in (*vector_1, *vector_2)):
        raise ValueError("Los vectores deben contener valores finitos.")

    return dist(vector_1, vector_2)
