// Pruebas de «Bajar la traducción» (pagina/zip.js y pagina/armar.js): node --test herramientas/
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { abrir, escribir, leer } from "../pagina/zip.js";
import { VERSIONES, adivinarVersion, empaquetar, leerJar, parsearJson, parsearLang, traducir } from "../pagina/armar.js";

const texto = async (zip, ruta) => (await leer((await abrir(zip)).get(ruta))).text();
const nada = async () => null;
const archivo = (r, ruta) => r.archivos.find(a => a[0] === ruta)?.[1];

test("el zip se lee de vuelta, y Python también lo entiende", async () => {
  const zip = await escribir([["a/ñandú.txt", "¡hola!".repeat(999)], ["vacio.txt", ""]]);
  assert.equal(await texto(zip, "a/ñandú.txt"), "¡hola!".repeat(999));
  const f = join(mkdtempSync(join(tmpdir(), "zip-")), "x.zip");
  writeFileSync(f, new Uint8Array(await zip.arrayBuffer()));
  const salida = execFileSync("python3", ["-c", "import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); print(z.testzip(), len(z.namelist()), len(z.read('a/ñandú.txt').decode()))", f]);
  assert.equal(String(salida).trim(), "None 2 5994");
});

test("algo que no es un zip, o que se infla de más, da error", async () => {
  await assert.rejects(abrir(new Blob(["hola"])));
  const e = (await abrir(await escribir([["a", "0".repeat(100000)]]))).get("a");
  await assert.rejects(leer(e, 1000));
  await assert.rejects(leer({ ...e, tamano: 1 }, 1000), /grande/);
});

test("JSON como lo aceptan los mods", () => {
  assert.deepEqual([...parsearJson('\ufeff{"a": "b", "n": 1}')], [["a", "b"]]);
  assert.deepEqual([...parsearJson('// nota\n{"a": "dos\nrenglones", "c": "x \\"y\\"",}')], [["a", "dos\nrenglones"], ["c", 'x "y"']]);
  assert.deepEqual([...parsearLang("# nota\nitem.a.name=Una=dos\r\n\nmal")], [["item.a.name", "Una=dos"]]);
});

const EN = { "i.a": "Iron Gear", "i.b": "Copper Wire", "i.c": "Tin Can", "i.d": "A very long sentence that ends with a period.", "i.e": "Nobody did this", "i.f": "%s", "i.g": "Belt" };
async function mods(extra = {}) {
  const jar = await escribir([["assets/prueba/lang/en_us.json", JSON.stringify(EN)], ...Object.entries(extra)]);
  const m = new Map();
  await leerJar(jar, m);
  return m;
}
const COMUNIDAD = {
  "es_ar/prueba": { revisadas: { "Iron Gear": "Engranaje (revisado)" }, ia: { "Copper Wire": "Cable de cobre", Belt: "Cinta" } },
  "es_mx/prueba": { revisadas: {}, ia: { "Tin Can": "Lata", "A very long sentence that ends with a period.": "Tú…", "Copper Wire": "Alambre" } },
};
const bajar = async (v, ns) => COMUNIDAD[`${v}/${ns}`] || null;

test("traduce con la comunidad, respeta lo del mod y de otro país usa solo lo corto", async () => {
  const m = await mods({ "assets/prueba/lang/es_ar.json": '{"i.g": "Correa oficial"}' });
  const r = await traducir(m, "es_ar", bajar);
  assert.deepEqual(JSON.parse(archivo(r, "assets/prueba/lang/es_ar.json")), { "i.a": "Engranaje (revisado)", "i.b": "Cable de cobre", "i.c": "Lata" });
  // Con el juego en otro español también anda, y ahí va además lo que el mod traía solo para es_ar.
  assert.equal(r.archivos.length, 7);
  assert.deepEqual(JSON.parse(archivo(r, "assets/prueba/lang/es_mx.json")), { "i.a": "Engranaje (revisado)", "i.b": "Cable de cobre", "i.c": "Lata", "i.g": "Correa oficial" });
  assert.deepEqual(r.resumen, [{ ns: "prueba", total: 6, propio: 1, comunidad: 3 }]);
});

test("si el mod trae otro español, entra en el paquete", async () => {
  const m = await mods({ "assets/prueba/lang/es_es.json": '{"i.e": "Nadie lo hizo", "i.a": "Iron Gear"}' });
  const r = await traducir(m, "es_ar", nada);
  assert.deepEqual(JSON.parse(archivo(r, "assets/prueba/lang/es_ar.json")), { "i.e": "Nadie lo hizo" }, "una copia del inglés no cuenta como traducción");
  assert.deepEqual(JSON.parse(archivo(r, "assets/prueba/lang/es_mx.json")), { "i.e": "Nadie lo hizo" });
  assert.equal(archivo(r, "assets/prueba/lang/es_es.json"), undefined, "en es_es ya lo trae el mod");
});

test("versiones viejas: .lang, con mayúsculas si el mod las usa", async () => {
  const m = new Map();
  await leerJar(await escribir([["assets/viejo/lang/en_US.lang", "item.a.name=Iron Gear\n"]]), m);
  const r = await traducir(m, "es_mx", async v => v === "es_mx" ? { ia: { "Iron Gear": "Engranaje" } } : null);
  assert.equal(archivo(r, "assets/viejo/lang/es_MX.lang"), "item.a.name=Engranaje\n");
});

test("mods metidos dentro de otro", async () => {
  const interno = await escribir([["assets/interno/lang/en_us.json", '{"a": "Iron Gear"}']]), m = new Map();
  await leerJar(await escribir([["META-INF/jarjar/x.jar", new Uint8Array(await interno.arrayBuffer())], ["META-INF/jarjar/roto.jar", "no"]]), m);
  assert.deepEqual([...m.keys()], ["interno"]);
});

test("una clave «__proto__» no rompe nada", async () => {
  const m = new Map();
  await leerJar(await escribir([["assets/p/lang/en_us.json", '{"__proto__": "Iron Gear", "constructor": "Belt"}']]), m);
  const r = await traducir(m, "es_ar", async () => ({ ia: { "Iron Gear": "Engranaje", Belt: "Cinta" } }));
  assert.equal(r.resumen[0].comunidad, 2);
});

test("versión por el nombre de los jars y pack.mcmeta", async () => {
  const v = (...n) => VERSIONES[adivinarVersion(n)]?.[0];
  assert.equal(v("create-1.20.1-0.5.1.jar", "jei-1.20.1-forge-15.2.jar", "x-1.2.3.jar"), "1.20 y 1.20.1");
  assert.equal(v("ae2-neoforge-mc1.21.1-19.jar"), "1.21 y 1.21.1");
  assert.equal(v("sodium-fabric-0.6+mc1.21.11.jar"), "1.21.9 o más nueva (26.x también)");
  assert.equal(v("modmenu-26.3.jar"), "1.21.9 o más nueva (26.x también)");
  assert.equal(v("Thaumcraft-1.12.2-6.1.jar"), "1.11 y 1.12");
  assert.equal(adivinarVersion(["algo.jar"]), -1);
  const meta = JSON.parse(await texto(await empaquetar([], 4, "México", "x"), "pack.mcmeta"));
  assert.equal(meta.pack.pack_format, 15);
});
