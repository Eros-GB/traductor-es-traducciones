import { VARIANTES, VERSIONES, adivinarVersion, empaquetar, leerJar, traducir } from "./armar.js";
import { $, PAIS, cargarDatos, crear, lindo, linkPedir, num, plural } from "./comun.js";

const REPO = "https://raw.githubusercontent.com/luchomart/traductor-es-traducciones/main/";
const PASO = 40;
// Cómo se llama cada idioma en el menú de Minecraft.
const EN_EL_JUEGO = { es_ar: "Español (Argentina)", es_mx: "Español (México)", es_es: "Español (España)", es_cl: "Español (Chile)", es_uy: "Español (Uruguay)", es_ve: "Español (Venezuela)", es_ec: "Español (Ecuador)" };
let mods = new Map(), armado = null, pasada = 0, todas = false, rotos = [];

// ---------- Lo que tradujo la comunidad ----------

let indice; // promesa de Map "es_ar/ae2" → quién lo trajo
const bajados = new Map(), fallidos = new Set();
function pedirIndice() {
  return indice ??= cargarDatos().then(d => new Map(d.archivos.map(([id, v, , quien]) => [`${v}/${id}`, quien])))
    .catch(e => { indice = undefined; throw e; });
}
async function bajar(variante, ns) {
  const ruta = `${variante}/${ns}`;
  if (!(await pedirIndice()).has(ruta)) return null;
  if (!bajados.has(ruta)) {
    bajados.set(ruta, fetch(`${REPO}${ruta}.json`).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .catch(() => { bajados.delete(ruta); fallidos.add(ruta); return null; }));
  }
  return bajados.get(ruta);
}

// ---------- Elegir los mods ----------

async function usar(archivos) {
  const jars = archivos.filter(f => /\.(jar|zip)$/i.test(f.name));
  if (!jars.length) {
    $("estado").textContent = "Ahí no hay ningún archivo .jar. Elegí la carpeta «mods» de tu instancia.";
    return;
  }
  const esta = ++pasada;
  mods = new Map();
  rotos = [];
  $("resultado").hidden = true;
  for (const [i, f] of jars.entries()) {
    if (i % 5 === 0) $("estado").textContent = `Leyendo tus mods: ${i} de ${jars.length}…`;
    try { await leerJar(f, mods); } catch { rotos.push(f.name); }
    if (esta !== pasada) return; // eligió otra carpeta mientras tanto
  }
  const v = adivinarVersion(jars.map(f => f.name));
  if (v >= 0) $("version").value = v;
  await armar(`${plural(jars.length, "archivo leído", "archivos leídos")}.`);
}

/** Los archivos que se soltaron, entrando en las carpetas. */
async function soltados(items) {
  const salida = [], entrar = async e => {
    if (e.isFile) salida.push(await new Promise((ok, mal) => e.file(ok, mal)));
    else if (e.isDirectory) {
      const lector = e.createReader();
      for (;;) { // devuelve de a 100
        const tanda = await new Promise((ok, mal) => lector.readEntries(ok, mal));
        if (!tanda.length) break;
        for (const x of tanda) if (x.isFile || e.name !== "mods") await entrar(x);
      }
    }
  };
  for (const e of [...items].map(i => i.webkitGetAsEntry?.()).filter(Boolean)) await entrar(e);
  return salida;
}

// ---------- Armar ----------

async function armar(antes = "") {
  const esta = ++pasada, pais = $("pais").value;
  armado = null;
  $("bajar").disabled = true;
  $("estado").textContent = `${antes} Buscando lo que tradujo la comunidad…`.trim();
  fallidos.clear();
  let r;
  try {
    await pedirIndice();
    r = await traducir(mods, pais, bajar);
  } catch (e) {
    console.error(e);
    if (esta === pasada) $("estado").textContent = "No se pudo bajar la lista de traducciones. Fijate la conexión y volvé a elegir tus mods.";
    return;
  }
  if (esta !== pasada) return;
  $("estado").textContent = antes;
  if (!r.resumen.length) {
    $("estado").textContent = "Esos archivos no tienen textos para traducir. ¿Elegiste la carpeta «mods»?";
    return;
  }
  armado = { ...r, pais, indice: await pedirIndice() };
  pintar();
}

const pct = x => Math.floor((x.propio + x.comunidad) / x.total * 100);

function pintar() {
  const { resumen, archivos, pais, indice } = armado;
  const t = resumen.reduce((s, x) => ({ total: s.total + x.total, propio: s.propio + x.propio, comunidad: s.comunidad + x.comunidad }), { total: 0, propio: 0, comunidad: 0 });
  $("pct").textContent = `${pct(t)} %`;
  $("frase").textContent = `en español: ${num(t.propio + t.comunidad)} de ${num(t.total)} textos, ${num(t.comunidad)} gracias a la comunidad`;
  $("barra").style.width = `${pct(t)}%`;
  $("bajar").disabled = !archivos.length;
  $("bajar").textContent = "Bajar el paquete";
  $("idioma").textContent = EN_EL_JUEGO[pais];
  const avisos = [];
  if (!archivos.length) avisos.push("No hay nada para bajar: lo que está en español ya lo traen tus mods.");
  if (fallidos.size) avisos.push(`No se pudieron bajar ${plural(fallidos.size, "traducción", "traducciones")}: volvé a elegir tus mods en un rato para completarlas.`);
  if (rotos.length) avisos.push(`No se ${rotos.length === 1 ? "pudo" : "pudieron"} leer: ${rotos.slice(0, 5).join(", ")}${rotos.length > 5 ? "…" : ""}.`);
  $("aviso").textContent = avisos.join(" ");

  // Primero lo que más falta, que es lo que el jugador va a ver en inglés.
  const orden = [...resumen].sort((a, b) => (b.total - b.propio - b.comunidad) - (a.total - a.propio - a.comunidad) || a.ns.localeCompare(b.ns));
  $("filas").replaceChildren(...orden.slice(0, todas ? orden.length : PASO).map(x => {
    const li = crear("li", "fila"), xp = crear("div", "xp"), barra = crear("i"), faltan = x.total - x.propio - x.comunidad;
    barra.style.width = `${pct(x)}%`;
    xp.append(barra);
    li.append(crear("b", "nombre", lindo(x.ns)), crear("span", "", `${pct(x)} %`), xp,
      crear("span", "detalle", faltan ? `${faltan === 1 ? "queda" : "quedan"} ${plural(faltan, "texto", "textos")} en inglés` : "completo"));
    if (!indice.has(`${pais}/${x.ns}`) && faltan >= 10) { // nadie lo trajo en este español: se puede pedir
      const a = crear("a", "pedir", "Pedirlo");
      a.href = linkPedir(x.ns, pais);
      a.target = "_blank";
      a.rel = "noopener";
      a.setAttribute("aria-label", `Pedir la traducción de ${lindo(x.ns)}`);
      li.append(a);
    }
    return li;
  }));
  $("mas").hidden = todas || orden.length <= PASO;
  $("mas").textContent = `Mostrar los ${num(orden.length)} mods`;
  $("resultado").hidden = false;
}

async function creditos({ pais, usados }) {
  const i = await pedirIndice(), gente = new Set();
  for (const ns of usados) for (const v of VARIANTES) if (i.get(`${v}/${ns}`)) gente.add(i.get(`${v}/${ns}`));
  return `Mods de Minecraft en español (${PAIS[pais]})
Traducciones de la comunidad de Traductor ES: https://luchomart.github.io/traductor-es-traducciones/
Licencia: CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/deed.es)
Los textos originales son de los autores de cada mod.

Compartieron traducciones de estos mods:
${[...gente].sort((a, b) => a.localeCompare(b)).map(x => `- ${x}`).join("\n")}
`;
}

$("bajar").addEventListener("click", async () => {
  const este = armado, version = Number($("version").value);
  if (!este) return;
  $("bajar").disabled = true;
  $("bajar").textContent = "Armando el paquete…";
  try {
    const icono = await fetch("pack.png").then(r => r.ok ? r.arrayBuffer() : null).catch(() => null);
    const zip = await empaquetar(este.archivos, version, PAIS[este.pais], await creditos(este), icono && new Uint8Array(icono));
    const a = crear("a");
    a.href = URL.createObjectURL(zip);
    a.download = `Mods en español (${PAIS[este.pais]}).zip`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
    $("bajar").textContent = "Bajarlo de nuevo";
  } catch (e) {
    console.error(e);
    $("bajar").textContent = "No se pudo armar. Probar de nuevo";
  }
  $("bajar").disabled = armado !== este && !armado;
});

// ---------- Arranque ----------

for (const v of VARIANTES) $("pais").append(new Option(PAIS[v], v));
for (const [i, [nombre]] of VERSIONES.entries()) $("version").append(new Option(nombre, i));
// El país del navegador; si no es de ninguno de estos (Colombia, Perú…), México es el más parecido.
const region = `es_${(navigator.languages.find(l => /^es-[a-z]{2}$/i.test(l)) || "es-MX").slice(3).toLowerCase()}`;
$("pais").value = VARIANTES.includes(region) ? region : "es_mx";
$("idioma").textContent = EN_EL_JUEGO[$("pais").value];

$("b-carpeta").addEventListener("click", () => $("carpeta").click());
$("b-jars").addEventListener("click", () => $("jars").click());
for (const id of ["carpeta", "jars"]) $(id).addEventListener("change", e => { const f = [...e.target.files]; e.target.value = ""; if (f.length) usar(f); });
$("pais").addEventListener("change", () => armar());
$("mas").addEventListener("click", () => { todas = true; pintar(); });

const zona = $("soltar");
// En toda la ventana: si se suelta al lado, el navegador no se va a abrir el archivo.
addEventListener("dragover", e => { e.preventDefault(); zona.classList.add("encima"); });
addEventListener("dragleave", e => { if (!e.relatedTarget) zona.classList.remove("encima"); });
addEventListener("drop", async e => {
  e.preventDefault();
  zona.classList.remove("encima");
  const sueltos = [...e.dataTransfer.files];
  const dentro = await soltados(e.dataTransfer.items).catch(() => []);
  usar(dentro.length ? dentro : sueltos);
});
if (typeof DecompressionStream === "undefined") $("estado").textContent = "Tu navegador es viejo para esto. Actualizalo, o probá con Chrome, Edge o Firefox.";
pedirIndice().catch(() => {});
