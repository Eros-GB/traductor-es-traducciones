// Leer y escribir .zip (un .jar es un .zip) en el navegador, sin bibliotecas. Solo lee los pedazos que hacen falta.
const FIN = 0x06054b50, ENTRADA = 0x02014b50, LOCAL = 0x04034b50;
const MAX_TEXTO = 32 * 1024 * 1024;

const vista = async (blob, desde, hasta) => new DataView(await blob.slice(desde, hasta).arrayBuffer());

/** Map de ruta → {blob, metodo, tamano…}. Lanza si no es un zip. */
export async function abrir(blob) {
  const cola = await vista(blob, Math.max(0, blob.size - 65557), blob.size);
  let p = cola.byteLength - 22;
  while (p >= 0 && cola.getUint32(p, true) !== FIN) p--;
  if (p < 0) throw new Error("no es un zip");
  const tamano = cola.getUint32(p + 12, true), inicio = cola.getUint32(p + 16, true);
  if (inicio === 0xffffffff || inicio + tamano > blob.size) throw new Error("zip no soportado");
  const d = await vista(blob, inicio, inicio + tamano), entradas = new Map(), texto = new TextDecoder();
  for (let i = 0; i + 46 <= d.byteLength && d.getUint32(i, true) === ENTRADA;) {
    const nombre = d.getUint16(i + 28, true), extra = d.getUint16(i + 30, true), nota = d.getUint16(i + 32, true);
    const ruta = texto.decode(new Uint8Array(d.buffer, i + 46, nombre));
    entradas.set(ruta, { blob, metodo: d.getUint16(i + 10, true), comprimido: d.getUint32(i + 20, true), tamano: d.getUint32(i + 24, true), local: d.getUint32(i + 42, true) });
    i += 46 + nombre + extra + nota;
  }
  return entradas;
}

/** El contenido de una entrada, como Blob. */
export async function leer(e, maximo = MAX_TEXTO) {
  if (e.tamano > maximo) throw new Error("archivo demasiado grande");
  const c = await vista(e.blob, e.local, e.local + 30);
  if (c.getUint32(0, true) !== LOCAL) throw new Error("zip dañado");
  const desde = e.local + 30 + c.getUint16(26, true) + c.getUint16(28, true);
  const crudo = e.blob.slice(desde, desde + e.comprimido);
  if (e.metodo === 0) return crudo;
  if (e.metodo !== 8) throw new Error("compresión no soportada");
  // Se corta si se infla más de lo que decía: un zip armado para eso podría llenar la memoria.
  const partes = [], lector = crudo.stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
  let total = 0;
  for (;;) {
    const { done, value } = await lector.read();
    if (done) return new Blob(partes);
    total += value.length;
    if (total > maximo) { await lector.cancel(); throw new Error("archivo demasiado grande"); }
    partes.push(value);
  }
}

const TABLA = new Uint32Array(256).map((_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
function crc32(bytes) {
  let c = 0xffffffff;
  for (const b of bytes) c = TABLA[(c ^ b) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** archivos: [[ruta, texto o Uint8Array]] → Blob de un .zip comprimido. */
export async function escribir(archivos) {
  const partes = [], indice = [], codif = new TextEncoder();
  let pos = 0;
  for (const [ruta, contenido] of archivos) {
    const nombre = codif.encode(ruta), datos = typeof contenido === "string" ? codif.encode(contenido) : contenido;
    const comp = new Uint8Array(await new Response(new Blob([datos]).stream().pipeThrough(new CompressionStream("deflate-raw"))).arrayBuffer());
    const campos = v => { // lo que comparten el encabezado local y el índice
      v.setUint16(0, 20, true); v.setUint16(2, 0x0800, true); v.setUint16(4, 8, true); v.setUint16(6, 0, true); v.setUint16(8, 0x5c21, true);
      v.setUint32(10, crc32(datos), true); v.setUint32(14, comp.length, true); v.setUint32(18, datos.length, true); v.setUint16(22, nombre.length, true);
    };
    const l = new Uint8Array(30), c = new Uint8Array(46);
    new DataView(l.buffer).setUint32(0, LOCAL, true); campos(new DataView(l.buffer, 4));
    new DataView(c.buffer).setUint32(0, ENTRADA, true); new DataView(c.buffer).setUint16(4, 20, true); campos(new DataView(c.buffer, 6));
    new DataView(c.buffer).setUint32(42, pos, true);
    partes.push(l, nombre, comp);
    indice.push(c, nombre);
    pos += 30 + nombre.length + comp.length;
  }
  const largo = indice.reduce((s, x) => s + x.length, 0), fin = new DataView(new ArrayBuffer(22));
  fin.setUint32(0, FIN, true); fin.setUint16(8, archivos.length, true); fin.setUint16(10, archivos.length, true); fin.setUint32(12, largo, true); fin.setUint32(16, pos, true);
  return new Blob([...partes, ...indice, fin.buffer], { type: "application/zip" });
}
