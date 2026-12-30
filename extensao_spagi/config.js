// Edite aqui os dados da loja. Depois clique em "recarregar" na extensão (chrome://extensions).
export const LOJA = {
  site: "https://www.spagimotors.com.br",
  nome: "SPAGI Motors",
  whatsapp: "(41) 9 9555-9013",
  telefone: "(41) 3556-9454",
  endereco: "Av. Rui Barbosa, 5792 - Afonso Pena, São José dos Pinhais - PR",
  // Frases extras no fim de todo anúncio (só o que for verdade):
  extras: [],
};

export const MAX_FOTOS = 20;

// Intervalo entre um anúncio publicado e o preenchimento do próximo (modo sequencial).
// Postar muitos seguidos rápido demais faz o Facebook bloquear a conta.
export const INTERVALO_SEGUNDOS = 90;

// Modo 100% automático: máximo de anúncios postados por dia (o Facebook bloqueia excesso).
export const LIMITE_POR_DIA = 15;
