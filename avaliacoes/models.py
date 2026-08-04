from django.db import models
from django.utils import timezone
from datetime import timedelta
from django.utils.timezone import is_aware, make_aware
import uuid
import os
from crmspagi.storage_backends import PublicMediaStorage
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password, check_password

def get_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1]
    unique_filename = f"{uuid.uuid4()}{ext}"
    return f"avaliacoes/{instance.avaliacao.placa}/{unique_filename}"

class Avaliacao(models.Model):
    STATUS_CHOICES = (
        ('disponivel', 'Disponível'),
        ('finalizado', 'Finalizado'),
    )
    TIPO_VEICULO_CHOICES = (
        ('carros', 'Carro'),
        ('motos', 'Moto'),
        ('caminhoes', 'Caminhão'),
    )
    tipo_veiculo = models.CharField(max_length=10, choices=TIPO_VEICULO_CHOICES, default='carros', verbose_name="Tipo de Veículo")
    marca = models.CharField(max_length=100, default='')
    modelo = models.CharField(max_length=100)
    ano = models.CharField(max_length=20, default='')
    placa = models.CharField(max_length=10, unique=True)
    telefone = models.CharField(max_length=20)
    valor_pretendido = models.DecimalField(max_digits=10, decimal_places=2)
    observacao = models.TextField(blank=True, null=True)
    valor_avaliado = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    data_criacao = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='disponivel')

    # Campo para armazenar o usuário que fez o cadastro
    cadastrado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='avaliacoes_cadastradas'
    )

    def __str__(self):
        return f"{self.marca} {self.modelo} {self.ano} - {self.placa}"

    @property
    def is_expired(self):
        if not self.data_criacao:
            return False
        now = timezone.now()
        data_criacao_aware = self.data_criacao
        if not is_aware(data_criacao_aware):
            data_criacao_aware = make_aware(data_criacao_aware, timezone.get_current_timezone())
        return now > data_criacao_aware + timedelta(days=30)

    def save(self, *args, **kwargs):
        if self.pk and self.is_expired:
            self.status = 'finalizado'
        super().save(*args, **kwargs)


class AvaliacaoFoto(models.Model):
    avaliacao = models.ForeignKey(Avaliacao, related_name='fotos', on_delete=models.CASCADE)
    foto = models.ImageField(
        upload_to=get_upload_path,
        storage=PublicMediaStorage()
    )

    def __str__(self):
        return f"Foto de {self.avaliacao.modelo}"


class ConfiguracaoIA(models.Model):
    provider = models.CharField(
        max_length=20,
        default='GEMINI',
        editable=False,
        verbose_name='Provedor',
    )
    modelo = models.CharField(
        max_length=100,
        default='gemini-2.5-flash',
        verbose_name='Modelo',
        help_text='Ex.: gemini-2.5-flash',
    )
    api_key = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        verbose_name='API Key',
        help_text='Se vazio, usa GEMINI_API_KEY do .env',
    )
    ativo = models.BooleanField(default=True, verbose_name='Ativo')
    atualizado_em = models.DateTimeField(auto_now=True, verbose_name='Atualizado em')

    class Meta:
        verbose_name = 'Configuração de IA'
        verbose_name_plural = 'Configurações de IA'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f'IA ({self.provider}) - {self.modelo}'


class TokenExtensao(models.Model):
    """Token usado pela extensão de navegador para autenticar chamadas à API de anúncios (avaliacoes/marketplace_api.py)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tokens_extensao')
    token_hash = models.CharField(max_length=255)
    criado_em = models.DateTimeField(auto_now_add=True)
    ativo = models.BooleanField(default=True)

    def __str__(self):
        return f"Token extensão de {self.user.username} ({'ativo' if self.ativo else 'revogado'})"

    def set_token(self, raw_token):
        self.token_hash = make_password(raw_token)

    def check_token(self, raw_token):
        return check_password(raw_token, self.token_hash)

    @classmethod
    def gerar_para_usuario(cls, user, raw_token):
        cls.objects.filter(user=user).update(ativo=False)
        instance = cls(user=user)
        instance.set_token(raw_token)
        instance.save()
        return instance
