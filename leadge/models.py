from django.conf import settings
from django.db import models
from django.core.exceptions import ValidationError
from crmspagi.storage_backends import PublicMediaStorage # Importa o storage customizado

# Singleton pattern for the TV Video settings
class TVVideo(models.Model):
    video_url = models.URLField(
        verbose_name="URL do Vídeo (Recomendado YouTube Embed ou MP4 direto)",
        help_text="O link do vídeo para exibição na TV. Para YouTube, use o link de embed (ex: https://www.youtube.com/embed/SEU_ID?autoplay=1&mute=1&loop=1&playlist=SEU_ID).",
        default='https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1&mute=1&loop=1&playlist=dQw4w9WgXcQ'
    )
    
    video_mp4 = models.FileField(
        upload_to='tv_videos/',
        storage=PublicMediaStorage(),
        verbose_name="Upload de Vídeo MP4 (Alternativo)",
        help_text="Use este campo para carregar um arquivo MP4. Se preenchido, terá prioridade sobre a URL do YouTube.",
        blank=True,
        null=True
    )
    
    titulo = models.CharField(
        max_length=100,
        verbose_name="Título do Vídeo",
        default="Vídeo Promocional"
    )
    manual_news_ticker = models.TextField(
        verbose_name="Ticker de Notícias Manual (Opcional)",
        help_text="Texto que será exibido no rodapé da TV, substituindo as notícias da API. Separe as notícias com ' | ' (barra vertical).",
        blank=True,
        null=True
    )
    newsdata_api_key = models.CharField(
        max_length=50,
        verbose_name="Chave API NewsData.io",
        help_text="Chave de acesso para buscar notícias externas (Ex: pub_...)",
        default='pub_9a838f4c10ea441382a5a65d67601949',
        blank=True,
        null=True
    )
    FONTE_NOTICIAS_CHOICES = (
        ('PORTAIS', 'UOL + g1 (metade de cada)'),
        ('NEWSDATA', 'NewsData.io (precisa de chave)'),
        ('MANUAL', 'Só o texto manual'),
    )
    EDITORIA_CHOICES = (
        ('geral', 'Notícias gerais'),
        ('parana', 'Paraná (g1 PR) + gerais do UOL'),
        ('economia', 'Economia'),
        ('carros', 'Carros'),
    )
    fonte_noticias = models.CharField(
        max_length=10, choices=FONTE_NOTICIAS_CHOICES, default='PORTAIS',
        verbose_name="Fonte das notícias da barra",
        help_text="O texto manual, quando preenchido, sempre tem prioridade.",
    )
    editoria_noticias = models.CharField(
        max_length=20, choices=EDITORIA_CHOICES, default='geral',
        verbose_name="Assunto das notícias",
    )
    noticias_por_intervalo = models.PositiveSmallIntegerField(
        default=2,
        verbose_name="Cards de notícia por intervalo",
        help_text="Quantas notícias (UOL/g1) aparecem em tela cheia depois dos veículos. 0 desliga os cards.",
    )
    weatherapi_key = models.CharField(
        max_length=64, blank=True, default='',
        verbose_name="Chave da WeatherAPI",
        help_text="weatherapi.com. Se vazio, usa a variável de ambiente WEATHERAPI_KEY.",
    )
    noticias_salvas = models.JSONField(default=list, blank=True, editable=False)
    noticias_atualizadas_em = models.DateTimeField(null=True, blank=True, editable=False)
    vitrine_ativa = models.BooleanField(
        default=True,
        verbose_name="Mostrar anúncios dos veículos entre os vídeos",
    )
    vitrine_por_intervalo = models.PositiveSmallIntegerField(
        default=3,
        verbose_name="Anúncios de veículos por intervalo",
        help_text="Quantos veículos aparecem em sequência entre um vídeo e outro.",
    )
    vitrine_segundos = models.PositiveSmallIntegerField(
        default=12,
        verbose_name="Segundos de cada anúncio",
    )
    noticias_segundos = models.PositiveSmallIntegerField(
        default=12,
        verbose_name="Segundos de cada card de notícia",
    )
    noticias_horarios = models.CharField(
        max_length=60, default='6', blank=True,
        verbose_name="Horários de busca das notícias",
        help_text="Horas do dia separadas por vírgula, no horário de Brasília. Ex.: 6, 12, 17. Vazio = não busca sozinho.",
    )
    noticias_cards_ativo = models.BooleanField(default=True, verbose_name="Mostrar cards de notícia em tela cheia")
    barra_ativa = models.BooleanField(default=True, verbose_name="Mostrar a barra de baixo (hora, clima, notícias)")
    barra_noticias_ativa = models.BooleanField(default=True, verbose_name="Mostrar as manchetes rolando na barra")
    qr_ativo = models.BooleanField(default=True, verbose_name="Mostrar QR code nos anúncios e notícias")
    clima_ativo = models.BooleanField(default=True, verbose_name="Mostrar o clima na barra")
    clima_cidade = models.CharField(
        max_length=80, default='São José dos Pinhais', blank=True,
        verbose_name="Cidade do clima",
        help_text="Nome da cidade como no mapa. Ex.: São José dos Pinhais, Curitiba.",
    )
    clima_minutos = models.PositiveSmallIntegerField(
        default=60,
        verbose_name="Atualizar o clima a cada (minutos)",
        help_text="Mínimo 15. Cada atualização é 1 chamada à WeatherAPI.",
    )
    DIA_SEMANA_CHOICES = (
        (0, 'Segunda'), (1, 'Terça'), (2, 'Quarta'), (3, 'Quinta'),
        (4, 'Sexta'), (5, 'Sábado'), (6, 'Domingo'),
    )
    vitrine_dia_semana = models.PositiveSmallIntegerField(
        choices=DIA_SEMANA_CHOICES, default=0,
        verbose_name="Dia da atualização automática dos anúncios",
    )
    vitrine_hora = models.PositiveSmallIntegerField(
        default=4,
        verbose_name="Hora da atualização automática dos anúncios",
        help_text="0 a 23, no horário de Brasília.",
    )
    vitrine_auto = models.BooleanField(
        default=True,
        verbose_name="Atualizar os anúncios sozinho toda semana",
    )
    tela_margem = models.DecimalField(
        max_digits=3, decimal_places=1, default=0,
        verbose_name="Margem da tela (%)",
        help_text="Para TVs que cortam as bordas (overscan). 0 a 10. O ?margem= na URL ainda vale para testar.",
    )
    last_updated = models.DateTimeField(
        auto_now=True,
        verbose_name="Última Atualização"
    )

    class Meta:
        verbose_name = "Configuração de Vídeo da TV"
        verbose_name_plural = "Configuração de Vídeo da TV"

    # Enforce Singleton Pattern
    def clean(self):
        if not self.pk and TVVideo.objects.exists():
            raise ValidationError('Só pode haver uma configuração de vídeo para a TV. Por favor, edite a existente.')

    def save(self, *args, **kwargs):
        # A data de atualização (last_updated) é automaticamente salva
        self.clean()
        super().save(*args, **kwargs)

    @classmethod
    def get_video(cls):
        # Retorna a única instância existente ou cria uma se não houver
        return cls.objects.first()

    def horas_noticias(self):
        """Horas (0-23) em que as notícias são buscadas, a partir do texto da configuração."""
        horas = set()
        for parte in (self.noticias_horarios or '').replace(';', ',').split(','):
            parte = parte.strip().lower().replace('h', '').split(':')[0]
            if parte.isdigit() and 0 <= int(parte) <= 23:
                horas.add(int(parte))
        return sorted(horas)

    def __str__(self):
        return self.titulo

class Banner(models.Model):
    titulo = models.CharField(max_length=100, verbose_name="Título da Novidade")
    imagem = models.ImageField(upload_to='banners/', verbose_name="Imagem do Banner (1200x400 recom.)")
    descricao = models.TextField(blank=True, null=True, verbose_name="Descrição Curta")
    link = models.URLField(blank=True, null=True, verbose_name="Link de Destino (Opcional)")
    
    ativo = models.BooleanField(default=True, verbose_name="Exibir no Portal?")
    ordem = models.IntegerField(default=0, help_text="Menor número aparece primeiro")
    data_criacao = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Banner de Novidade"
        verbose_name_plural = "Banners do Portal"
        ordering = ['ordem', '-data_criacao']

    def __str__(self):
        return self.titulo


class TVProgramacaoItem(models.Model):
    DIAS_SEMANA_CHOICES = (
        ('0', 'Segunda'),
        ('1', 'Terça'),
        ('2', 'Quarta'),
        ('3', 'Quinta'),
        ('4', 'Sexta'),
        ('5', 'Sábado'),
        ('6', 'Domingo'),
    )

    titulo = models.CharField(max_length=120, verbose_name="Título da Programação")
    video_url = models.URLField(
        verbose_name="URL do Vídeo",
        help_text="Aceita link embed de YouTube ou URL direta de mídia.",
        blank=True,
        null=True,
    )
    video_mp4 = models.FileField(
        upload_to='tv_videos/',
        storage=PublicMediaStorage(),
        verbose_name="Upload de Vídeo MP4",
        blank=True,
        null=True,
    )
    manual_news_ticker = models.TextField(
        verbose_name="Ticker Manual do Item (Opcional)",
        help_text="Se preenchido, substitui o ticker padrão enquanto este item estiver no ar.",
        blank=True,
        null=True,
    )
    ativo = models.BooleanField(default=True, verbose_name="Ativo?")
    ordem = models.PositiveIntegerField(default=0, verbose_name="Ordem de Prioridade")

    dias_semana = models.CharField(
        max_length=20,
        default='0,1,2,3,4,5,6',
        verbose_name="Dias da Semana",
        help_text="Informe os números separados por vírgula: 0=Seg, 1=Ter, 2=Qua, 3=Qui, 4=Sex, 5=Sáb, 6=Dom.",
    )
    horario_inicio = models.TimeField(null=True, blank=True, verbose_name="Horário de Início")
    horario_fim = models.TimeField(null=True, blank=True, verbose_name="Horário de Fim")
    data_inicio = models.DateField(null=True, blank=True, verbose_name="Data Início")
    data_fim = models.DateField(null=True, blank=True, verbose_name="Data Fim")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Item da Programação de TV"
        verbose_name_plural = "Programação da TV"
        ordering = ['ordem', 'id']

    def clean(self):
        super().clean()

        if not self.video_url and not self.video_mp4:
            raise ValidationError("Informe uma URL de vídeo ou faça upload de um MP4.")

        if self.data_inicio and self.data_fim and self.data_fim < self.data_inicio:
            raise ValidationError("A data final não pode ser menor que a data inicial.")

        dias = [d.strip() for d in (self.dias_semana or '').split(',') if d.strip()]
        if not dias:
            raise ValidationError("Informe ao menos um dia da semana.")
        if any(d not in {'0', '1', '2', '3', '4', '5', '6'} for d in dias):
            raise ValidationError("Dias da semana inválidos. Use somente valores de 0 a 6.")

    def dias_semana_legivel(self):
        mapa = dict(self.DIAS_SEMANA_CHOICES)
        dias = [d.strip() for d in (self.dias_semana or '').split(',') if d.strip()]
        return ', '.join(mapa.get(d, d) for d in dias)

    def __str__(self):
        return f"{self.titulo} ({'Ativo' if self.ativo else 'Inativo'})"


class TVAnuncioVeiculo(models.Model):
    """
    Texto do anúncio de um veículo do pátio para a TV da loja.

    Gerado pelo Gemini a partir dos dados raspados do site (VeiculoAnuncio) e
    guardado aqui para a TV não chamar a IA a cada exibição. `hash_dados`
    guarda a "impressão digital" dos dados usados: só gera de novo quando o
    veículo muda no site (preço, km, fotos, opcionais...).
    """

    veiculo = models.OneToOneField(
        'marketing_ia.VeiculoAnuncio',
        on_delete=models.CASCADE,
        related_name='anuncio_tv',
    )
    nome = models.CharField(max_length=80, blank=True, verbose_name="Nome curto (ex: Honda Civic)")
    versao = models.CharField(max_length=120, blank=True, verbose_name="Versão")
    chamada = models.CharField(max_length=140, blank=True, verbose_name="Chamada")
    destaques = models.JSONField(default=list, blank=True, verbose_name="Destaques (até 3)")
    qr_svg = models.TextField(blank=True, editable=False)

    exibir_na_tv = models.BooleanField(default=True, verbose_name="Mostrar na TV")
    gerado_por_ia = models.BooleanField(default=False, editable=False)
    modelo_ia = models.CharField(max_length=60, blank=True, editable=False)
    hash_dados = models.CharField(max_length=64, blank=True, editable=False)
    gerado_em = models.DateTimeField(null=True, blank=True, editable=False)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Anúncio de veículo na TV"
        verbose_name_plural = "Anúncios de veículos na TV"
        ordering = ['-veiculo__atualizado_em']

    def __str__(self):
        return self.nome or str(self.veiculo)


class TVVitrineExecucao(models.Model):
    """
    Uma rodada da atualização dos anúncios da TV (cron de segunda ou botão
    "Atualizar agora"). Guarda o andamento no banco para a Gestão da TV mostrar
    o progresso de qualquer processo/worker.
    """

    STATUS_CHOICES = (
        ('RODANDO', 'Rodando'),
        ('CONCLUIDO', 'Concluído'),
        ('ERRO', 'Erro'),
    )
    ORIGEM_CHOICES = (
        ('BOTAO', 'Botão na Gestão da TV'),
        ('CRON', 'Rotina de segunda-feira'),
    )
    # Sem notícia por esse tempo, consideramos que o processo morreu
    # (ex.: o servidor reiniciou no meio).
    MINUTOS_SEM_SINAL = 10

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='RODANDO')
    origem = models.CharField(max_length=10, choices=ORIGEM_CHOICES, default='BOTAO')
    iniciado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    etapa = models.CharField(max_length=200, blank=True)
    total = models.PositiveIntegerField(default=0)
    feito = models.PositiveIntegerField(default=0)
    gerados = models.PositiveIntegerField(default=0)
    padrao = models.PositiveIntegerField(default=0)
    mantidos = models.PositiveIntegerField(default=0)
    erros = models.JSONField(default=list, blank=True)
    sincronizacao = models.JSONField(default=dict, blank=True)
    iniciado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    concluido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Atualização dos anúncios da TV"
        verbose_name_plural = "Atualizações dos anúncios da TV"
        ordering = ['-iniciado_em']

    @property
    def parado(self):
        from django.utils import timezone
        from datetime import timedelta

        return (
            self.status == 'RODANDO'
            and self.atualizado_em < timezone.now() - timedelta(minutes=self.MINUTOS_SEM_SINAL)
        )

    @property
    def em_andamento(self):
        return self.status == 'RODANDO' and not self.parado

    @property
    def percentual(self):
        return int(self.feito * 100 / self.total) if self.total else 0

    def __str__(self):
        return f"{self.get_origem_display()} em {self.iniciado_em:%d/%m/%Y %H:%M} ({self.get_status_display()})"
