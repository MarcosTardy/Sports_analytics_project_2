"""Prepara los perfiles a partir de los datos Wyscout y estadísticas de la Premier.

Estadísticas: https://github.com/ethankaufman/PL-History-Dashboard/blob/main/data/player_seasons.csv
Identificadores: https://github.com/withqwerty/reep/blob/main/data/people.csv
Los equipos proceden de los eventos; la nacionalidad procede de passportArea.
"""

import csv
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


BASE = Path(__file__).resolve().parent
DATOS = BASE / "data"
CATEGORIAS = [
    "Defensive", "Long & Crosses", "Link-up Passing", "Shooting", "Header",
    "Progression & Dribbling", "Goalkeeper Leaving Line", "Goalkeeper Reflexes",
    "Goalkeeper Save Attempt",
]
POSICIONES = {"Defender", "Forward", "Goalkeeper", "Midfielder"}
COLUMNAS_VECTOR = [f"{categoria}_Z{zona}" for categoria in CATEGORIAS for zona in range(1, 13)]


def normalizar_nombre(nombre):
    nombre = unicodedata.normalize("NFKD", nombre.casefold())
    return " ".join("".join(c for c in nombre if c.isalnum() or c.isspace()).split())


def nombres_compatibles(nombre_a, nombre_b):
    a = normalizar_nombre(nombre_a).split()
    b = normalizar_nombre(nombre_b).split()
    if len(a) < 2 or len(b) < 2 or a[0] != b[0] or a[-1] != b[-1]:
        return False
    corto, largo = (a, b) if len(a) <= len(b) else (b, a)
    restantes = iter(largo)
    return all(any(token == candidato for candidato in restantes) for token in corto)


def leer_csv(ruta):
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def preparar():
    equipos = {fila["teamId"]: fila["teamName"] for fila in leer_csv(DATOS / "equipos_fixed.csv")}
    with (DATOS / "players.json").open(encoding="utf-8") as archivo:
        jugadores = {str(j["wyId"]): j for j in json.load(archivo)}

    # El campo player_id de la fuente de estadísticas usa el ID numérico Opta.
    # Reep lo relaciona con los identificadores de Wyscout y Wikidata.
    # Se priorizan las relaciones con fecha coincidente; para las pendientes,
    # también se admite una relación inequívoca por identificador y nombre.
    identidades = defaultdict(list)
    with (DATOS / "reep_people.csv").open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            if fila["type"] == "player" and fila["key_wyscout"] in jugadores:
                identidades[fila["key_wyscout"]].append(fila)

    estadisticas = defaultdict(list)
    estadisticas_por_id = defaultdict(list)
    for fila in leer_csv(DATOS / "estadisticas_premier_original.csv"):
        if fila["season"].replace("–", "-") == "2017-18":
            clave = (normalizar_nombre(fila["player"]), fila["birth_date"])
            estadisticas[clave].append(fila)
            estadisticas_por_id[fila["player_id"]].append(fila)

    perfiles = {}
    with (DATOS / "eventos_fixed_filtered.csv").open(encoding="utf-8-sig", newline="") as archivo:
        for evento in csv.DictReader(archivo):
            jugador = evento["playerId"]
            nombre, posicion = evento["playerName"], evento["position"]
            categoria, zona, equipo = evento["category"], evento["zona"], evento["teamId"]
            if not jugador or not nombre or posicion not in POSICIONES or categoria not in CATEGORIAS or zona not in map(str, range(1, 13)):
                raise ValueError(f"Evento con datos de jugador, categoría o zona no válidos: {evento['id']}")
            if equipo not in equipos or jugador not in jugadores:
                raise ValueError(f"No se encuentra el equipo o el jugador del evento {evento['id']}.")
            perfil = perfiles.setdefault(jugador, {"nombre": nombre, "posicion": posicion, "equipos": set(), "conteos": Counter()})
            if (perfil["nombre"], perfil["posicion"]) != (nombre, posicion):
                raise ValueError(f"El jugador {jugador} tiene nombres o posiciones diferentes.")
            perfil["conteos"][f"{categoria}_Z{zona}"] += 1

    # Los equipos se obtienen de todos los eventos, no solo de los filtrados
    # que se usan para construir los vectores.
    with (DATOS / "eventos_fixed.csv").open(encoding="utf-8-sig", newline="") as archivo:
        for evento in csv.DictReader(archivo):
            jugador = evento["playerId"]
            if jugador in perfiles:
                equipo = evento["teamId"]
                if equipo not in equipos:
                    raise ValueError(f"No se encuentra el equipo del evento {evento['id']}.")
                perfiles[jugador]["equipos"].add(equipos[equipo])

    columnas = ["playerId", "playerName", "position", "equipos_2017_18", "nacionalidad_pasaporte", "birthDate", "acciones", "goles", "asistencias", "minutos", "estadisticas_player_id", "wikidata_id", "metodo_identificacion"] + COLUMNAS_VECTOR
    sin_coincidencia = []
    with (DATOS / "perfiles_jugadores_2017_18.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas)
        escritor.writeheader()
        for jugador, perfil in sorted(perfiles.items(), key=lambda item: int(item[0])):
            datos = jugadores[jugador]
            fecha = datos.get("birthDate", "")
            relaciones = [i for i in identidades[jugador] if i["date_of_birth"] == fecha]
            relaciones_pl = {i["key_opta_numeric"] for i in relaciones if i["key_opta_numeric"]}
            wikidata = {i["key_wikidata"] for i in relaciones if i["key_wikidata"]}
            encontrados = []
            metodo = ""
            if len(relaciones_pl) == 1:
                encontrados = estadisticas_por_id[next(iter(relaciones_pl))]
                if encontrados and all(e["birth_date"] == fecha for e in encontrados):
                    metodo = "identificadores Reep y fecha de nacimiento"
                else:
                    encontrados = []
            if not encontrados:
                encontrados = estadisticas.get((normalizar_nombre(perfil["nombre"]), fecha), [])
                if encontrados:
                    metodo = "nombre y fecha de nacimiento"
            relaciones_nombre = [i for i in identidades[jugador] if nombres_compatibles(perfil["nombre"], i["name"])]
            if len(relaciones_nombre) == 1:
                relacion = relaciones_nombre[0]
                if not wikidata and relacion["key_wikidata"]:
                    wikidata = {relacion["key_wikidata"]}
                if not encontrados and relacion["key_opta_numeric"]:
                    candidatos = estadisticas_por_id[relacion["key_opta_numeric"]]
                    if candidatos and all(normalizar_nombre(e["player"]) == normalizar_nombre(relacion["name"]) for e in candidatos):
                        encontrados = candidatos
                        metodo = "identificadores Reep y nombre"
            ids = {e["player_id"] for e in encontrados}
            if len(ids) != 1:
                encontrados = []
                metodo = ""
                sin_coincidencia.append((jugador, perfil["nombre"], fecha))
            acciones = sum(perfil["conteos"].values())
            fila = {
                "playerId": jugador, "playerName": perfil["nombre"], "position": perfil["posicion"],
                "equipos_2017_18": " | ".join(sorted(perfil["equipos"])),
                "nacionalidad_pasaporte": (datos.get("passportArea") or {}).get("name", ""),
                "birthDate": fecha, "acciones": acciones,
                "estadisticas_player_id": next(iter(ids)) if encontrados else "",
                "wikidata_id": next(iter(wikidata)) if len(wikidata) == 1 else "",
                "metodo_identificacion": metodo,
            }
            for campo, origen in (("goles", "goals"), ("asistencias", "assists"), ("minutos", "minutes")):
                fila[campo] = sum(int(e[origen]) for e in encontrados) if encontrados and all(e[origen].isdigit() for e in encontrados) else ""
            fila.update({columna: perfil["conteos"][columna] / acciones * 100 for columna in COLUMNAS_VECTOR})
            escritor.writerow(fila)

    print(f"Jugadores: {len(perfiles)}")
    print(f"Estadísticas identificadas: {len(perfiles) - len(sin_coincidencia)}")
    print(f"Pendientes de identificar: {len(sin_coincidencia)}")
    for jugador, nombre, fecha in sin_coincidencia:
        print(f"{jugador}: {nombre} ({fecha})")


if __name__ == "__main__":
    preparar()
