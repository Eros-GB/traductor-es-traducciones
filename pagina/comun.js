// Lo que comparten las dos páginas. Todo lo que viene de datos.json o de un mod se pone con textContent, nunca como HTML.
export const $ = id => document.getElementById(id);
export const num = n => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
export const plural = (n, uno, varios) => `${num(n)} ${n === 1 ? uno : varios}`;
export const PAIS = { es_ar: "Argentina", es_mx: "México", es_es: "España", es_cl: "Chile", es_uy: "Uruguay", es_ve: "Venezuela", es_ec: "Ecuador" };
export function crear(tag, clase, texto) {
  const e = document.createElement(tag);
  if (clase) e.className = clase;
  if (texto !== undefined) e.textContent = texto;
  return e;
}
export const lindo = id => id.split(/[_.-]+/).filter(Boolean).map(p => p[0].toUpperCase() + p.slice(1)).join(" ");
export async function cargarDatos() {
  const r = await fetch("datos.json");
  if (!r.ok) throw new Error(`datos.json: ${r.status}`);
  return r.json();
}
