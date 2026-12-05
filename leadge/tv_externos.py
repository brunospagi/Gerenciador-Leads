"""
Clima e notícias da TV buscados pelo servidor, com cache.

Antes a própria TV chamava o Google Weather e a NewsData.io a cada recarga
(com as chaves expostas na página). Agora o servidor busca no máximo uma vez
por hora e entrega para todas as TVs junto do estado.
"""
import html
import logging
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


def obter_clima():
    chave_cache = 'tv:clima'
    dados = cache.get(chave_cache)
    if dados is not None:
        return dados

    api_key = (getattr(settings, 'GOOGLE_MAPS_API_KEY', '') or '').strip()
    if not api_key:
        cache.set(chave_cache, {}, CACHE_FALHA)
        return {}

    try:
        resposta = requests.get(
            'https://weather.googleapis.com/v1/currentConditions:lookup',
            params={'location.latitude': LATITUDE, 'location.longitude': LONGITUDE, 'languageCode': 'pt-BR'},
            headers={'X-Goog-Api-Key': api_key},
            timeout=8,
        )
        resposta.raise_for_status()
        bruto = resposta.json()
        codigo = (bruto.get('weatherCondition') or {}).get('type', '')
        descricao, icone = CONDICOES.get(codigo, ('', 'sol-nuvem'))
        dados = {
            'cidade': CIDADE,
            'temperatura': round((bruto.get('temperature') or {}).get('degrees')),
            'descricao': descricao,
            'icone': icone,
        }
        cache.set(chave_cache, dados, CACHE_OK)
        return dados
    except Exception as exc:
        logger.warning('TV: falha ao buscar clima: %s', exc)
        cache.set(chave_cache, {}, CACHE_FALHA)
        return {}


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


def buscar_manchetes(url, limite=POR_FONTE):
    """Manchetes de um feed RSS. Levanta exceção se não conseguir."""
    resposta = requests.get(url, timeout=15, headers={'User-Agent': 'SpagiTV/1.0 (+RSS)'})
    resposta.raise_for_status()
    texto = _texto_do_feed(resposta)
    # Remove a declaração de encoding (se houver) para o ElementTree aceitar str.
    texto = re.sub(r'^\s*<\?xml[^>]*\?>', '', texto)
    raiz = ET.fromstring(texto)
    manchetes = []
    for item in raiz.iter('item'):
        titulo = re.sub(r'\s+', ' ', html.unescape(item.findtext('title') or '')).strip()
        if titulo and titulo not in manchetes:
            manchetes.append(titulo)
        if len(manchetes) >= limite:
            break
    return manchetes


def _intercalar(listas):
    resultado = []
    for i in range(max((len(itens) for _, itens in listas), default=0)):
        for fonte, itens in listas:
            if i < len(itens):
                resultado.append({'texto': itens[i], 'fonte': fonte})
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
        return _noticias_portais(config)
    if fonte == 'NEWSDATA':
        return [{'texto': t, 'fonte': ''} for t in obter_noticias(config.newsdata_api_key)]
    return []
