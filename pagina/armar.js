// Arma un paquete de recursos en español con los mods del jugador y lo que tradujo la comunidad.
// Todo pasa en el navegador: los .jar no se suben a ningún lado. No usa nada de la pantalla (se prueba con Node).
import { abrir, leer, escribir } from "./zip.js";

export const VARIANTES = ["es_ar", "es_mx", "es_es", "es_cl", "es_uy", "es_ve", "es_ec"];

/** Versiones de Minecraft y qué pide pack.mcmeta en cada una. desde/hasta: para adivinarla por el nombre de los jars. */
const exacto = n => ({ pack_format: n });
const rango = n => ({ pack_format: n, supported_formats: { min_inclusive: 18, max_inclusive: 64 } });
export const VERSIONES = [
  ["1.21.9 o más nueva (26.x también)", [1, 21, 9], { min_format: 65, max_format: 9999 }],
  ["1.21.2 a 1.21.8", [1, 21, 2], rango(64)],
  ["1.21 y 1.21.1", [1, 21, 0], rango(34)],
  ["1.20.2 a 1.20.6", [1, 20, 2], rango(32)],
  ["1.20 y 1.20.1", [1, 20, 0], exacto(15)],
  ["1.19.3 y 1.19.4", [1, 19, 3], exacto(13)],
  ["1.19 a 1.19.2", [1, 19, 0], exacto(9)],
  ["1.18", [1, 18, 0], exacto(8)],
  ["1.17", [1, 17, 0], exacto(7)],
  ["1.16", [1, 16, 0], exacto(6)],
  ["1.15", [1, 15, 0], exacto(5)],
  ["1.13 y 1.14", [1, 13, 0], exacto(4)],
  ["1.11 y 1.12", [1, 11, 0], exacto(3)],
  ["1.9 y 1.10", [1, 9, 0], exacto(2)],
  ["1.7 y 1.8", [1, 7, 0], exacto(1)],
];
const menor = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];

/** Índice en VERSIONES más repetido en los nombres de los jars ("create-1.20.1-0.5.jar"), o -1. */
export function adivinarVersion(nombres) {
  const votos = new Map();
  for (const n of nombres) {
    const m = n.match(/(?:^|[^\d.])(?:mc)?(1\.(?:[7-9]|1\d|2[01])(?:\.\d{1,2})?|2[6-9]\.\d)(?![\d])/);
    if (!m) continue;
    const v = [...m[1].split(".").map(Number), 0].slice(0, 3), i = VERSIONES.findIndex(x => menor(v, x[1]) >= 0);
    if (i >= 0) votos.set(i, (votos.get(i) || 0) + 1);
  }
  return [...votos].sort((a, b) => b[1] - a[1])[0]?.[0] ?? -1;
}

// ---------- Leer los idiomas de un mod ----------

/** Un en_us.json → Map. Minecraft acepta JSON mal escrito (comentarios, saltos de línea); acá, si falla, se sacan los pares. */
export function parsearJson(texto) {
  texto = texto.replace(/^\ufeff/, "");
  try {
    const o = JSON.parse(texto);
    return new Map(Object.entries(o).filter(([, v]) => typeof v === "string"));
  } catch {
    const pares = new Map();
    for (const [, k, v] of texto.matchAll(/"((?:[^"\\\n]|\\.)+)"\s*:\s*"((?:[^"\\]|\\.)*)"/g)) {
      try {
        pares.set(JSON.parse(`"${k}"`), JSON.parse(`"${v.replace(/[\x00-\x1f]/g, c => c === "\n" ? "\\n" : c === "\t" ? "\\t" : "")}"`));
      } catch { /* ese par no se entiende: queda en inglés */ }
    }
    return pares;
  }
}

/** El formato viejo (hasta 1.12): clave=texto por renglón. */
export function parsearLang(texto) {
  const pares = new Map();
  for (const l of texto.replace(/^\ufeff/, "").split(/\r?\n/)) {
    const i = l.indexOf("=");
    if (i > 0 && l[0] !== "#") pares.set(l.slice(0, i), l.slice(i + 1));
  }
  return pares;
}

const IDIOMA = /^assets\/([a-z0-9_.-]+)\/lang\/(en_us|es_[a-z]{2})\.(json|lang)$/i;

/** Suma a mods (Map ns → {viejo, idiomas: Map idioma → Map clave → texto}) los idiomas de un jar y de los jars que trae adentro. */
export async function leerJar(blob, mods, nivel = 0) {
  for (const [ruta, e] of await abrir(blob)) {
    if (/\.jar$/i.test(ruta) && nivel < 2) {
      try { await leerJar(await leer(e, 256 * 1024 * 1024), mods, nivel + 1); } catch { /* un jar interno roto no frena al mod */ }
      continue;
    }
    const m = ruta.match(IDIOMA);
    if (!m) continue;
    const ns = m[1].toLowerCase(), idioma = m[2].toLowerCase(), viejo = m[3].toLowerCase() === "lang";
    let textos;
    try { textos = await (await leer(e)).text(); } catch { continue; }
    if (!mods.has(ns)) mods.set(ns, { viejo, mayusculas: false, idiomas: new Map() });
    const mod = mods.get(ns);
    if (mod.viejo && !viejo) { mod.viejo = false; mod.idiomas.clear(); } // trae los dos formatos: vale el nuevo
    if (!mod.viejo && viejo) continue;
    if (viejo && m[2] !== idioma) mod.mayusculas = true; // hasta 1.10: en_US.lang
    const destino = mod.idiomas.get(idioma) || new Map();
    for (const [k, v] of viejo ? parsearLang(textos) : parsearJson(textos)) if (!destino.has(k)) destino.set(k, v);
    mod.idiomas.set(idioma, destino);
  }
}

// ---------- Traducir ----------

/** Como el mod: de otro país solo se usan textos cortos, que no cambian con el voseo. */
const corto = t => { const s = t.trim(); return s.length <= 40 && !s.includes("\n") && !s.endsWith("."); };
const traducible = t => /\p{L}{2}/u.test(t);

/**
 * bajar(variante, ns) → {revisadas, ia} de la comunidad, o null. Devuelve {resumen, archivos}: cuánto queda en español de cada mod
 * y los archivos del paquete, uno por cada español: así anda con el que tenga puesto el jugador. Orden: lo que trae el mod en tu español, en otro español, la comunidad, la comunidad de otro país.
 */
export async function traducir(mods, variante, bajar) {
  const otras = VARIANTES.filter(v => v !== variante), resumen = [], archivos = [], usados = [];
  const uno = async ([ns, mod]) => {
    const en = mod.idiomas.get("en_us");
    if (!en) return;
    const com = await Promise.all([variante, ...otras].map(v => bajar(v, ns)));
    const tabla = c => c && new Map([...Object.entries(c.ia || {}), ...Object.entries(c.revisadas || {})]);
    const [mia, ...ajenas] = com.map(tabla);
    const salida = new Map();
    let total = 0, propio = 0, comunidad = 0;
    for (const [clave, ingles] of en) {
      if (!traducible(ingles)) continue;
      total++;
      const oficial = mod.idiomas.get(variante)?.get(clave);
      if (oficial && oficial !== ingles) { salida.set(clave, oficial); propio++; continue; }
      const deOtro = otras.map(v => mod.idiomas.get(v)?.get(clave)).find(t => t && t !== ingles);
      if (deOtro) { salida.set(clave, deOtro); propio++; continue; }
      const t = mia?.get(ingles) ?? (corto(ingles) ? ajenas.map(a => a?.get(ingles)).find(Boolean) : undefined);
      if (t) { salida.set(clave, t); comunidad++; }
    }
    if (!total) return;
    resumen.push({ ns, total, propio, comunidad });
    if (comunidad) usados.push(ns);
    for (const v of VARIANTES) {
      // Lo que el mod ya trae en ese español no se pisa.
      const suyo = mod.idiomas.get(v), van = [...salida].filter(([k]) => !suyo?.has(k) || suyo.get(k) === en.get(k));
      if (!van.length) continue;
      const idioma = mod.mayusculas ? v.slice(0, 3) + v.slice(3).toUpperCase() : v;
      archivos.push([`assets/${ns}/lang/${idioma}.${mod.viejo ? "lang" : "json"}`, mod.viejo
        ? van.map(([k, t]) => `${k}=${t.replace(/\r?\n/g, "\\n")}`).join("\n") + "\n"
        : JSON.stringify(Object.fromEntries(van))]);
    }
  };
  // De a 6, como el mod.
  const cola = [...mods];
  await Promise.all(Array.from({ length: 6 }, async () => { while (cola.length) await uno(cola.shift()); }));
  archivos.sort((a, b) => a[0] < b[0] ? -1 : 1);
  return { resumen, archivos, usados: usados.sort() };
}

/** El .zip listo para resourcepacks/. version: índice en VERSIONES. */
export function empaquetar(archivos, version, pais, creditos, icono) {
  const meta = { pack: { description: `Mods en español (${pais}) · comunidad de Traductor ES`, ...VERSIONES[version][2] } };
  return escribir([["pack.mcmeta", JSON.stringify(meta, null, 2)], ...(icono ? [["pack.png", icono]] : []), ["CREDITOS.txt", creditos], ...archivos]);
}
