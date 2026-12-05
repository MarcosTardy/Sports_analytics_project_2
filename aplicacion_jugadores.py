"""Buscador local de jugadores similares de la Premier League 2017/18."""

import argparse
import csv
import json
import re
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import sqrt
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from distancia_jugadores import distancia_euclidea
from preparar_perfiles_jugadores import COLUMNAS_VECTOR


DATOS = Path(__file__).resolve().parent / "data"
ARCHIVO_EVENTOS = DATOS / "eventos_fixed_filtered.csv"
POSICIONES = {"Goalkeeper": "Portero", "Defender": "Defensa", "Midfielder": "Centrocampista", "Forward": "Delantero"}
PATRON_POSICION = re.compile(r"^\(X:\s*([0-9.]+),\s*Y:\s*([0-9.]+)\)$")


def leer_csv(ruta):
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def cargar_jugadores():
    fotos = {fila["playerId"]: fila for fila in leer_csv(DATOS / "fotos_jugadores_2017_18.csv")}
    jugadores = {}
    for fila in leer_csv(DATOS / "perfiles_jugadores_2017_18.csv"):
        identificador = fila["playerId"]
        if identificador in jugadores or fila["position"] not in POSICIONES:
            raise ValueError(f"Jugador duplicado o posición desconocida: {identificador}")
        fila["vector"] = [float(fila[c]) for c in COLUMNAS_VECTOR]
        fila["foto"] = fotos.get(identificador, {})
        jugadores[identificador] = fila
    return jugadores


def comparar(jugadores, identificador, limite):
    elegido = jugadores[identificador]
    resultados = []
    for otro in jugadores.values():
        if otro["playerId"] != identificador and otro["position"] == elegido["position"]:
            resultados.append({
                "id": otro["playerId"], "nombre": otro["playerName"],
                "equipo": otro["equipos_2017_18"], "foto": otro["foto"],
                "distancia": distancia_euclidea(elegido["vector"], otro["vector"]),
            })
    resultados = sorted(resultados, key=lambda x: (x["distancia"], x["nombre"], x["id"]))[:limite]
    for resultado in resultados:
        distancia = resultado.pop("distancia")
        resultado["semejanza"] = max(0.0, min(100.0, 100 * (1 - distancia / (100 * sqrt(2)))))
    return resultados


@lru_cache(maxsize=394)
def obtener_posiciones(ruta, identificador):
    posiciones = []
    omitidos = 0
    with Path(ruta).open(encoding="utf-8-sig", newline="") as archivo:
        for evento in csv.DictReader(archivo):
            if evento["playerId"] != identificador:
                continue
            coincidencia = PATRON_POSICION.fullmatch(evento["pos_inicio"].strip())
            if not coincidencia:
                omitidos += 1
                continue
            x, y = map(float, coincidencia.groups())
            if not (0 <= x <= 100 and 0 <= y <= 100):
                omitidos += 1
                continue
            posiciones.append([x, y])
    return {"posiciones": posiciones, "omitidos": omitidos, "total": len(posiciones), "fuente": Path(ruta).name}


PAGINA = r'''<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Buscador de futbolistas · Premier 2017/18</title>
  <style>
    :root{font-family:Inter,Segoe UI,sans-serif;color:#142d28;background:#f4f7f4;font-synthesis:none}
    *{box-sizing:border-box} body{margin:0} header{background:#102e27;color:#fff;padding:22px max(5vw,24px)}
    .brand{font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:800;color:#9bdfbe}
    header h1{font-size:clamp(28px,4vw,46px);margin:10px 0 7px;letter-spacing:-.04em} header p{margin:0;color:#c3ddd1;line-height:1.5}
    main{max-width:1380px;margin:auto;padding:28px max(4vw,20px) 60px}.selector,.panel{background:#fff;border:1px solid #e1ebe4;border-radius:20px;box-shadow:0 6px 25px #17372b0a}
    .selector{display:grid;grid-template-columns:1fr 1.5fr .8fr;gap:18px;padding:20px;margin-bottom:24px}
    label{display:block;font-size:12px;font-weight:750;color:#526960;text-transform:uppercase;letter-spacing:.06em;margin-bottom:8px}
    select,input{width:100%;border:1px solid #cbdcd2;border-radius:10px;background:#fbfdfb;padding:12px;color:#18382f;font:inherit}
    input{margin-bottom:8px} select:focus,input:focus{outline:2px solid #45a97b;outline-offset:1px}
    .content{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.08fr);gap:24px;align-items:start}.content[hidden]{display:none}.left{display:grid;gap:24px}
    .panel{padding:24px}.eyebrow{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#388764;font-weight:800}
    h2{margin:6px 0 16px;font-size:24px;letter-spacing:-.03em}.profile{display:flex;gap:20px;align-items:center}
    .photo,.avatar{width:112px;height:112px;border-radius:16px;object-fit:cover;background:#e8f1ea;flex-shrink:0}.avatar{display:grid;place-items:center;color:#709083;font-size:13px;text-align:center}
    .profile h2{margin:5px 0}.muted{color:#647a70;font-size:14px;line-height:1.5}.facts{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.tag{background:#edf5ef;border-radius:30px;padding:6px 10px;font-size:12px;font-weight:700;color:#34674d}
    .stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:22px}.stat{background:#f5f8f5;border-radius:12px;padding:14px}.stat strong{display:block;font-size:23px;margin-top:4px}.stat span{font-size:12px;color:#657b70}
    .credit{font-size:11px;color:#71847b;line-height:1.5;margin-top:12px}.credit a{color:#337c59}
    .pitch{width:100%;height:auto;display:block;position:relative;pointer-events:none}.pitch-wrap{position:relative;background:#347957;border-radius:12px;overflow:hidden}.heat{position:absolute;left:2.5%;top:4.1667%;width:95%;height:91.6667%}.legend{display:flex;justify-content:space-between;font-size:12px;color:#61776d;margin-top:9px}.legend-bar{height:6px;border-radius:8px;margin-top:8px;background:linear-gradient(to right,#2875e4,#32cdd1,#f5ed43,#e32828)}
    .rank-head{display:flex;justify-content:space-between;align-items:center;gap:12px}.pill{background:#e8f4eb;color:#337a55;font-size:12px;font-weight:800;padding:7px 10px;border-radius:20px}.results{display:grid;gap:8px}.result{border:1px solid #e7eee8;border-radius:13px}.result:hover,.result.selected{border-color:#53a778;background:#f4faf6}.result-button{display:flex;align-items:center;gap:12px;width:100%;padding:11px;border:0;border-radius:13px;background:transparent;color:inherit;text-align:left;font:inherit;cursor:pointer}.result-button:focus-visible{outline:2px solid #45a97b;outline-offset:1px}.result-credit{display:block;color:#337c59;font-size:10px;margin:-4px 11px 9px 93px}.number{width:24px;color:#769084;font-weight:800;font-size:13px;text-align:center}.mini{width:46px;height:46px;border-radius:10px;object-fit:cover;background:#e8f1ea}.mini.avatar{display:grid;place-items:center;font-size:10px;flex-shrink:0}.result-info{flex:1;min-width:0}.result-info strong{display:block;font-size:14px}.result-info span{display:block;color:#71847b;font-size:12px;overflow-wrap:anywhere;margin-top:3px}.similarity{text-align:right;font-size:15px;font-weight:800;color:#277851;white-space:nowrap}.similarity small{display:block;color:#7c9086;font-size:10px;font-weight:600;margin-top:3px}
    .empty{color:#6b8075;text-align:center;padding:35px 10px;line-height:1.6}.error{color:#a53636}.footnote{font-size:12px;color:#71847b;line-height:1.5;margin-top:16px}
    @media(max-width:850px){.content{grid-template-columns:1fr}.selector{grid-template-columns:1fr 1fr}.selector>div:nth-child(2){grid-column:span 2;grid-row:2}} @media(max-width:500px){.selector{grid-template-columns:1fr}.selector>div:nth-child(2){grid-column:auto;grid-row:auto}.panel{padding:18px}.profile{align-items:flex-start}.photo,.avatar{width:85px;height:85px}.stats{gap:5px}.stat{padding:10px}}
  </style>
</head>
<body>
<header><div class="brand">Premier League · 2017/18</div><h1>Encuentra jugadores similares</h1><p>Explora futbolistas de la misma posición a partir de sus acciones.</p></header>
<main>
  <section class="selector" aria-label="Selección de jugador">
    <div><label for="posicion">1 · Posición</label><select id="posicion"><option value="">Elige una posición</option></select></div>
    <div><label for="buscar">2 · Futbolista</label><input id="buscar" type="search" placeholder="Buscar por nombre" disabled><select id="jugador" disabled><option value="">Elige un futbolista</option></select></div>
    <div><label for="limite">3 · Resultados</label><select id="limite"><option>5</option><option>10</option><option>15</option></select></div>
  </section>
  <div id="mensaje" class="empty">Selecciona una posición y un futbolista para comenzar.</div>
  <div id="contenido" class="content" hidden><div class="left">
    <section class="panel"><div class="eyebrow">Jugador seleccionado</div><div id="ficha"></div></section>
    <section class="panel"><div class="eyebrow">Distribución espacial</div><div id="mapa"></div><p class="footnote">Posición de inicio de los eventos registrados durante la temporada. No representa todos los movimientos del jugador.</p></section>
    <section class="panel" id="comparacion" hidden><div class="eyebrow">Jugador similar seleccionado</div><div id="estado-comparacion" class="muted"></div><div id="ficha-comparacion"></div><div id="mapa-comparacion"></div><p class="footnote">Posición de inicio de los eventos registrados durante la temporada. No representa todos los movimientos del jugador.</p></section>
  </div><section class="panel"><div class="rank-head"><div><div class="eyebrow">Misma posición</div><h2>Jugadores más parecidos</h2></div><span class="pill" id="cuenta"></span></div><p class="muted">Selecciona un jugador para ver su ficha y su mapa de acciones.</p><div id="resultados" class="results"></div><p class="footnote" id="explicacion">La semejanza se calcula respecto a la diferencia máxima posible entre perfiles de acciones. Un 100 % corresponde a perfiles idénticos.</p></section></div>
</main>
<script>
const $ = id => document.getElementById(id);
const nombresPosicion = {Goalkeeper:'Portero', Defender:'Defensa', Midfielder:'Centrocampista', Forward:'Delantero'};
let jugadores = [], version = 0, versionComparacion = 0;

function nodo(tag, clase, texto) {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function foto(datos, mini=false) {
  const url = datos?.url_foto;
  if (!url) return nodo('div', mini ? 'mini avatar' : 'avatar', 'Sin foto');
  const img = nodo('img', mini ? 'mini' : 'photo');
  img.src = url;
  img.alt = 'Foto del futbolista';
  img.referrerPolicy = 'no-referrer';
  img.onerror = () => img.replaceWith(nodo('div', mini ? 'mini avatar' : 'avatar', 'Sin foto'));
  return img;
}

function mostrarFicha(j, destino) {
  const cont = $(destino);
  cont.replaceChildren();
  const perfil = nodo('div', 'profile');
  perfil.append(foto(j.foto));
  const info = nodo('div');
  info.append(nodo('h2', '', j.playerName), nodo('div', 'muted', j.equipos_2017_18 || 'Equipo no disponible'));
  const etiquetas = nodo('div', 'facts');
  etiquetas.append(nodo('span', 'tag', nombresPosicion[j.position]), nodo('span', 'tag', j.nacionalidad_pasaporte || 'Nacionalidad no disponible'));
  info.append(etiquetas);
  perfil.append(info);
  cont.append(perfil);
  const stats = nodo('div', 'stats');
  for (const [nombre, valor] of [['Goles', j.goles], ['Asistencias', j.asistencias], ['Minutos', j.minutos]]) {
    const s = nodo('div', 'stat');
    s.append(nodo('span', '', nombre), nodo('strong', '', valor === '' ? '—' : Number(valor).toLocaleString('es-ES')));
    stats.append(s);
  }
  cont.append(stats);
  if (j.foto?.pagina_foto) {
    const c = nodo('div', 'credit');
    c.append(document.createTextNode('Foto (no necesariamente de 2017/18): ' + (j.foto.autor || 'autor no disponible') + ' · ' + (j.foto.licencia || 'licencia no disponible') + ' · '));
    const a = nodo('a', '', 'Wikimedia Commons');
    a.href = j.foto.pagina_foto;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    c.append(a);
    cont.append(c);
  }
}

// Estimación de densidad gaussiana con ancho de banda de Scott en dos dimensiones.
function dibujarDensidad(canvas, posiciones) {
  const ancho = 96, alto = 56, n = posiciones.length;
  if (!n) return;
  const mediaX = posiciones.reduce((s, p) => s + p[0], 0) / n;
  const mediaY = posiciones.reduce((s, p) => s + p[1], 0) / n;
  const factor = Math.pow(n, -1 / 6);
  const sx = Math.max(100 / ancho, Math.sqrt(posiciones.reduce((s, p) => s + (p[0] - mediaX) ** 2, 0) / n) * factor);
  const sy = Math.max(100 / alto, Math.sqrt(posiciones.reduce((s, p) => s + (p[1] - mediaY) ** 2, 0) / n) * factor);
  const densidad = new Float64Array(ancho * alto);
  for (const [x, y] of posiciones) {
    const x0 = Math.max(0, Math.floor((x - 3.5 * sx) * ancho / 100));
    const x1 = Math.min(ancho - 1, Math.ceil((x + 3.5 * sx) * ancho / 100));
    const y0 = Math.max(0, Math.floor((y - 3.5 * sy) * alto / 100));
    const y1 = Math.min(alto - 1, Math.ceil((y + 3.5 * sy) * alto / 100));
    for (let iy = y0; iy <= y1; iy++) {
      const dy = ((iy + .5) * 100 / alto - y) / sy;
      const wy = Math.exp(-.5 * dy * dy);
      for (let ix = x0; ix <= x1; ix++) {
        const dx = ((ix + .5) * 100 / ancho - x) / sx;
        densidad[iy * ancho + ix] += wy * Math.exp(-.5 * dx * dx);
      }
    }
  }
  const maximo = Math.max(...densidad);
  const auxiliar = document.createElement('canvas');
  auxiliar.width = ancho; auxiliar.height = alto;
  const ctx = auxiliar.getContext('2d');
  const imagen = ctx.createImageData(ancho, alto);
  for (let i = 0; i < densidad.length; i++) {
    const t = densidad[i] / maximo;
    const color = t < .33 ? [25, Math.round(100 + 155 * t / .33), 235] :
                  t < .66 ? [Math.round(245 * (t - .33) / .33), 235, Math.round(235 * (1 - (t - .33) / .33))] :
                            [245, Math.round(235 * (1 - (t - .66) / .34)), 20];
    imagen.data.set([...color, Math.round(220 * Math.sqrt(t))], i * 4);
  }
  ctx.putImageData(imagen, 0, 0);
  const salida = canvas.getContext('2d');
  salida.imageSmoothingEnabled = true;
  salida.drawImage(auxiliar, 0, 0, canvas.width, canvas.height);
}

function pintarMapa(datos, destino) {
  const cont = $(destino);
  cont.replaceChildren();
  const wrap = nodo('div', 'pitch-wrap');
  const canvas = nodo('canvas', 'heat');
  canvas.width = 760; canvas.height = 440;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', 'Mapa de calor de las posiciones de inicio de las acciones');
  dibujarDensidad(canvas, datos.posiciones);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 800 480');
  svg.setAttribute('class', 'pitch');
  svg.setAttribute('aria-hidden', 'true');
  svg.innerHTML = '<g fill="none" stroke="white" stroke-opacity=".85" stroke-width="2"><rect x="20" y="20" width="760" height="440"/><path d="M400 20v440 M20 150h120v180H20 M780 150H660v180h120"/><circle cx="400" cy="240" r="58"/></g>';
  wrap.append(canvas, svg);
  const legend = nodo('div', 'legend');
  legend.append(nodo('span', '', 'Menor densidad'), nodo('span', '', 'Mayor densidad'));
  cont.append(nodo('h2', '', 'Mapa de acciones'), wrap, nodo('div', 'legend-bar'), legend,
    nodo('div', 'credit', `${datos.total.toLocaleString('es-ES')} acciones situadas${datos.omitidos ? ` · ${datos.omitidos} sin posición válida` : ''} · Fuente: ${datos.fuente}. Escala relativa al máximo de este jugador.`));
}

function pintarResultados(resultados) {
  const cont = $('resultados');
  cont.replaceChildren();
  $('cuenta').textContent = resultados.length + ' jugadores';
  resultados.forEach((j, i) => {
    const fila = nodo('div', 'result');
    const boton = nodo('button', 'result-button');
    boton.type = 'button';
    boton.append(nodo('div', 'number', String(i + 1)), foto(j.foto, true));
    const info = nodo('div', 'result-info');
    info.append(nodo('strong', '', j.nombre), nodo('span', '', j.equipo || 'Equipo no disponible'));
    boton.append(info);
    const semejanza = nodo('div', 'similarity', j.semejanza.toLocaleString('es-ES', {maximumFractionDigits: 2}) + ' %');
    semejanza.append(nodo('small', '', 'SEMEJANZA'));
    boton.append(semejanza);
    boton.addEventListener('click', () => mostrarComparacion(j.id, fila));
    fila.append(boton);
    if (j.foto?.pagina_foto) {
      const a = nodo('a', 'result-credit', 'Foto: ' + (j.foto.autor || 'autor no disponible') + ' · ' + (j.foto.licencia || 'licencia no disponible'));
      a.href = j.foto.pagina_foto; a.target = '_blank'; a.rel = 'noopener noreferrer';
      fila.append(a);
    }
    cont.append(fila);
  });
}

async function mostrarComparacion(id, fila) {
  const actual = ++versionComparacion;
  document.querySelectorAll('.result').forEach(elemento => elemento.classList.remove('selected'));
  fila.classList.add('selected');
  $('comparacion').hidden = false;
  $('estado-comparacion').textContent = 'Cargando ficha y mapa…';
  $('ficha-comparacion').replaceChildren();
  $('mapa-comparacion').replaceChildren();
  try {
    const r = await fetch(`/api/ficha?id=${encodeURIComponent(id)}`);
    const datos = await r.json();
    if (!r.ok) throw Error(datos.error || 'No se pudo cargar el jugador.');
    if (actual !== versionComparacion) return;
    $('estado-comparacion').textContent = '';
    mostrarFicha(datos.jugador, 'ficha-comparacion');
    pintarMapa(datos.mapa, 'mapa-comparacion');
    $('comparacion').scrollIntoView({behavior: 'smooth', block: 'start'});
  } catch (e) {
    if (actual === versionComparacion) $('estado-comparacion').textContent = e.message;
  }
}

function limpiarComparacion() {
  versionComparacion++;
  $('comparacion').hidden = true;
  $('ficha-comparacion').replaceChildren();
  $('mapa-comparacion').replaceChildren();
}

function opciones() {
  const anterior = $('jugador').value;
  const posicion = $('posicion').value;
  const filtro = $('buscar').value.toLocaleLowerCase('es');
  const lista = jugadores.filter(j => j.position === posicion && j.playerName.toLocaleLowerCase('es').includes(filtro));
  $('jugador').replaceChildren(new Option('Elige un futbolista', ''));
  for (const j of lista) $('jugador').add(new Option(j.playerName, j.playerId));
  if (lista.some(j => j.playerId === anterior)) $('jugador').value = anterior;
  else {
    version++; limpiarComparacion();
    $('contenido').hidden = true;
    $('mensaje').hidden = false;
    $('mensaje').textContent = 'Selecciona un futbolista para ver su perfil.';
  }
}

async function actualizar() {
  const id = $('jugador').value;
  if (!id) return;
  const actual = ++version;
  limpiarComparacion();
  $('mensaje').hidden = false;
  $('mensaje').textContent = 'Cargando perfil y acciones…';
  $('contenido').hidden = true;
  try {
    const r = await fetch(`/api/jugador?id=${encodeURIComponent(id)}&limite=${$('limite').value}`);
    const datos = await r.json();
    if (!r.ok) throw Error(datos.error || 'No se pudo cargar el jugador.');
    if (actual !== version) return;
    mostrarFicha(datos.jugador, 'ficha');
    pintarMapa(datos.mapa, 'mapa');
    pintarResultados(datos.resultados);
    $('mensaje').hidden = true;
    $('contenido').hidden = false;
  } catch (e) {
    if (actual === version) { $('mensaje').textContent = e.message; $('mensaje').className = 'empty error'; }
  }
}

$('posicion').addEventListener('change', () => {
  $('buscar').value = '';
  $('buscar').disabled = !$('posicion').value;
  $('jugador').disabled = !$('posicion').value;
  opciones();
});
$('buscar').addEventListener('input', opciones);
$('jugador').addEventListener('change', () => {
  version++;
  if ($('jugador').value) actualizar();
  else { limpiarComparacion(); $('contenido').hidden = true; $('mensaje').hidden = false; $('mensaje').textContent = 'Selecciona un futbolista para ver su perfil.'; }
});
$('limite').addEventListener('change', actualizar);
fetch('/api/jugadores').then(r => r.json()).then(datos => {
  jugadores = datos.sort((a, b) => a.playerName.localeCompare(b.playerName, 'es'));
  for (const [valor, nombre] of Object.entries(nombresPosicion)) $('posicion').add(new Option(nombre, valor));
}).catch(() => $('mensaje').textContent = 'No se pudieron cargar los jugadores.');

</script></body></html>'''


def crear_servidor(jugadores, ruta_eventos, puerto):
    class Gestor(BaseHTTPRequestHandler):
        def responder(self, estado, contenido, tipo):
            datos = contenido.encode("utf-8")
            self.send_response(estado)
            self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def json(self, estado, contenido):
            self.responder(estado, json.dumps(contenido, ensure_ascii=False), "application/json")

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/":
                self.responder(200, PAGINA, "text/html")
            elif url.path == "/api/jugadores":
                self.json(200, [{k: p[k] for k in ("playerId", "playerName", "position")} for p in jugadores.values()])
            elif url.path in {"/api/jugador", "/api/ficha"}:
                params = parse_qs(url.query)
                identificador = params.get("id", [""])[0]
                limite = params.get("limite", [""])[0]
                if identificador not in jugadores or (url.path == "/api/jugador" and limite not in {"5", "10", "15"}):
                    self.json(400, {"error": "Selecciona un jugador y 5, 10 o 15 resultados."})
                    return
                jugador = {k: v for k, v in jugadores[identificador].items() if k not in COLUMNAS_VECTOR and k != "vector"}
                mapa = obtener_posiciones(str(ruta_eventos), identificador)
                respuesta = {"jugador": jugador, "mapa": mapa}
                if url.path == "/api/jugador":
                    respuesta["resultados"] = comparar(jugadores, identificador, int(limite))
                self.json(200, respuesta)
            else:
                self.json(404, {"error": "Página no encontrada."})

    return ThreadingHTTPServer(("127.0.0.1", puerto), Gestor)


if __name__ == "__main__":
    analizador = argparse.ArgumentParser(description=__doc__)
    analizador.add_argument("--puerto", type=int, default=8000)
    opciones = analizador.parse_args()
    if not ARCHIVO_EVENTOS.is_file():
        analizador.error(f"No se encuentra el archivo de eventos: {ARCHIVO_EVENTOS}")
    with ARCHIVO_EVENTOS.open(encoding="utf-8-sig", newline="") as archivo:
        if not {"playerId", "pos_inicio"}.issubset(csv.DictReader(archivo).fieldnames or []):
            analizador.error("El CSV debe contener las columnas playerId y pos_inicio.")
    servidor = crear_servidor(cargar_jugadores(), ARCHIVO_EVENTOS, opciones.puerto)
    print(f"Abre http://127.0.0.1:{opciones.puerto} en el navegador.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
