import { $, PAIS, cargarDatos, crear, lindo, linkPedir, nombreMod, num, plural } from "./comun.js";

const LIBRO = { patchouli: "Patchouli", mantle: "Tinkers’", guideme: "GuideME", citadel: "Citadel", manual: "Immersive Engineering" };
const INICIO = 12, PASO = 60;
let datos, mods, persona = "", visibles = INICIO;

const sinTildes = s => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
const compacto = s => sinTildes(s).replace(/[^a-z0-9]/g, "");

/** "ad_astra" → «Ad Astra»; "@patchouli__ae2__guide" → «Applied Energistics 2: libro Guide». */
function nombre(id) {
  if (id[0] !== "@") return nombreMod(id);
  const [tipo, mod, ...libro] = id.slice(1).split("__");
  return `${mod ? nombreMod(mod) : lindo(tipo)}: ${libro.length ? lindo(libro.join(" ")) : "libro"} (guía de ${LIBRO[tipo] || lindo(tipo)})`;
}
function nombreMes(m) {
  const [a, n] = m.split("-").map(Number);
  return new Date(a, n - 1, 1).toLocaleDateString("es-AR", { month: "long", year: "numeric" });
}

function pintarRanking() {
  const periodo = $("periodo").value;
  const filas = periodo ? datos.meses[periodo] || [] : datos.historico;
  const ol = $("tabla");
  ol.replaceChildren();
  if (!filas.length) {
    const li = crear("li", "vacio");
    li.append(crear("b", "", "El primer puesto está libre"), "Todavía nadie sumó mods este mes.");
    ol.append(li);
  }
  filas.forEach((f, i) => {
    const li = crear("li"), b = crear("button", "persona");
    b.type = "button";
    b.setAttribute("aria-pressed", String(f.u === persona));
    const img = crear("img");
    img.src = `https://github.com/${encodeURIComponent(f.u)}.png?size=96`;
    img.alt = "";
    img.loading = "lazy";
    img.addEventListener("error", () => { img.src = "icono.svg"; }, { once: true });
    const quien = crear("span", "quien");
    quien.append(crear("span", "nombre", f.u), crear("span", "detalle",
      `${plural(f.distintos, "mod", "mods")} · ${plural(f.textos, "texto", "textos")} · ${(datos.variantes[f.u] || []).map(v => PAIS[v] || v).join(", ")}`));
    const cantidad = crear("span", "cantidad");
    cantidad.append(crear("b", "", num(f.mods)), f.mods === 1 ? " traducción" : " traducciones");
    const xp = crear("span", "xp"), barra = crear("i");
    barra.style.width = `${Math.max(1, f.mods / Math.max(1, filas[0].mods) * 100)}%`;
    xp.append(barra);
    b.append(crear("span", "puesto", i + 1), img, quien, cantidad, xp);
    b.addEventListener("click", () => {
      elegir(f.u === persona ? "" : f.u);
      history.pushState(null, "", direccion());
      if (persona) $("mods").scrollIntoView();
    });
    li.append(b);
    ol.append(li);
  });
}

/** La dirección de lo que se ve: con una persona elegida se puede compartir y abre en su puesto. */
function direccion() {
  const q = new URLSearchParams();
  if (persona) {
    q.set("persona", persona);
    if ($("periodo").value) q.set("mes", $("periodo").value);
  }
  return `${location.pathname}${persona ? `?${q}` : ""}#ranking`;
}
/** Pone el período y la persona que dice la dirección; sin persona, el mes actual si ya hay alguien. */
function leerDireccion() {
  const q = new URLSearchParams(location.search), pedida = (q.get("persona") || "").toLowerCase();
  const fila = datos.historico.find(f => f.u.toLowerCase() === pedida), actual = mesActual();
  const mes = fila ? q.get("mes") || "" : datos.meses[actual]?.length ? actual : "";
  persona = fila ? fila.u : "";
  $("periodo").value = datos.meses[mes] ? mes : "";
}
function mesActual() {
  const hoy = new Date();
  return `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}`;
}

function elegir(u) {
  persona = u;
  visibles = INICIO;
  for (const b of document.querySelectorAll(".persona")) b.setAttribute("aria-pressed", String(b.querySelector(".nombre").textContent === u));
  pintarMods();
}

function pintarMods() {
  const texto = $("buscar").value.trim(), q = compacto(texto), v = $("variante").value, mes = $("periodo").value;
  const hallados = [];
  for (const m of mods) {
    if (q && !m.busca.includes(q)) continue;
    const vs = m.variantes.filter(x => (!v || x.v === v) && (!persona || (mes ? x.porMes[mes] || [] : x.cuentan).includes(persona)));
    if (vs.length) hallados.push({ m, vs });
  }
  // Primero lo que empieza igual que lo buscado: «create» antes que «createaddition».
  if (q) {
    const parecido = m => m.exacto.includes(q) ? 2 : m.exacto.some(x => x.startsWith(q)) ? 1 : 0;
    hallados.sort((a, b) => parecido(b.m) - parecido(a.m));
  }
  const ul = $("lista");
  ul.replaceChildren();
  for (const { m, vs } of hallados.slice(0, visibles)) {
    const li = crear("li", "mod"), izq = crear("div"), der = crear("ul", "variantes");
    izq.append(crear("span", "nombre", m.nombre));
    if (m.id[0] !== "@") izq.append(crear("code", "", m.id));
    for (const x of vs) {
      const r = crear("li");
      r.append(crear("span", "", PAIS[x.v] || x.v), crear("span", "", plural(x.n, "texto", "textos")), crear("span", "", x.quien ? `lo trajo ${x.quien}` : ""));
      der.append(r);
    }
    li.append(izq, der);
    ul.append(li);
  }
  if (!hallados.length) {
    const li = crear("li", "vacio");
    li.append(crear("b", "", texto && !persona && !v ? `No encontramos «${texto}»` : "No hay mods con esos filtros"),
      texto && !persona && !v ? "Probá con menos palabras o con el nombre del archivo del mod, que a veces es otro. Si no está, pedilo, o traducilo y compartilo: queda a tu nombre." : "Probá con otro país o sacá el filtro de la persona.");
    if (texto && !persona) {
      const a = crear("a", "boton", `Pedir «${texto}»`);
      a.href = linkPedir(texto, v);
      li.append(a);
    }
    ul.append(li);
  }
  $("cuantos").textContent = `${plural(hallados.length, "mod o libro", "mods y libros")}${persona ? ` de ${persona}${mes ? ` en ${nombreMes(mes)}` : ""}` : ""}`;
  $("quitar").hidden = !persona;
  $("copiar").hidden = !persona;
  $("copiar").textContent = "Copiar link";
  const faltan = hallados.length - visibles;
  $("mas").hidden = faltan <= 0;
  $("mas").textContent = `Mostrar ${Math.min(PASO, faltan)} más`;
}

function preparar(d) {
  datos = d;
  const porMod = new Map();
  for (const [id, v, n, quien, , cuentan, porMes] of d.archivos) {
    if (!porMod.has(id)) porMod.set(id, { id, nombre: nombre(id), busca: compacto(id) + " " + compacto(nombre(id)), exacto: [compacto(id), compacto(nombre(id))], variantes: [] });
    porMod.get(id).variantes.push({ v, n, quien, cuentan, porMes });
  }
  mods = [...porMod.values()].sort((a, b) => (a.id[0] === "@") - (b.id[0] === "@") || a.nombre.localeCompare(b.nombre, "es"));
  const libros = mods.filter(m => m.id[0] === "@").length, r = $("resumen");
  r.replaceChildren(crear("b", "", `${num(mods.length - libros)} mods y ${num(libros)} libros`), " ya están traducidos: ",
    crear("b", "", plural(d.total, "texto", "textos")), ` que compartieron ${plural(d.historico.length, "persona", "personas")}. El mod los baja solo: lo que está acá no hay que volver a traducirlo.`);

  $("periodo").append(new Option("desde el comienzo", ""));
  for (const m of new Set([mesActual(), ...Object.keys(d.meses)])) $("periodo").append(new Option(nombreMes(m), m));
  const usadas = [...new Set(d.archivos.map(a => a[1]))].sort((a, b) => (PAIS[a] || a).localeCompare(PAIS[b] || b, "es"));
  for (const v of usadas) $("variante").append(new Option(PAIS[v] || v, v));

  const deNuevo = () => { visibles = INICIO; pintarMods(); };
  $("periodo").addEventListener("change", () => {
    visibles = INICIO;
    pintarRanking();
    pintarMods();
    if (persona) history.replaceState(null, "", direccion());
  });
  $("buscar").addEventListener("input", deNuevo);
  $("variante").addEventListener("change", deNuevo);
  $("quitar").addEventListener("click", () => {
    elegir("");
    history.pushState(null, "", direccion());
    $("buscar").focus();
  });
  $("copiar").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(new URL(direccion(), location.href).href);
      $("copiar").textContent = "¡Copiado!";
    } catch {
      $("copiar").textContent = "Copialo de la barra de direcciones";
    }
  });
  addEventListener("popstate", () => {
    const mes = $("periodo").value, antes = persona + mes;
    leerDireccion();
    if (!persona) $("periodo").value = mes; // ir a otra sección no cambia el mes elegido
    if (persona + $("periodo").value === antes) return;
    visibles = INICIO;
    pintarRanking();
    pintarMods();
  });
  $("mas").addEventListener("click", () => {
    const desde = visibles;
    visibles += PASO;
    pintarMods();
    const primero = $("lista").children[desde];
    if (primero) { primero.tabIndex = -1; primero.focus({ preventScroll: true }); }
  });
  leerDireccion();
  pintarRanking();
  pintarMods();
  // Las listas recién llenas corren lo de abajo: se vuelve a la sección del link, salvo que ya se haya movido.
  if (/^#[a-z]+$/.test(location.hash) && !tocada) $(location.hash.slice(1))?.scrollIntoView({ behavior: "instant" });
}
let tocada = false;
for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) addEventListener(e, () => { tocada = true; }, { once: true, passive: true });

async function pintarPedidos() {
  const ul = $("lista-pedidos"), aviso = (titulo, texto) => {
    const li = crear("li", "vacio");
    li.append(crear("b", "", titulo), texto);
    ul.replaceChildren(li);
  };
  let pedidos;
  try {
    const r = await fetch("https://api.github.com/repos/luchomart/traductor-es-traducciones/issues?labels=pedido&state=open&sort=reactions-%2B1&direction=desc&per_page=15");
    if (!r.ok) throw new Error(r.status);
    pedidos = (await r.json()).filter(p => !p.pull_request);
  } catch (e) {
    console.warn(e);
    return aviso("No se pudo cargar la lista", "GitHub no contestó. Probá en un rato.");
  }
  if (!pedidos.length) return aviso("No hay pedidos abiertos", "Si te falta un mod, pedilo y aparece acá para que otros lo voten.");
  ul.replaceChildren(...pedidos.map(p => {
    const li = crear("li", "pedido"), datos = crear("div"), a = crear("a", "boton", "Votar"), votos = p.reactions?.["+1"] || 0;
    const mod = p.title.replace(/^pedido:\s*/i, "").slice(0, 80) || `Pedido ${p.number}`;
    const pais = p.body?.match(/### Español de\s+(\S+)/)?.[1], version = p.body?.match(/### Versión de Minecraft\s+(.+)/)?.[1];
    datos.append(crear("span", "nombre", mod), crear("span", "detalle",
      [Object.values(PAIS).includes(pais) && pais, version && !version.startsWith("_No") && version.slice(0, 40)].filter(Boolean).join(" · ")));
    const cantidad = crear("span", "cantidad");
    cantidad.append(crear("b", "", num(votos)), votos === 1 ? " voto" : " votos");
    a.href = `https://github.com/luchomart/traductor-es-traducciones/issues/${Number(p.number)}`;
    a.setAttribute("aria-label", `Votar ${mod}`);
    li.append(cantidad, datos, a);
    return li;
  }));
}

pintarPedidos();
cargarDatos().then(preparar).catch(e => {
  console.error(e);
  $("resumen").textContent = "No se pudieron cargar las traducciones. Recargá la página en un rato.";
});
