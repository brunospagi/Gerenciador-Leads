from datetime import timedelta
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

from .cripto import cifrar, decifrar

User = get_user_model()


def dominio_de(link):
    host = (urlparse(link or '').hostname or '').lower()
    return host[4:] if host.startswith('www.') else host


class Credencial(models.Model):
    nome = models.CharField(max_length=100, verbose_name="Nome do Banco/Serviço")
    link = models.URLField(max_length=500, verbose_name="Link de Acesso")
    usuario = models.CharField(max_length=200, verbose_name="Usuário/Login")
    # Guardada cifrada (prefixo "fernet:"). Use `senha_aberta` para ler e atribua texto puro: o save() cifra.
    senha = models.TextField(verbose_name="Senha Atual")
    observacao = models.TextField(blank=True, null=True, verbose_name="Observações (Token, Passo a passo...)")

    dominio = models.CharField(
        max_length=255, blank=True,
        verbose_name="Domínio do login",
        help_text="Onde a extensão oferece o preenchimento. Vazio = domínio do link. Ex: bancopan.com.br",
    )
    seletor_usuario = models.CharField(max_length=255, blank=True, verbose_name="Seletor CSS do campo usuário (opcional)")
    seletor_senha = models.CharField(max_length=255, blank=True, verbose_name="Seletor CSS do campo senha (opcional)")
    seletor_entrar = models.CharField(max_length=255, blank=True, verbose_name="Seletor CSS do botão Entrar (opcional)")
    entrar_automatico = models.BooleanField(default=True, verbose_name="Clicar em Entrar depois de preencher")

    ultima_atualizacao = models.DateTimeField(auto_now=True, verbose_name="Última Alteração")
    atualizado_por = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        verbose_name = "Credencial de Acesso"
        verbose_name_plural = "Credenciais de Acesso"
        ordering = ['nome']

    def __str__(self):
        return self.nome

    @property
    def senha_aberta(self):
        return decifrar(self.senha)

    @property
    def dominio_efetivo(self):
        return (self.dominio or '').strip().lower().removeprefix('www.') or dominio_de(self.link)

    def save(self, *args, **kwargs):
        self.senha = cifrar(self.senha)
        super().save(*args, **kwargs)


class PinAcesso(models.Model):
    """PIN pessoal que libera o autopreenchimento na extensão. Guardado só como hash."""

    MAX_TENTATIVAS = 5
    BLOQUEIO = timedelta(minutes=15)

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='pin_acesso')
    pin_hash = models.CharField(max_length=255)
    tentativas_erradas = models.PositiveIntegerField(default=0)
    bloqueado_ate = models.DateTimeField(null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "PIN de acesso"
        verbose_name_plural = "PINs de acesso"

    def definir(self, pin):
        self.pin_hash = make_password(pin)
        self.tentativas_erradas = 0
        self.bloqueado_ate = None

    def bloqueado(self):
        return bool(self.bloqueado_ate and self.bloqueado_ate > timezone.now())

    def conferir(self, pin):
        """True/False e já contabiliza tentativa errada (bloqueia após MAX_TENTATIVAS)."""
        if self.bloqueado():
            return False
        if check_password(pin or '', self.pin_hash):
            self.tentativas_erradas = 0
            self.bloqueado_ate = None
            self.save(update_fields=['tentativas_erradas', 'bloqueado_ate', 'atualizado_em'])
            return True
        self.tentativas_erradas += 1
        if self.tentativas_erradas >= self.MAX_TENTATIVAS:
            self.bloqueado_ate = timezone.now() + self.BLOQUEIO
            self.tentativas_erradas = 0
        self.save(update_fields=['tentativas_erradas', 'bloqueado_ate', 'atualizado_em'])
        return False


class UsoCredencial(models.Model):
    """Auditoria: quem pediu qual senha pela extensão, quando e de onde."""

    credencial = models.ForeignKey(Credencial, on_delete=models.SET_NULL, null=True, related_name='usos')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    quando = models.DateTimeField(auto_now_add=True)
    sucesso = models.BooleanField(default=False)
    motivo = models.CharField(max_length=100, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    pagina = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "Uso de credencial"
        verbose_name_plural = "Usos de credenciais"
        ordering = ['-quando']


def cpf_valido(cpf):
    """Confere os dígitos verificadores. Aceita só 11 dígitos (sem máscara)."""
    if not cpf or len(cpf) != 11 or not cpf.isdigit() or cpf == cpf[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(cpf[i]) * (n + 1 - i) for i in range(n))
        dv = (soma * 10) % 11 % 10
        if dv != int(cpf[n]):
            return False
    return True


class SimulacaoCPF(models.Model):
    """CPF de cliente digitado por um vendedor num portal de financeira (registrado pela extensão Spagi)."""

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='simulacoes_cpf', verbose_name="Vendedor")
    credencial = models.ForeignKey(Credencial, on_delete=models.SET_NULL, null=True, related_name='simulacoes', verbose_name="Financeira")
    financeira_nome = models.CharField(max_length=100, blank=True)  # mantém o nome se o acesso for excluído
    cpf = models.CharField(max_length=11, db_index=True)
    quando = models.DateTimeField(auto_now_add=True, db_index=True)
    pagina = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "Simulação de CPF"
        verbose_name_plural = "Simulações de CPF"
        ordering = ['-quando']

    @property
    def cpf_formatado(self):
        c = self.cpf
        return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else c
