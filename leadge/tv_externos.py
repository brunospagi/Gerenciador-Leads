"""
Clima e notícias da TV buscados pelo servidor, com cache.

Antes a própria TV chamava o Google Weather e a NewsData.io a cada recarga
(com as chaves expostas na página). Agora o servidor busca no máximo uma vez
por hora e entrega para todas as TVs junto do estado.
"""
import logging

import requests
from django.conf import settings
from django.core.cache import cache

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


def montar_ticker(texto_manual, api_key):
    """Texto manual (separado por |) tem prioridade sobre as notícias da API."""
    manual = [parte.strip() for parte in (texto_manual or '').split('|') if parte.strip()]
    if manual:
        return manual
    return obter_noticias(api_key)
