/*
 * Roda na página de criação de anúncio de veículo do Facebook Marketplace.
 * Recebe os dados do veículo (vindos do background.js, que buscou no CRM) e preenche o
 * formulário. Usa os seletores isolados em selectors.js — se o Facebook mudar o layout,
 * ajuste esse arquivo primeiro.
 */

function enviarStatus(texto) {
  chrome.runtime.sendMessage({ tipo: 'STATUS_UPDATE', texto: `[Marketplace] ${texto}` }).catch(() => {});
}

function esperar(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function setNativeValue(elemento, valor) {
  const prototype = Object.getPrototypeOf(elemento);
  const prototypeSetter = Object.getOwnPropertyDescriptor(prototype, 'value');
  if (prototypeSetter && prototypeSetter.set) {
    prototypeSetter.set.call(elemento, valor);
  } else {
    elemento.value = valor;
  }
  elemento.dispatchEvent(new Event('input', { bubbles: true }));
  elemento.dispatchEvent(new Event('change', { bubbles: true }));
}

async function preencherCampoTexto(rotulos, valor, nomeCampo) {
  if (!valor) return false;
  const campo = encontrarCampoPorRotulo(rotulos);
  if (!campo) {
    enviarStatus(`Campo "${nomeCampo}" não encontrado no formulário (pode ter mudado no Facebook — ver selectors.js).`);
    return false;
  }

  campo.focus();
  if (campo.isContentEditable) {
    document.execCommand('selectAll', false);
    document.execCommand('insertText', false, valor);
  } else {
    setNativeValue(campo, valor);
  }
  await esperar(300);
  return true;
}

/** Campos tipo combobox (Marca/Modelo/Ano) geralmente abrem uma lista de opções ao digitar.
 * Best-effort: digita o valor e tenta clicar na primeira opção compatível; se não achar,
 * deixa o texto digitado e avisa para revisão manual. */
async function preencherCombobox(rotulos, valor, nomeCampo) {
  if (!valor) return false;
  const campo = encontrarCampoPorRotulo(rotulos);
  if (!campo) {
    enviarStatus(`Campo "${nomeCampo}" (seleção) não encontrado no formulário.`);
    return false;
  }

  campo.focus();
  document.execCommand('selectAll', false);
  document.execCommand('insertText', false, valor);
  await esperar(600);

  const opcoes = document.querySelectorAll('[role="option"], li[role="presentation"]');
  const alvo = valor.toString().trim().toLowerCase();
  for (const opcao of opcoes) {
    const texto = (opcao.innerText || '').trim().toLowerCase();
    if (texto && (texto === alvo || texto.includes(alvo))) {
      opcao.click();
      await esperar(300);
      return true;
    }
  }

  enviarStatus(`"${nomeCampo}": não encontrei "${valor}" na lista sugerida — revise manualmente.`);
  return false;
}

async function preencherFotos(urlsFotos) {
  const inputFotos = encontrarInputFotos();
  if (!inputFotos) {
    enviarStatus('Campo de upload de fotos não encontrado.');
    return false;
  }
  if (!urlsFotos || urlsFotos.length === 0) {
    enviarStatus('Nenhuma foto disponível (nem cadastro, nem estoque público) — anúncio ficará sem foto.');
    return false;
  }

  const arquivos = [];
  for (const url of urlsFotos) {
    try {
      const resposta = await fetch(url);
      const blob = await resposta.blob();
      const nome = url.split('/').pop().split('?')[0] || 'foto.jpg';
      arquivos.push(new File([blob], nome, { type: blob.type || 'image/jpeg' }));
    } catch (erro) {
      enviarStatus(`Falha ao baixar foto (${url}): ${erro.message}`);
    }
  }

  if (arquivos.length === 0) {
    return false;
  }

  const dataTransfer = new DataTransfer();
  arquivos.forEach((arquivo) => dataTransfer.items.add(arquivo));
  inputFotos.files = dataTransfer.files;
  inputFotos.dispatchEvent(new Event('change', { bubbles: true }));
  await esperar(800);
  enviarStatus(`${arquivos.length} foto(s) enviada(s) para o formulário.`);
  return true;
}

/** Checagem mínima antes de publicar automaticamente: evita publicar um anúncio incompleto
 * quando um campo obrigatório do Facebook (ex: quilometragem) não veio do CRM. */
function camposObrigatoriosPreenchidos() {
  const camposParaChecar = [
    ['tipoVeiculo', MARKETPLACE_FIELD_LABELS.tipoVeiculo],
    ['marca', MARKETPLACE_FIELD_LABELS.marca],
    ['modelo', MARKETPLACE_FIELD_LABELS.modelo],
    ['preco', MARKETPLACE_FIELD_LABELS.preco],
  ];

  for (const [nome, rotulos] of camposParaChecar) {
    const campo = encontrarCampoPorRotulo(rotulos);
    const valorAtual = campo ? (campo.isContentEditable ? campo.innerText : campo.value) : '';
    if (!valorAtual || !valorAtual.trim()) {
      enviarStatus(`Campo obrigatório "${nome}" está vazio — abortando publicação automática, revise manualmente.`);
      return false;
    }
  }
  return true;
}

async function preencherAnuncio(anuncio, autoPublicar) {
  enviarStatus(`Preenchendo formulário para "${anuncio.titulo_sugerido}"...`);

  await preencherCombobox(MARKETPLACE_FIELD_LABELS.tipoVeiculo, mapTipoVeiculo(anuncio.tipo_veiculo), 'Tipo de veículo');
  await preencherCombobox(MARKETPLACE_FIELD_LABELS.ano, anuncio.ano, 'Ano');
  await preencherCombobox(MARKETPLACE_FIELD_LABELS.marca, anuncio.marca, 'Marca');
  await preencherCombobox(MARKETPLACE_FIELD_LABELS.modelo, anuncio.modelo, 'Modelo');
  await preencherCampoTexto(MARKETPLACE_FIELD_LABELS.preco, anuncio.preco, 'Preço');
  await preencherCampoTexto(MARKETPLACE_FIELD_LABELS.descricao, anuncio.descricao_ia, 'Descrição');
  await preencherFotos(anuncio.fotos);

  if (!autoPublicar) {
    enviarStatus('Preenchimento concluído. Revise e publique manualmente (auto-publicar desligado).');
    return;
  }

  if (!camposObrigatoriosPreenchidos()) {
    return;
  }

  const botaoPublicar = encontrarBotaoPublicar();
  if (!botaoPublicar) {
    enviarStatus('Botão "Publicar" não encontrado — publique manualmente.');
    return;
  }

  await esperar(500);
  botaoPublicar.click();
  enviarStatus('Clique em "Publicar" disparado.');
}

function mapTipoVeiculo(tipo) {
  const mapa = { carros: 'Carro/Caminhonete', motos: 'Moto', caminhoes: 'Caminhão' };
  return mapa[tipo] || tipo;
}

chrome.runtime.onMessage.addListener((mensagem) => {
  if (mensagem.tipo === 'PREENCHER_VEICULO') {
    preencherAnuncio(mensagem.anuncio, mensagem.autoPublicar).catch((erro) => {
      enviarStatus(`Erro inesperado ao preencher: ${erro.message}`);
    });
  }
});
