// Lo que comparten las dos páginas. Todo lo que viene de datos.json o de un mod se pone con textContent, nunca como HTML.
export const $ = id => document.getElementById(id);
export const num = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
export const plural = (n, uno, varios) => `${num(n)} ${n === 1 ? uno : varios}`;
export const PAIS = { es_ar: "Argentina", es_mx: "México", es_es: "España", es_cl: "Chile", es_uy: "Uruguay", es_ve: "Venezuela", es_ec: "Ecuador" };
const PEDIDOS = "https://github.com/luchomart/traductor-es-traducciones/issues";
/** El formulario para pedir un mod, con lo que ya se sabe puesto. */
export function linkPedir(mod, variante) {
  const q = new URLSearchParams({ template: "pedir-mod.yml", title: `Pedido: ${mod}`, mod });
  if (PAIS[variante]) q.set("pais", PAIS[variante]);
  return `${PEDIDOS}/new?${q}`;
}
export function crear(tag, clase, texto) {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
export const lindo = id => id.split(/[_.-]+/).filter(Boolean).map(p => p[0].toUpperCase() + p.slice(1)).join(" ");
let nombres = {};
/** El nombre real del mod si se sabe (nombres.json, lo arma herramientas/nombres.py); si no, el id prolijo. */
export const nombreMod = id => Object.hasOwn(nombres, id) ? nombres[id] : lindo(id.replaceAll("__", " "));
export async function cargarDatos() {
  const [r] = await Promise.all([fetch("datos.json"),
    fetch("nombres.json").then(n => n.json()).then(n => { nombres = n; }).catch(e => console.warn(e))]); // sin nombres la página anda igual
  if (!r.ok) throw new Error(`datos.json: ${r.status}`);
  return r.json();
}
