from django.test import TestCase
from django.utils import timezone
from datetime import datetime

from .models import TVProgramacaoItem
from .services import get_tv_programacao_ativa, get_tv_programacao_ativa_lista


class TVProgramacaoServiceTests(TestCase):
    def test_retorna_item_ativo_por_ordem(self):
        TVProgramacaoItem.objects.create(
            titulo="Item 2",
            video_url="https://example.com/2.mp4",
            ordem=2,
            dias_semana='0,1,2,3,4,5,6',
        )
        esperado = TVProgramacaoItem.objects.create(
            titulo="Item 1",
            video_url="https://example.com/1.mp4",
            ordem=1,
            dias_semana='0,1,2,3,4,5,6',
        )

        agora = timezone.make_aware(datetime(2026, 5, 27, 10, 0, 0))
        atual = get_tv_programacao_ativa(agora)

        self.assertEqual(atual.id, esperado.id)

    def test_lista_ativa_respeita_ordem(self):
        primeiro = TVProgramacaoItem.objects.create(
            titulo="Primeiro",
            video_url="https://example.com/primeiro.mp4",
            ordem=1,
            dias_semana='0,1,2,3,4,5,6',
        )
        segundo = TVProgramacaoItem.objects.create(
            titulo="Segundo",
            video_url="https://example.com/segundo.mp4",
            ordem=2,
            dias_semana='0,1,2,3,4,5,6',
        )

        agora = timezone.make_aware(datetime(2026, 5, 27, 10, 0, 0))
        ativos = get_tv_programacao_ativa_lista(agora)

        self.assertEqual([item.id for item in ativos], [primeiro.id, segundo.id])

    def test_respeita_janela_horario_cruzando_meia_noite(self):
        item = TVProgramacaoItem.objects.create(
            titulo="Madrugada",
            video_url="https://example.com/madrugada.mp4",
            horario_inicio=datetime.strptime("22:00", "%H:%M").time(),
            horario_fim=datetime.strptime("02:00", "%H:%M").time(),
            dias_semana='0,1,2,3,4,5,6',
            ordem=0,
        )

        agora = timezone.make_aware(datetime(2026, 5, 27, 23, 30, 0))
        atual = get_tv_programacao_ativa(agora)

        self.assertEqual(atual.id, item.id)


from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from marketing_ia.models import VeiculoAnuncio

from .models import TVAnuncioVeiculo, TVVideo
from . import vitrine
from .tv_externos import montar_ticker, obter_clima


def _veiculo(**extra):
    dados = dict(
        external_id='437260',
        url='https://www.spagimotors.com.br/carros/honda/civic/id-437260',
        tipo='CARRO',
        marca='Honda',
        modelo='Civic',
        titulo='EXL 2.0 Flex Automático',
        preco=Decimal('109900'),
        ano='2019/2019',
        km='58.000',
        cor='Prata',
        cambio='Automático',
        opcionais=['Ar condicionado', 'Bancos de couro'],
        aceita_troca=True,
        foto_principal_url='https://cdn.example.com/veiculos/437260/1.jpg',
        fotos_urls=['https://cdn.example.com/veiculos/437260/1.jpg', 'https://cdn.example.com/veiculos/437260/2.jpg'],
    )
    dados.update(extra)
    return VeiculoAnuncio.objects.create(**dados)


TEXTO_IA = {
    'nome': 'Honda Civic',
    'versao': 'EXL 2.0 Flex Automático',
    'chamada': 'Sedã completo e pronto para a família.',
    'destaques': ['Bancos de couro', 'Ar condicionado', 'Aceita troca', 'Item a mais'],
}


class TVVitrineTests(TestCase):
    def setUp(self):
        cache.clear()

    @mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste'))
    def test_so_chama_ia_quando_o_veiculo_muda(self, gerar):
        veiculo = _veiculo()

        self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'gerado')
        self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'mantido')
        self.assertEqual(gerar.call_count, 1)

        veiculo.preco = Decimal('104900')
        veiculo.save()
        self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'gerado')
        self.assertEqual(gerar.call_count, 2)

        anuncio = TVAnuncioVeiculo.objects.get(veiculo=veiculo)
        self.assertEqual(anuncio.chamada, 'Sedã completo e pronto para a família')  # sem ponto final
        self.assertEqual(len(anuncio.destaques), 3)
        self.assertTrue(anuncio.gerado_por_ia)

    @mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste'))
    def test_hash_estavel_ao_recarregar_do_banco(self, gerar):
        veiculo = _veiculo()
        vitrine.atualizar_anuncio(veiculo)
        recarregado = VeiculoAnuncio.objects.get(pk=veiculo.pk)
        self.assertEqual(vitrine.atualizar_anuncio(recarregado), 'mantido')
        gerar.assert_called_once()

    def test_falha_da_ia_nao_apaga_texto_bom(self):
        veiculo = _veiculo()
        with mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste')):
            vitrine.atualizar_anuncio(veiculo)
        veiculo.km = '60.000'
        veiculo.save()
        with mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(None, None)):
            self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'mantido')
        anuncio = TVAnuncioVeiculo.objects.get(veiculo=veiculo)
        self.assertEqual(anuncio.chamada, 'Sedã completo e pronto para a família')
        # Hash antigo continua: a próxima rotina tenta a IA de novo.
        self.assertNotEqual(anuncio.hash_dados, vitrine.calcular_hash(veiculo))

    def test_sem_ia_usa_texto_padrao_e_tenta_de_novo_depois(self):
        veiculo = _veiculo()
        with mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(None, None)):
            self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'padrao')
        anuncio = TVAnuncioVeiculo.objects.get(veiculo=veiculo)
        self.assertEqual(anuncio.nome, 'Honda Civic')
        self.assertIn('Aceita troca', anuncio.destaques)
        self.assertFalse(anuncio.gerado_por_ia)

        with mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste')) as gerar:
            self.assertEqual(vitrine.atualizar_anuncio(veiculo), 'gerado')
            gerar.assert_called_once()

    @mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste'))
    def test_slides_so_com_veiculos_ativos_e_visiveis(self, _gerar):
        ativo = _veiculo()
        vendido = _veiculo(external_id='1', url='https://x/id-1', ativo=False)
        oculto = _veiculo(external_id='2', url='https://x/id-2')
        for v in (ativo, vendido, oculto):
            vitrine.atualizar_anuncio(v)
        TVAnuncioVeiculo.objects.filter(veiculo=oculto).update(exibir_na_tv=False)

        slides = vitrine.slides_da_vitrine()

        self.assertEqual([s['id'] for s in slides], [f'v{ativo.pk}'])
        self.assertEqual(slides[0]['preco'], 'R$ 109.900')
        self.assertEqual(slides[0]['specs'], ['2019/2019', '58.000 km', 'Automático', 'Prata'])
        self.assertEqual(len(slides[0]['fotos']), 2)

    def test_ticker_manual_tem_prioridade(self):
        config = TVVideo(fonte_noticias='PORTAIS')
        with mock.patch('leadge.tv_externos.atualizar_noticias') as portais:
            self.assertEqual(
                [n['texto'] for n in montar_ticker('Feirão | Garantia de 1 ano | ', config)],
                ['Feirão', 'Garantia de 1 ano'],
            )
            portais.assert_not_called()

    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_clima_sem_chave_nao_chama_api(self):
        with mock.patch('leadge.tv_externos.requests.get') as get:
            self.assertEqual(obter_clima(), {})
            get.assert_not_called()

    @override_settings(GOOGLE_MAPS_API_KEY='chave-google-secreta')
    def test_clima_e_cacheado(self):
        resposta = mock.Mock()
        resposta.json.return_value = {'temperature': {'degrees': 23.4}, 'weatherCondition': {'type': 'PARTLY_CLOUDY'}}
        with mock.patch('leadge.tv_externos.requests.get', return_value=resposta) as get:
            self.assertEqual(obter_clima()['temperatura'], 23)
            obter_clima()
            get.assert_called_once()


@override_settings(GOOGLE_MAPS_API_KEY='chave-google-secreta')
class TVPaginaTests(TestCase):
    def setUp(self):
        cache.clear()
        cache.set('tv:clima', {}, 60)
        TVVideo.objects.create(
            video_url='https://example.com/promo.mp4',
            titulo='Promo',
            newsdata_api_key='pub_chave_secreta',
            weatherapi_key='weather_chave_secreta',
            manual_news_ticker='Feirão de fim de ano',
        )

    def test_pagina_nao_expoe_chaves(self):
        resposta = self.client.get(reverse('tv_video_display'))
        self.assertEqual(resposta.status_code, 200)
        html = resposta.content.decode()
        self.assertNotIn('chave-google-secreta', html)
        self.assertNotIn('pub_chave_secreta', html)
        self.assertNotIn('weather_chave_secreta', html)
        self.assertNotIn('location.reload(true)', html)
        self.assertIn('fim de ano', html)

    def test_estado_responde_304_quando_nada_mudou(self):
        url = reverse('tv_estado')
        primeira = self.client.get(url)
        self.assertEqual(primeira.status_code, 200)
        etag = primeira['ETag']
        self.assertEqual(etag, f'"{primeira.json()["versao"]}"')

        segunda = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(segunda.status_code, 304)
        self.assertEqual(segunda.content, b'')

        TVVideo.objects.update(manual_news_ticker='Nova promoção')
        terceira = self.client.get(url, HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(terceira.status_code, 200)
        self.assertEqual(terceira.json()['ticker'], [{'texto': 'Nova promoção', 'fonte': ''}])


from datetime import timedelta

from django.contrib.auth import get_user_model

from .models import TVVitrineExecucao


class TVVitrineProgressoTests(TestCase):
    def test_nao_inicia_duas_ao_mesmo_tempo_e_libera_a_que_parou(self):
        primeira = vitrine.iniciar_execucao()
        self.assertIsNotNone(primeira)
        self.assertIsNone(vitrine.iniciar_execucao())

        TVVitrineExecucao.objects.filter(pk=primeira.pk).update(
            atualizado_em=timezone.now() - timedelta(minutes=30)
        )
        segunda = vitrine.iniciar_execucao()
        self.assertIsNotNone(segunda)
        primeira.refresh_from_db()
        self.assertEqual(primeira.status, 'ERRO')

    def test_registra_andamento_e_avisos_por_veiculo(self):
        _veiculo()
        _veiculo(external_id='2', url='https://x/id-2', marca='Jeep', modelo='Compass')
        execucao = vitrine.iniciar_execucao()
        respostas = [(TEXTO_IA, 'gemini-teste'), (None, None)]
        with mock.patch('leadge.vitrine.gerar_texto_ia', side_effect=respostas):
            vitrine.atualizar_vitrine(sincronizar=False, execucao=execucao)

        execucao.refresh_from_db()
        self.assertEqual(execucao.status, 'CONCLUIDO')
        self.assertEqual((execucao.feito, execucao.total), (2, 2))
        self.assertEqual((execucao.gerados, execucao.padrao), (1, 1))
        self.assertEqual(len(execucao.erros), 1)
        self.assertIsNotNone(execucao.concluido_em)

    def test_site_fora_do_ar_aparece_como_aviso_e_segue(self):
        _veiculo()
        execucao = vitrine.iniciar_execucao()
        with mock.patch('marketing_ia.services.sincronizar_estoque', side_effect=RuntimeError('timeout')), \
                mock.patch('leadge.vitrine.gerar_texto_ia', return_value=(TEXTO_IA, 'gemini-teste')):
            vitrine.atualizar_vitrine(sincronizar=True, execucao=execucao)
        execucao.refresh_from_db()
        self.assertEqual(execucao.status, 'CONCLUIDO')
        self.assertEqual(execucao.gerados, 1)
        self.assertIn('site', execucao.erros[0]['erro'])

    def test_endpoint_de_progresso(self):
        admin = get_user_model().objects.create_superuser('adm', 'adm@x.local', 'x')
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse('tv_vitrine_progresso')).json(), {'existe': False})
        vitrine.iniciar_execucao(usuario=admin)
        dados = self.client.get(reverse('tv_vitrine_progresso')).json()
        self.assertTrue(dados['em_andamento'])
        self.assertEqual(dados['status'], 'RODANDO')



RSS_UOL = (
    '<rss><channel><title>UOL</title>'
    '<item><title>Manchete UOL um</title><pubDate>S\u00e1b, 05 Dez 2026 15:43:26 -0300</pubDate>'
    '<description>&lt;img src="https://conteudo.imguol.com.br/c/x/foto_v2_142x100.jpg"&gt; Resumo do UOL</description>'
    '<link>https://noticias.uol.com.br/um.htm</link></item>'
    '<item><title>Manchete UOL dois &amp; tr\u00eas</title></item>'
    '</channel></rss>'
).encode('iso-8859-1')
RSS_G1 = (
    "<?xml version='1.0' encoding='UTF-8'?><rss xmlns:media='http://search.yahoo.com/mrss/' xmlns:atom='http://www.w3.org/2005/Atom'><channel>"
    '<item><title>Manchete g1 um</title><atom:subtitle>Linha fina do g1</atom:subtitle>'
    '<media:content url="https://s2-g1.glbimg.com/foto.jpg" medium="image"/>'
    '<pubDate>Sat, 05 Dec 2026 18:38:37 -0000</pubDate><link>https://g1.globo.com/um.ghtml</link></item>'
    '<item><title>Manchete g1 dois</title></item>'
    '<item><title>Manchete g1 tr\u00eas</title></item>'
    '</channel></rss>'
).encode('utf-8')


def _resposta(conteudo, content_type):
    r = mock.Mock()
    r.content = conteudo
    r.headers = {'Content-Type': content_type}
    r.raise_for_status.return_value = None
    return r


class TVNoticiasPortaisTests(TestCase):
    def setUp(self):
        cache.clear()
        self.config = TVVideo.objects.create(video_url='https://example.com/v.mp4', fonte_noticias='PORTAIS')

    def _get(self, url, **kwargs):
        if 'uol' in url:
            return _resposta(RSS_UOL, 'text/xml;charset=ISO-8859-1')
        return _resposta(RSS_G1, 'application/xml; charset=UTF-8')

    def test_metade_de_cada_intercaladas(self):
        from .tv_externos import atualizar_noticias

        with mock.patch('leadge.tv_externos.requests.get', side_effect=self._get):
            self.assertEqual(atualizar_noticias(self.config), 5)
        self.config.refresh_from_db()
        self.assertEqual(
            [(n['fonte'], n['texto']) for n in self.config.noticias_salvas],
            [
                ('UOL', 'Manchete UOL um'), ('g1', 'Manchete g1 um'),
                ('UOL', 'Manchete UOL dois & três'), ('g1', 'Manchete g1 dois'),
                ('g1', 'Manchete g1 três'),
            ],
        )
        self.assertIsNotNone(self.config.noticias_atualizadas_em)

    def test_falha_nos_dois_mantem_as_antigas(self):
        from .tv_externos import atualizar_noticias

        antigas = [{'texto': 'Antiga', 'fonte': 'g1'}]
        TVVideo.objects.filter(pk=self.config.pk).update(noticias_salvas=antigas)
        self.config.refresh_from_db()
        with mock.patch('leadge.tv_externos.requests.get', side_effect=RuntimeError('sem rede')):
            self.assertIsNone(atualizar_noticias(self.config))
        self.config.refresh_from_db()
        self.assertEqual(self.config.noticias_salvas, antigas)

    def test_tv_busca_sozinha_so_quando_venceu(self):
        with mock.patch('leadge.tv_externos.requests.get', side_effect=self._get) as get:
            ticker = montar_ticker('', self.config)
            self.assertEqual(len(ticker), 5)
            self.assertEqual(get.call_count, 2)  # UOL + g1
            cache.clear()
            montar_ticker('', TVVideo.objects.get(pk=self.config.pk))
            self.assertEqual(get.call_count, 2)  # ainda válidas: não busca de novo


    def test_card_de_noticia_tem_foto_resumo_e_data(self):
        from .tv_externos import atualizar_noticias, cards_de_noticias

        with mock.patch('leadge.tv_externos.requests.get', side_effect=self._get):
            atualizar_noticias(self.config)
        cards = cards_de_noticias(self.config)
        uol, g1 = cards[0], cards[1]
        self.assertEqual(uol['imagem'], 'https://conteudo.imguol.com.br/c/x/foto_v2_1024x576.jpg')
        self.assertEqual(uol['resumo'], 'Resumo do UOL')
        self.assertEqual(uol['publicado'], '2026-12-05T15:43:26-03:00')
        self.assertEqual(g1['imagem'], 'https://s2-g1.glbimg.com/foto.jpg')
        self.assertEqual(g1['resumo'], 'Linha fina do g1')
        self.assertTrue(g1['qr'].startswith('<svg'))
        # A barra recebe só texto e fonte.
        self.assertEqual(montar_ticker('', self.config)[1], {'texto': 'Manchete g1 um', 'fonte': 'g1'})

        TVVideo.objects.filter(pk=self.config.pk).update(noticias_por_intervalo=0)
        self.config.refresh_from_db()
        self.assertEqual(cards_de_noticias(self.config), [])


class TVClimaWeatherAPITests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_usa_weatherapi_com_maxima_minima_e_chuva(self):
        config = TVVideo(weatherapi_key='chave-weather')
        resposta = mock.Mock()
        resposta.json.return_value = {
            'current': {'temp_c': 22.6, 'is_day': 1, 'condition': {'text': 'parcialmente nublado', 'code': 1003}},
            'forecast': {'forecastday': [{'day': {'maxtemp_c': 27.2, 'mintemp_c': 15.8, 'daily_chance_of_rain': 40}}]},
        }
        with mock.patch('leadge.tv_externos.requests.get', return_value=resposta) as get:
            clima = obter_clima(config)
            obter_clima(config)
        get.assert_called_once()
        self.assertIn('weatherapi.com', get.call_args[0][0])
        self.assertEqual(
            clima,
            {'cidade': 'São José dos Pinhais', 'temperatura': 23, 'descricao': 'Parcialmente nublado',
             'icone': 'sol-nuvem', 'maxima': 27, 'minima': 16, 'chuva': 40, 'credito': 'Dados: WeatherAPI.com'},
        )

    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_cidade_configurada_e_clima_desligado(self):
        config = TVVideo(weatherapi_key='chave', clima_cidade='Curitiba', clima_minutos=30)
        resposta = mock.Mock()
        resposta.json.return_value = {'current': {'temp_c': 20, 'condition': {'code': 1000}}, 'forecast': {'forecastday': [{}]}}
        with mock.patch('leadge.tv_externos.requests.get', return_value=resposta) as get:
            clima = obter_clima(config)
        self.assertEqual(get.call_args[1]['params']['q'], 'Curitiba, Brazil')
        self.assertEqual(clima['cidade'], 'Curitiba')

        config.clima_ativo = False
        with mock.patch('leadge.tv_externos.requests.get') as get:
            self.assertEqual(obter_clima(config), {})
        get.assert_not_called()


from zoneinfo import ZoneInfo

from .forms import TVVideoForm
from .models import TVVitrineExecucao
from .tv_agenda import hora_da_vitrine, hora_das_noticias, proxima_vitrine
from .tv_estado import montar_estado, obter_config

BRASILIA = ZoneInfo('America/Sao_Paulo')


class TVConfiguracaoCentralTests(TestCase):
    def setUp(self):
        cache.clear()
        self.config = obter_config()

    def test_horas_das_noticias_aceita_formatos_comuns(self):
        self.config.noticias_horarios = '6h, 12:00; 17, 99, x'
        self.assertEqual(self.config.horas_noticias(), [6, 12, 17])

    def test_agenda_das_noticias_respeita_horario_de_brasilia(self):
        self.config.noticias_horarios = '6, 17'
        self.config.noticias_atualizadas_em = None
        as_6 = datetime(2026, 12, 7, 6, 2, tzinfo=BRASILIA)
        as_9 = datetime(2026, 12, 7, 9, 2, tzinfo=BRASILIA)
        self.assertTrue(hora_das_noticias(self.config, as_6))
        self.assertFalse(hora_das_noticias(self.config, as_9))
        # Já buscou há 10 minutos: não repete.
        self.config.noticias_atualizadas_em = datetime(2026, 12, 7, 5, 52, tzinfo=BRASILIA)
        self.assertFalse(hora_das_noticias(self.config, as_6))

    def test_agenda_da_vitrine_no_dia_e_hora_escolhidos(self):
        self.config.vitrine_dia_semana = 2   # quarta
        self.config.vitrine_hora = 5
        quarta_5 = datetime(2026, 12, 9, 5, 2, tzinfo=BRASILIA)
        self.assertTrue(hora_da_vitrine(self.config, quarta_5))
        self.assertFalse(hora_da_vitrine(self.config, datetime(2026, 12, 8, 5, 2, tzinfo=BRASILIA)))
        self.config.vitrine_auto = False
        self.assertFalse(hora_da_vitrine(self.config, quarta_5))
        self.config.vitrine_auto = True
        # Já rodou pelo cron nas últimas 6 horas: não roda de novo.
        agora = timezone.localtime()
        self.config.vitrine_dia_semana, self.config.vitrine_hora = agora.weekday(), agora.hour
        self.assertTrue(hora_da_vitrine(self.config, agora))
        TVVitrineExecucao.objects.create(origem='CRON', status='OK')
        self.assertFalse(hora_da_vitrine(self.config, agora))
        # Quarta às 6h já passou das 5h: a próxima é na quarta seguinte.
        self.config.vitrine_dia_semana, self.config.vitrine_hora = 2, 5
        self.assertEqual(proxima_vitrine(self.config, datetime(2026, 12, 9, 6, 0, tzinfo=BRASILIA)).day, 16)
        self.assertEqual(proxima_vitrine(self.config, datetime(2026, 12, 9, 4, 0, tzinfo=BRASILIA)).day, 9)

    def test_liga_desliga_refletem_no_estado_da_tv(self):
        TVVideo.objects.filter(pk=self.config.pk).update(
            barra_ativa=False, noticias_cards_ativo=False, clima_ativo=True,
            noticias_salvas=[{'texto': 'Manchete', 'fonte': 'g1', 'link': 'https://g1.globo.com/x', 'qr': '<svg/>'}],
            noticias_atualizadas_em=timezone.now(), tela_margem=Decimal('2.5'), noticias_segundos=15,
        )
        with mock.patch('leadge.tv_estado.obter_clima') as clima:
            estado = montar_estado()
        clima.assert_not_called()
        self.assertEqual(estado['ticker'], [])
        self.assertEqual(estado['noticias'], [])
        self.assertFalse(estado['config']['barra'])
        self.assertEqual(estado['config']['noticias_por_intervalo'], 0)
        self.assertEqual(estado['config']['margem'], 2.5)
        self.assertEqual(estado['config']['noticias_segundos'], 15)

    def test_formulario_valida_horarios_e_limites(self):
        dados = {
            'titulo': 'TV', 'video_url': 'https://example.com/v.mp4', 'fonte_noticias': 'PORTAIS',
            'editoria_noticias': 'geral', 'noticias_por_intervalo': 2, 'vitrine_por_intervalo': 3,
            'vitrine_segundos': 12, 'noticias_segundos': 12, 'noticias_horarios': '17, 6h, 6',
            'clima_cidade': 'Curitiba', 'clima_minutos': 30, 'vitrine_dia_semana': 0, 'vitrine_hora': 4,
            'tela_margem': '0',
        }
        form = TVVideoForm(data=dados, instance=self.config)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['noticias_horarios'], '6, 17')

        ruim = TVVideoForm(data={**dados, 'noticias_horarios': '25', 'clima_minutos': 5, 'vitrine_hora': 30, 'tela_margem': '12'}, instance=self.config)
        self.assertFalse(ruim.is_valid())
        self.assertEqual(set(ruim.errors), {'noticias_horarios', 'clima_minutos', 'vitrine_hora', 'tela_margem'})


class TVClimaFalhaTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(GOOGLE_MAPS_API_KEY='chave-google')
    def test_weatherapi_falha_cai_no_google_sem_logar_a_chave(self):
        import requests as req

        erro = req.HTTPError('429 Client Error for url: https://api.weatherapi.com/v1/forecast.json?key=SEGREDO')
        erro.response = mock.Mock(status_code=429)
        google = {'cidade': 'São José dos Pinhais', 'temperatura': 20}
        with mock.patch('leadge.tv_externos._clima_weatherapi', side_effect=erro), \
                mock.patch('leadge.tv_externos._clima_google', return_value=google), \
                self.assertLogs('leadge.tv_externos', level='WARNING') as logs:
            self.assertEqual(obter_clima(TVVideo(weatherapi_key='SEGREDO')), google)
        self.assertNotIn('SEGREDO', ' '.join(logs.output))
        self.assertIn('HTTP 429', ' '.join(logs.output))
