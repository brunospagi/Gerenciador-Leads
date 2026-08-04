/*
 * Mapeamento dos campos do formulário "Veículo" do Facebook Marketplace.
 *
 * O Facebook usa classes CSS ofuscadas/geradas (ex: "x1i10hfl") que mudam a cada deploy,
 * então em vez de depender delas, procuramos os campos pelo texto visível do rótulo/aria-label
 * (que muda bem menos e existe em PT-BR e EN, dependendo do idioma da conta do usuário).
 *
 * Este é o ÚNICO arquivo que deve precisar de ajuste quando o Facebook mudar o layout do
 * formulário — o resto da lógica (content_marketplace.js) não deveria precisar mudar.
 */

const MARKETPLACE_FIELD_LABELS = {
  tipoVeiculo: ['tipo de veículo', 'vehicle type'],
  ano: ['ano', 'year'],
  marca: ['marca', 'make'],
  modelo: ['modelo', 'model'],
  quilometragem: ['quilometragem', 'mileage'],
  preco: ['preço', 'price'],
  descricao: ['descrição do veículo', 'descrição', 'vehicle description', 'description'],
};

const MARKETPLACE_PUBLICAR_TEXTOS = ['publicar', 'publish'];

function _normalizarTexto(texto) {
  return (texto || '').toString().trim().toLowerCase();
}

/** Acha um campo (input/textarea/select/combobox) cujo label associado ou aria-label bata com um dos textos candidatos. */
function encontrarCampoPorRotulo(textosCandidatos) {
  const candidatosNormalizados = textosCandidatos.map(_normalizarTexto);

  const elementosCandidatos = document.querySelectorAll(
    'input, textarea, select, [role="combobox"], [contenteditable="true"]'
  );

  for (const el of elementosCandidatos) {
    const ariaLabel = _normalizarTexto(el.getAttribute('aria-label'));
    if (ariaLabel && candidatosNormalizados.some((c) => ariaLabel.includes(c))) {
      return el;
    }

    const ariaLabelledBy = el.getAttribute('aria-labelledby');
    if (ariaLabelledBy) {
      const labelEl = document.getElementById(ariaLabelledBy);
      const labelTexto = _normalizarTexto(labelEl ? labelEl.innerText : '');
      if (labelTexto && candidatosNormalizados.some((c) => labelTexto.includes(c))) {
        return el;
      }
    }

    if (el.id) {
      const labelFor = document.querySelector(`label[for="${el.id}"]`);
      const labelTexto = _normalizarTexto(labelFor ? labelFor.innerText : '');
      if (labelTexto && candidatosNormalizados.some((c) => labelTexto.includes(c))) {
        return el;
      }
    }
  }

  return null;
}

/** Acha o botão de publicar pelo texto visível. */
function encontrarBotaoPublicar() {
  const botoes = document.querySelectorAll('div[role="button"], button');
  for (const botao of botoes) {
    const texto = _normalizarTexto(botao.innerText || botao.getAttribute('aria-label'));
    if (MARKETPLACE_PUBLICAR_TEXTOS.some((t) => texto === t || texto.includes(t))) {
      return botao;
    }
  }
  return null;
}

/** Acha o input de upload de fotos (type=file). */
function encontrarInputFotos() {
  return document.querySelector('input[type="file"][accept*="image"]') || document.querySelector('input[type="file"]');
}
