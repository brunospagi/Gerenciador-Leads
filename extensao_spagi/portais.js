// Mapa dos portais conhecidos (mapeado em 29/12/2026). Seletores cadastrados no CRM têm prioridade.
// antes: botão a clicar quando o formulário ainda não está na tela (ex.: C6 "INICIAR LOGIN").
// Portais fora daqui usam a detecção genérica (campo de senha + campo de usuário antes dele).
self.SPAGI_PORTAIS = [
  { nome: "Banco BV", dominios: ["parceiro.bv.com.br"],
    usuario: "input[formcontrolname=login]", senha: "input[formcontrolname=senha]", entrar: "button.login-button, button[type=submit]" },
  { nome: "Bradesco Financiamentos", dominios: ["bradescofinanciamentos.com.br"],
    usuario: "input[formcontrolname=username]", senha: "input[formcontrolname=password]", entrar: "button.btn-login, button[type=submit]" },
  { nome: "Bradesco Auto (Turbo)", dominios: ["turbo.bradesco"],
    usuario: "input[formcontrolname=username]", senha: "input[formcontrolname=password]", entrar: "form button[type=submit]" },
  { nome: "C6 Auto", dominios: ["c6auto.com.br"],
    antes: "#submit-button", usuario: "#username", senha: "#password", entrar: "#kc-login" },
  { nome: "Banco Pan", dominios: ["veiculos.bancopan.com.br"],
    usuario: "#login", senha: "#password", entrar: "button[type=submit]" },
  { nome: "Creditas", dominios: ["autofin.prod.creditas.io"],
    usuario: "#username", senha: "#password", entrar: "#login" },
  { nome: "Daycoval", dominios: ["portalfinanceiraveiculos.com.br"],
    usuario: "#email", senha: "#password", entrar: "#botao__login" },
  { nome: "Viacredi (Ailos)", dominios: ["portalcdc.ailos.coop.br"],
    usuario: "#user", senha: "#pass", entrar: "button[type=submit]" }
];
