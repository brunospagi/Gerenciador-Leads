"""
Clima e notícias da TV buscados pelo servidor, com cache.

Antes a própria TV chamava o Google Weather e a NewsData.io a cada recarga
(com as chaves expostas na página). Agora o servidor busca no máximo uma vez
por hora e entrega para todas as TVs junto do estado.
"""
import html
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import timedelta

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)

CIDADE = "São José dos Pinhais"
LATITUDE = -25.5358
LONGITUDE = -49.2046

CACHE_OK = 60 * 60          # 1 hora
CACHE_FALHA = 15 * 60       # tenta de novo em 15 min se a API falhar

CONDICOES = {
    'CLEAR': ('Céu limpo', 'sol'),
    'MOSTLY_CLEAR': ('Quase limpo', 'sol'),
    'PARTLY_CLOUDY': ('Parcialmente nublado', 'sol-nuvem'),
    'MOSTLY_CLOUDY': ('Nublado', 'nuvem'),
    'CLOUDY': ('Nublado', 'nuvem'),
    'OVERCAST': ('Encoberto', 'nuvem'),
    'LIGHT_RAIN': ('Chuva fraca', 'chuva'),
    'RAIN': ('Chuva', 'chuva'),
    'SCATTERED_SHOWERS': ('Pancadas de chuva', 'chuva'),
    'HEAVY_RAIN': ('Chuva forte', 'chuva'),
    'THUNDERSTORM': ('Tempestade', 'raio'),
    'FOG': ('Neblina', 'nevoa'),
    'HAZE': ('Névoa', 'nevoa'),
    'WINDY': ('Ventania', 'vento'),
}


def _icone_weatherapi(codigo, dia=True):
    if codigo == 1000:
        return 'sol' if dia else 'nuvem'
    if codigo == 1003:
        return 'sol-nuvem'
    if codigo in (1006, 1009):
        return 'nuvem'
    if codigo in (1030, 1135, 1147):
        return 'nevoa'
    if codigo in (1087, 1273, 1276, 1279, 1282):
        return 'raio'
    if 1063 <= codigo <= 1264:
        return 'chuva'
    return 'nuvem'


def _consulta_cidade(cidade):
    """Texto de busca da WeatherAPI: a cidade padrão vai por coordenada (mais exata)."""
    cidade = (cidade or '').strip()
    if not cidade or cidade.lower() == CIDADE.lower():
        return f'{LATITUDE},{LONGITUDE}', CIDADE
    return f'{cidade}, Brazil', cidade


def _clima_weatherapi(chave, cidade=''):
    """Uma chamada (previsão de 1 dia) traz o tempo agora e máxima/mínima/chuva do dia."""
    consulta, nome = _consulta_cidade(cidade)
    resposta = requests.get(
        'https://api.weatherapi.com/v1/forecast.json',
        params={'key': chave, 'q': consulta, 'days': 1, 'lang': 'pt', 'aqi': 'no', 'alerts': 'no'},
        timeout=8,
    )
    resposta.raise_for_status()
    dados = resposta.json()
    atual = dados.get('current') or {}
    condicao = atual.get('condition') or {}
    dias = (dados.get('forecast') or {}).get('forecastday') or [{}]
    dia = dias[0].get('day') or {}

    def inteiro(valor):
        return round(valor) if isinstance(valor, (int, float)) else None

    return {
        'cidade': nome,
        'temperatura': round(atual.get('temp_c')),
        'descricao': (condicao.get('text') or '').strip().capitalize(),
        'icone': _icone_weatherapi(condicao.get('code'), bool(atual.get('is_day', 1))),
        'maxima': inteiro(dia.get('maxtemp_c')),
        'minima': inteiro(dia.get('mintemp_c')),
        'chuva': inteiro(dia.get('daily_chance_of_rain')),
        'credito': 'Dados: WeatherAPI.com',
    }


def _clima_google(chave):
    resposta = requests.get(
        'https://weather.googleapis.com/v1/currentConditions:lookup',
        params={'location.latitude': LATITUDE, 'location.longitude': LONGITUDE, 'languageCode': 'pt-BR'},
        headers={'X-Goog-Api-Key': chave},
        timeout=8,
    )
    resposta.raise_for_status()
    bruto = resposta.json()
    codigo = (bruto.get('weatherCondition') or {}).get('type', '')
    descricao, icone = CONDICOES.get(codigo, ('', 'sol-nuvem'))
    return {
        'cidade': CIDADE,
        'temperatura': round((bruto.get('temperature') or {}).get('degrees')),
        'descricao': descricao,
        'icone': icone,
    }


def obter_clima(config=None):
    """
    Clima atual, cacheado pelo tempo escolhido na configuração (padrão 1 hora).
    Usa a WeatherAPI (chave da configuração da TV ou WEATHERAPI_KEY); sem ela,
    cai no Google Weather se houver chave. Desligado na configuração, não busca nada.
    """
    if config is not None and not getattr(config, 'clima_ativo', True):
        return {}
    cidade = (getattr(config, 'clima_cidade', '') or '').strip()
    minutos = max(int(getattr(config, 'clima_minutos', 0) or 60), 15)
    # A cidade entra na chave: trocar a cidade na configuração busca de novo na hora,
    # em todos os workers (o cache local é por processo).
    chave_cache = 'tv:clima' if not cidade or cidade.lower() == CIDADE.lower() else f'tv:clima:{cidade.lower()}'
    dados = cache.get(chave_cache)
    if dados is not None:
        return dados

    chave_weatherapi = (
        (getattr(config, 'weatherapi_key', '') or '').strip()
        or (getattr(settings, 'WEATHERAPI_KEY', '') or os.getenv('WEATHERAPI_KEY', '') or '').strip()
    )
    chave_google = (getattr(settings, 'GOOGLE_MAPS_API_KEY', '') or '').strip()
    fontes = []
    if chave_weatherapi:
        fontes.append(('WeatherAPI', lambda: _clima_weatherapi(chave_weatherapi, cidade)))
    if chave_google:
        fontes.append(('Google', lambda: _clima_google(chave_google)))

    dados = {}
    for nome, buscar in fontes:
        try:
            dados = buscar() or {}
        except Exception as exc:
            # Só o tipo e o status HTTP: a mensagem do requests traz a URL, e a URL traz a chave.
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            logger.warning('TV: falha ao buscar clima (%s): %s%s', nome, type(exc).__name__, f' HTTP {status}' if status else '')
            dados = {}
        if dados:
            break
    cache.set(chave_cache, dados, minutos * 60 if dados else CACHE_FALHA)
    return dados


def obter_noticias(api_key):
    """Lista de manchetes da NewsData.io (cacheada). Lista vazia se não houver."""
    api_key = (api_key or '').strip()
    if not api_key:
        return []
    chave_cache = 'tv:noticias'
    dados = cache.get(chave_cache)
    if dados is not None:
        return dados

    try:
        resposta = requests.get(
            'https://newsdata.io/api/1/latest',
            # Mesma busca usada antes na página da TV (notícias da RPC).
            params={'apikey': api_key, 'q': 'rpc', 'language': 'pt', 'country': 'br'},
            timeout=8,
        )
        resposta.raise_for_status()
        resultados = resposta.json().get('results') or []
        dados = []
        for item in resultados:
            titulo = (item.get('title') or '').strip()
            if titulo and titulo not in dados:
                dados.append(titulo)
            if len(dados) >= 10:
                break
        cache.set(chave_cache, dados, CACHE_OK * 2)
        return dados
    except Exception as exc:
        logger.warning('TV: falha ao buscar notícias: %s', exc)
        cache.set(chave_cache, [], CACHE_FALHA)
        return []


# Feeds RSS públicos (listas em https://rss.uol.com.br/ e https://g1.globo.com/rss/g1/).
FEEDS = {
    'geral': {
        'UOL': 'https://rss.uol.com.br/feed/noticias.xml',
        'g1': 'https://g1.globo.com/rss/g1/',
    },
    'parana': {
        'UOL': 'https://rss.uol.com.br/feed/noticias.xml',
        'g1': 'https://g1.globo.com/rss/g1/pr/parana/',
    },
    'economia': {
        'UOL': 'https://rss.uol.com.br/feed/economia.xml',
        'g1': 'https://g1.globo.com/rss/g1/economia/',
    },
    'carros': {
        'UOL': 'https://rss.carros.uol.com.br/ultnot/index.xml',
        'g1': 'https://g1.globo.com/rss/g1/carros/',
    },
}
POR_FONTE = 6        # 6 do UOL + 6 do g1, intercaladas
# Se a rotina diária não rodou (ex.: container novo), busca uma vez ao montar a TV.
NOTICIAS_VALIDADE = timedelta(hours=36)


def _texto_do_feed(resposta):
    """O UOL serve ISO-8859-1 sem declaração no XML; decodifica antes de ler."""
    conteudo = resposta.content
    charset = None
    m = re.search(r'charset=([\w-]+)', resposta.headers.get('Content-Type', ''), re.I)
    if m:
        charset = m.group(1)
    for codificacao in [charset, 'utf-8', 'iso-8859-1']:
        if not codificacao:
            continue
        try:
            return conteudo.decode(codificacao)
        except (LookupError, UnicodeDecodeError):
            continue
    return conteudo.decode('iso-8859-1', errors='replace')


NS_MEDIA = '{http://search.yahoo.com/mrss/}'
NS_ATOM = '{http://www.w3.org/2005/Atom}'
MESES = {
    'jan': 1, 'fev': 2, 'feb': 2, 'mar': 3, 'abr': 4, 'apr': 4, 'mai': 5, 'may': 5, 'jun': 6,
    'jul': 7, 'ago': 8, 'aug': 8, 'set': 9, 'sep': 9, 'out': 10, 'oct': 10, 'nov': 11, 'dez': 12, 'dec': 12,
}
RESUMO_MAX = 220


def _data_rss(texto):
    """pubDate em inglês (g1) ou português (UOL: "Sáb, 05 Dez 2026 15:43:26 -0300")."""
    m = re.search(r'(\d{1,2})\s+(\w{3})\w*\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})\s*([+-]\d{4})?', texto or '')
    if not m:
        return None
    dia, mes, ano, hh, mm, ss, tz = m.groups()
    mes = MESES.get(mes.lower())
    if not mes:
        return None
    from datetime import datetime, timezone as dt_timezone

    offset = timedelta(0)
    if tz:
        sinal = -1 if tz[0] == '-' else 1
        offset = sinal * timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5]))
    try:
        return datetime(int(ano), mes, int(dia), int(hh), int(mm), int(ss), tzinfo=dt_timezone(offset)).isoformat()
    except ValueError:
        return None


def _limpar(texto):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', texto or ''))).strip()


def _resumir(texto):
    texto = _limpar(texto)
    if len(texto) <= RESUMO_MAX:
        return texto
    corte = texto[:RESUMO_MAX].rsplit(' ', 1)[0]
    return corte.rstrip('.,;:') + '…'


def _imagem_do_item(item):
    media = item.find(f'{NS_MEDIA}content')
    if media is not None and media.get('url'):
        return media.get('url')
    m = re.search(r'<img[^>]+src=[\'"]([^\'"]+)', item.findtext('description') or '', re.I)
    if not m:
        return ''
    url = m.group(1)
    # Miniaturas do UOL (…_142x100.jpg) são redimensionadas pelo próprio servidor deles.
    return re.sub(r'_\d{2,4}x\d{2,4}(\.\w+)$', r'_1024x576\1', url)


def buscar_manchetes(url, limite=POR_FONTE):
    """
    Notícias de um feed RSS: [{texto, resumo, imagem, link, publicado}].
    Dá preferência às que têm foto (viram card na TV). Levanta exceção se falhar.
    """
    resposta = requests.get(url, timeout=15, headers={'User-Agent': 'SpagiTV/1.0 (+RSS)'})
    resposta.raise_for_status()
    texto = _texto_do_feed(resposta)
    # Remove a declaração de encoding (se houver) para o ElementTree aceitar str.
    texto = re.sub(r'^\s*<\?xml[^>]*\?>', '', texto)
    raiz = ET.fromstring(texto)
    noticias, vistos = [], set()
    for item in raiz.iter('item'):
        titulo = _limpar(item.findtext('title'))
        if not titulo or titulo in vistos:
            continue
        vistos.add(titulo)
        noticias.append({
            'texto': titulo,
            'resumo': _resumir(item.findtext(f'{NS_ATOM}subtitle') or item.findtext('description')),
            'imagem': _imagem_do_item(item),
            'link': (item.findtext('link') or '').strip(),
            'publicado': _data_rss(item.findtext('pubDate')),
        })
        if len(noticias) >= limite * 3:
            break
    # Mantém a ordem do feed, mas prefere as com foto.
    com_foto = [n for n in noticias if n['imagem']]
    sem_foto = [n for n in noticias if not n['imagem']]
    escolhidas = (com_foto + sem_foto)[:limite]
    return [n for n in noticias if n in escolhidas]


def _intercalar(listas):
    resultado = []
    for i in range(max((len(itens) for _, itens in listas), default=0)):
        for fonte, itens in listas:
            if i < len(itens):
                resultado.append({**itens[i], 'fonte': fonte})
    return resultado


def atualizar_noticias(config):
    """
    Busca as manchetes do UOL e do g1 e guarda em `config` (banco), metade de
    cada, intercaladas. Se um portal falhar, usa só o outro; se os dois
    falharem, mantém as da última vez. Retorna a quantidade salva ou None.
    """
    feeds = FEEDS.get(config.editoria_noticias) or FEEDS['geral']
    listas = []
    for fonte, url in feeds.items():
        try:
            listas.append((fonte, buscar_manchetes(url)))
        except Exception as exc:
            logger.warning('TV: falha ao buscar notícias de %s: %s', fonte, exc)
    noticias = _intercalar(listas)
    if not noticias:
        return None
    from .vitrine import gerar_qr_svg

    for noticia in noticias:
        noticia['qr'] = gerar_qr_svg(noticia.get('link'))
    agora = timezone.now()
    type(config).objects.filter(pk=config.pk).update(noticias_salvas=noticias, noticias_atualizadas_em=agora)
    config.noticias_salvas = noticias
    config.noticias_atualizadas_em = agora
    return len(noticias)


def _noticias_portais(config):
    vencidas = (
        not config.noticias_atualizadas_em
        or config.noticias_atualizadas_em < timezone.now() - NOTICIAS_VALIDADE
    )
    if vencidas and cache.add('tv:noticias:tentativa', True, CACHE_FALHA):
        atualizar_noticias(config)
    return [n for n in (config.noticias_salvas or []) if isinstance(n, dict) and n.get('texto')]


def cards_de_noticias(config):
    """Notícias em tela cheia (estilo dos anúncios). Só com UOL + g1."""
    if getattr(config, 'fonte_noticias', '') != 'PORTAIS' or not config.noticias_por_intervalo:
        return []
    cards = []
    for i, n in enumerate(_noticias_portais(config)):
        if not (n.get('imagem') or n.get('resumo')):
            continue
        cards.append({
            'tipo': 'noticia',
            'id': f"n{i}",
            'fonte': n.get('fonte', ''),
            'texto': n['texto'],
            'resumo': n.get('resumo', ''),
            'imagem': n.get('imagem', ''),
            'publicado': n.get('publicado'),
            'qr': n.get('qr', ''),
        })
    return cards


def montar_ticker(texto_manual, config):
    """
    Lista de {texto, fonte} para a barra da TV. O texto manual (separado por |)
    tem prioridade; depois vale a fonte escolhida na configuração.
    """
    manual = [parte.strip() for parte in (texto_manual or '').split('|') if parte.strip()]
    if manual:
        return [{'texto': t, 'fonte': ''} for t in manual]
    fonte = getattr(config, 'fonte_noticias', 'NEWSDATA')
    if fonte == 'PORTAIS':
        return [{'texto': n['texto'], 'fonte': n.get('fonte', '')} for n in _noticias_portais(config)]
    if fonte == 'NEWSDATA':
        return [{'texto': t, 'fonte': ''} for t in obter_noticias(config.newsdata_api_key)]
    return []
