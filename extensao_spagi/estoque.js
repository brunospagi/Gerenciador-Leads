// Leitura do estoque do site (plataforma eCompleto) e geração do anúncio.
// Roda no service worker: sem DOM, então o HTML é lido com expressões regulares.
import { LOJA, MAX_FOTOS } from "./config.js";

const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", ccedil: "ç", atilde: "ã",
  otilde: "õ", aacute: "á", eacute: "é", iacute: "í", oacute: "ó", uacute: "ú", acirc: "â", ecirc: "ê",
  ocirc: "ô", agrave: "à", Ccedil: "Ç", Atilde: "Ã", Aacute: "Á", Eacute: "É", Oacute: "Ó", Uacute: "Ú" };

function decodificar(s) {
  return s.replace(/&(#x?[0-9a-f]+|\w+);/gi, (m, c) => {
    if (c[0] === "#") return String.fromCodePoint(c[1].toLowerCase() === "x" ? parseInt(c.slice(2), 16) : +c.slice(1));
    return ENT[c] ?? m;
  });
}

export function texto(html) {
  let s = html.replace(/<(script|style)[\s\S]*?<\/\1>/gi, "")
    .replace(/<br\s*\/?>|<\/(p|div|h\d|li)>/gi, "\n")
    .replace(/<[^>]+>/g, "");
  s = decodificar(s).replace(/ /g, " ").replace(/[ \t]+/g, " ");
  return s.split("\n").map((l) => l.trim()).join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

function juntarLinhas(s) {
  const out = [];
  for (const l of s.split("\n")) {
    const ult = out[out.length - 1];
    if (out.length && ult && l && !/[.!?:;]$/.test(ult)) out[out.length - 1] = `${ult} ${l}`.replace(/ ([,.])/g, "$1");
    else out.push(l);
  }
  return out.join("\n").replace(/\n{3,}/g, "\n\n").trim();
}

const SIGLAS = new Set(["ex", "lt", "ltz", "gl", "gls", "sl", "thp", "mpi", "mpfi", "cs", "sw", "eat6", "4x2",
  "4x4", "v8", "16v", "8v", "2wd", "4wd", "cvt", "tsi", "xtz", "nx4", "suv"]);
function tituloCaso(s) {
  return s.split(/\s+/).filter(Boolean).map((p) => {
    const b = p.toLowerCase();
    if (SIGLAS.has(b) || /^\d/.test(b)) return p.toUpperCase();
    if (["de", "da", "do", "e"].includes(b)) return b;
    return b[0].toUpperCase() + b.slice(1);
  }).join(" ");
}

export const precoBR = (v) => (v ? "R$ " + Number(v).toLocaleString("pt-BR") : "Consulte");
export const kmBR = (v) => (v ? Number(v).toLocaleString("pt-BR") + " km" : "");

async function baixar(url) {
  for (let i = 0; i < 3; i++) {
    try {
      const r = await fetch(url, { credentials: "omit" });
      if (r.ok) return await r.text();
    } catch (_) { /* tenta de novo */ }
    await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
  }
  throw new Error("Falha ao baixar " + url);
}

export async function listarVeiculos(progresso = () => {}) {
  const links = [];
  let vazias = 0;
  for (let p = 1; vazias < 2 && p < 100; p++) {
    const h = await baixar(`${LOJA.site}/search/pagina.${p}`);
    const novos = [...new Set([...h.matchAll(/href="(\/(?:carros|motos)\/[^"]+\/id-\d+)"/g)].map((m) => m[1]))]
      .filter((l) => !links.includes(l));
    vazias = novos.length ? 0 : vazias + 1;
    links.push(...novos);
    if (novos.length) progresso(`Página ${p}: ${novos.length} veículos`);
  }
  return links;
}

export async function extrairVeiculo(caminho) {
  const url = LOJA.site + caminho;
  const h = await baixar(url);
  let ld = {};
  const mld = h.match(/<script[^>]*ld\+json[^>]*>([\s\S]*?)<\/script>/);
  if (mld) try { ld = JSON.parse(mld[1]); } catch (_) { /* ignora */ }

  const ficha = {};
  for (const m of h.matchAll(/technical__information__type">([\s\S]*?)<\/div>\s*<strong[^>]*>([\s\S]*?)<\/strong>/g))
    ficha[texto(m[1])] = texto(m[2]);
  const condicoes = [...h.matchAll(/vehicle__condition__text">([\s\S]*?)<\/strong>/g)].map((m) => texto(m[1]));
  const opcionais = [...h.matchAll(/vehicle__optionals__optional">([\s\S]*?)<\/strong>/g)].map((m) => texto(m[1]));

  let descricao = "";
  const md = h.match(/vehicle__details__content">([\s\S]*?)<\/div>\s*<\/div>\s*(?:<\/div>|<div class="(?!vehicle__details))/);
  if (md) descricao = juntarLinhas(texto(md[1])).split(/\n?Gostou d[oa] /)[0].trim();

  const id = caminho.match(/id-(\d+)/)[1];
  const fotos = [...new Set([...h.matchAll(new RegExp(
    `https://s3\\.ecompletocarros\\.dev/images/lojas/\\d+/veiculos/${id}/original/[^"' )]+\\.(?:jpe?g|png|webp)`, "gi"))]
    .map((m) => m[0]))];

  const partes = caminho.replace(/^\/|\/$/g, "").split("/");
  const tipo = caminho.startsWith("/motos/") ? "Moto" : "Carro";
  const marca = tituloCaso((ld.brand || partes[3]).replace(/-/g, " "));
  const modelo = tituloCaso((ld.model || partes[4]).replace(/-/g, " "));
  const versao = tituloCaso(partes.slice(5, -1).join(" ").replace(/[-/]/g, " ").replace(/\s*\d{4}$/, ""));
  const ano = ficha["Ano"] || ld.vehicleModelDate || "";
  const anoModelo = ano.split("/").pop();
  let km = ld.mileageFromOdometer?.value;
  if (km == null && ficha["KM"]) km = +ficha["KM"].replace(/\D/g, "");

  const v = {
    id, url, tipo, marca, modelo, versao, ano, anoModelo,
    preco: ld.offers?.price || null,
    km: km ?? null,
    cor: ficha["Cor"] || ld.color || "",
    carroceria: ficha["Carroceria"] || ld.bodyType || "",
    cambio: ficha["Câmbio"] || ld.vehicleTransmission || "",
    combustivel: ficha["Combustível"] || ld.fuelType || "",
    portas: ficha["Portas"] || "",
    condicoes, opcionais, descricao,
    fotos: fotos.slice(0, MAX_FOTOS),
  };
  Object.assign(v, gerarAnuncio(v));
  v.marketplace = camposMarketplace(v);
  return v;
}

// ---------------------------------------------------------------- copy de conversão
const DESTAQUES = ["Teto solar", "Teto panorâmico", "Couro", "Multimídia", "Câmera de ré",
  "Sensor de estacionamento", "Piloto automático", "Rodas de liga leve", "Ar condicionado",
  "Direção elétrica", "Direção hidráulica"];

export const versaoCurta = (versao) => versao
  .replace(/\b(FLEX|GASOLINA|ALCOOL|ÁLCOOL|\d+P|16V|8V|Manual|Automatico|Automático|Automatizado|Mpi|Mpfi)\b/gi, "")
  .replace(/\s+/g, " ").trim();

export function gerarAnuncio(v) {
  const nome = `${v.marca} ${v.modelo}`.trim();
  const vc = versaoCurta(v.versao);
  const busca = [v.descricao, ...v.opcionais].join(" ").toLowerCase();
  const ganchos = [];
  if (/autom/i.test(v.cambio)) ganchos.push("Automático");
  for (const d of DESTAQUES) if (busca.includes(d.toLowerCase())) { ganchos.push(/teto/i.test(d) ? "Teto Solar" : d); break; }
  if (v.condicoes.some((c) => /ipva/i.test(c))) ganchos.push("IPVA Pago");
  const idade = new Date().getFullYear() - (+v.anoModelo || 0);
  if (v.km > 1 && v.km < 50000 && idade <= 8) ganchos.push("Baixa KM");

  let titulo = `${nome} ${vc} ${v.anoModelo}`.replace(/\s+/g, " ").trim();
  for (const g of ganchos) if (titulo.length + g.length + 3 <= 100) titulo += ` | ${g}`;

  const L = [`${v.tipo === "Moto" ? "🏍️" : "🚗"} ${nome.toUpperCase()} ${vc.toUpperCase()} ${v.ano}`.replace(/\s+/g, " ").trim(),
    `💰 ${precoBR(v.preco)}`];
  if (v.condicoes.length) L.push(v.condicoes.map((c) => `✅ ${c}`).join(" "));
  L.push("");
  if (v.descricao) L.push(v.descricao, "");
  L.push("📋 FICHA TÉCNICA");
  for (const [r, val] of [["Ano", v.ano], ["KM", v.km > 1 ? kmBR(v.km) : ""], ["Câmbio", v.cambio],
    ["Combustível", v.combustivel], ["Cor", v.cor], ["Carroceria", v.carroceria], ["Portas", v.portas]])
    if (val) L.push(`▪️ ${r}: ${val}`);
  if (v.opcionais.length) L.push("", "⭐ OPCIONAIS", ...v.opcionais.map((o) => `✔️ ${o}`));
  L.push("", "💳 Financiamos com as melhores taxas — simulação sem compromisso");
  if (v.condicoes.some((c) => /troca/i.test(c))) L.push("🔁 Pegamos seu usado na troca — avaliação na hora");
  L.push(...LOJA.extras);
  L.push("", "👉 Chama no WhatsApp e agende sua visita/test drive:",
    `📲 ${LOJA.whatsapp}  |  ☎️ ${LOJA.telefone}`, `📍 ${LOJA.nome} — ${LOJA.endereco}`, "",
    'Responda "QUERO" que te mando mais fotos e vídeo! 📸');
  return { titulo, anuncio: L.join("\n") };
}

// ---------------------------------------------------------------- site -> opções reais do formulário
// (opções lidas do formulário "Veículo à venda" do Marketplace em pt-BR)
const CARROCERIA = { SUV: "SUV", Sedan: "Sedã", Hatchback: "Hatch", Picape: "Picape", "Conversível": "Conversível",
  Esportiva: "Cupê", Minivan: "Minivan", "Utilitária": "Station wagon" };
const COR = { Prata: "Prateado", "Grená": "Bordô", Vinho: "Bordô", Dourado: "Dourado" };
const CORES_FB = ["Preto", "Azul", "Marrom", "Dourado", "Verde", "Cinza", "Rosa", "Roxo", "Vermelho", "Prateado",
  "Laranja", "Branco", "Amarelo", "Carvão", "Off-white", "Bronze", "Bege", "Bordô", "Turquesa"];
const COMBUSTIVEL = { Flex: "Flex", Gasolina: "Gasolina", Diesel: "Diesel", "Elétrico": "Elétrico", "Híbrido": "Híbrido" };

export function camposMarketplace(v) {
  const cor = COR[v.cor] || (CORES_FB.includes(v.cor) ? v.cor : "Outra");
  return {
    "Tipo de veículo": v.tipo === "Moto" ? "Motocicleta" : "Carro/picape",
    "Ano": v.anoModelo,
    "Fabricante": v.marca,
    // O Marketplace monta o título como "Ano Fabricante Modelo"
    "Modelo": `${v.modelo} ${versaoCurta(v.versao)}${/autom/i.test(v.cambio) ? " Automático" : ""}`
      .replace(/\s+/g, " ").trim().slice(0, 60),
    "Quilometragem": v.km > 1 ? String(v.km) : "",
    "Preço": v.preco ? String(v.preco) : "",
    "Estilo da carroceria": CARROCERIA[v.carroceria] || "Outro",
    "Cor externa": cor,
    "Tipo de combustível": COMBUSTIVEL[v.combustivel] || "Outro",
    "Câmbio": /autom/i.test(v.cambio) ? "Transmissão automática" : "Transmissão manual",
    "Descrição": v.anuncio,
  };
}
