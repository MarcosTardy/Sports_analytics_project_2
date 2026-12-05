"""Obtiene enlaces y datos de atribución de fotos de Wikimedia Commons."""

import csv
import json
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DATOS = Path(__file__).resolve().parent / "data"
USER_AGENT = "ProyectoWyscout/1.0 (estudio de jugadores de la Premier League 2017-18)"


class TextoHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.partes = []

    def handle_data(self, datos):
        self.partes.append(datos)


def texto(valor):
    analizador = TextoHTML()
    analizador.feed(valor)
    return " ".join(" ".join(analizador.partes).split())


def consultar(url, parametros):
    peticion = Request(f"{url}?{urlencode(parametros)}", headers={"User-Agent": USER_AGENT})
    for intento in range(3):
        try:
            with urlopen(peticion, timeout=45) as respuesta:
                return json.load(respuesta)
        except HTTPError as error:
            if error.code != 429 or intento == 2:
                raise
            espera = error.headers.get("Retry-After", "60")
            espera = max(60, int(espera)) if espera.isdigit() else 60
            print(f"Wikimedia ha solicitado esperar {espera} segundos.", flush=True)
            time.sleep(espera)


def bloques(valores, tamano=40):
    for inicio in range(0, len(valores), tamano):
        yield valores[inicio:inicio + tamano]


def obtener_fotos():
    with (DATOS / "perfiles_jugadores_2017_18.csv").open(encoding="utf-8", newline="") as archivo:
        perfiles = list(csv.DictReader(archivo))

    ids = sorted({p["wikidata_id"] for p in perfiles if p["wikidata_id"]})
    cache_imagenes = DATOS / "wikidata_imagenes_cache.json"
    imagenes = json.loads(cache_imagenes.read_text(encoding="utf-8")) if cache_imagenes.exists() else {}
    for bloque in bloques(ids):
        bloque = [identificador for identificador in bloque if identificador not in imagenes]
        if not bloque:
            continue
        respuesta = consultar("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(bloque), "props": "claims", "format": "json"
        })
        for identificador, entidad in respuesta["entities"].items():
            imagenes[identificador] = ""
            declaraciones = entidad.get("claims", {}).get("P18", [])
            for declaracion in declaraciones:
                valor = declaracion.get("mainsnak", {}).get("datavalue", {}).get("value")
                if valor:
                    imagenes[identificador] = "File:" + valor
                    break
        cache_imagenes.write_text(json.dumps(imagenes, ensure_ascii=False), encoding="utf-8")
        time.sleep(2)

    cache_detalles = DATOS / "commons_fotos_cache.json"
    detalles = json.loads(cache_detalles.read_text(encoding="utf-8")) if cache_detalles.exists() else {}
    for bloque in bloques(sorted({imagen for imagen in imagenes.values() if imagen})):
        bloque = [titulo for titulo in bloque if titulo not in detalles]
        if not bloque:
            continue
        respuesta = consultar("https://commons.wikimedia.org/w/api.php", {
            "action": "query", "titles": "|".join(bloque), "prop": "imageinfo",
            "iiprop": "url|extmetadata", "redirects": "1", "format": "json"
        })
        query = respuesta.get("query", {})
        alias = {r["from"]: r["to"] for r in query.get("normalized", []) + query.get("redirects", [])}
        paginas = {p["title"]: p for p in query.get("pages", {}).values()}
        for titulo in bloque:
            actual = titulo
            while actual in alias and alias[actual] != actual:
                actual = alias[actual]
            informacion = paginas.get(actual, {}).get("imageinfo", [])
            if not informacion:
                detalles[titulo] = {}
                continue
            imagen = informacion[0]
            meta = imagen.get("extmetadata", {})
            detalles[titulo] = {
                "url_foto": imagen.get("url", ""),
                "pagina_foto": imagen.get("descriptionurl", ""),
                "licencia": texto(meta.get("LicenseShortName", {}).get("value", "")),
                "url_licencia": meta.get("LicenseUrl", {}).get("value", ""),
                "autor": texto(meta.get("Artist", {}).get("value", "")),
            }
        cache_detalles.write_text(json.dumps(detalles, ensure_ascii=False), encoding="utf-8")
        time.sleep(2)

    campos = ["playerId", "playerName", "wikidata_id", "url_foto", "pagina_foto", "licencia", "url_licencia", "autor"]
    with (DATOS / "fotos_jugadores_2017_18.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos)
        escritor.writeheader()
        for perfil in perfiles:
            fila = {c: perfil[c] for c in ("playerId", "playerName", "wikidata_id")}
            fila.update(detalles.get(imagenes.get(perfil["wikidata_id"]), {}))
            escritor.writerow(fila)

    print(f"Jugadores: {len(perfiles)}")
    print(f"Fotos encontradas: {sum(1 for p in perfiles if detalles.get(imagenes.get(p['wikidata_id']), {}).get('url_foto'))}")


if __name__ == "__main__":
    obtener_fotos()
