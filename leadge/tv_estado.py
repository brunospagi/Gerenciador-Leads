"""
Estado da TV: tudo o que a tela precisa para tocar (vídeos, anúncios dos
veículos, clima e notícias), num JSON só.

A página da TV recebe esse estado embutido ao abrir e depois só pergunta
"mudou?" de tempos em tempos, mandando a `versao` (ETag). Se nada mudou, o
servidor responde 304 sem corpo.
"""
import hashlib
import json

from .models import TVVideo
from .services import get_tv_programacao_ativa_lista
from .tv_externos import cards_de_noticias, montar_ticker, obter_clima
from .vitrine import slides_da_vitrine

VIDEO_PADRAO = 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1&mute=1&loop=1&playlist=dQw4w9WgXcQ'


def obter_config():
    config, _ = TVVideo.objects.get_or_create(
        defaults={'video_url': VIDEO_PADRAO, 'titulo': 'Video de exemplo (alterar no admin)'}
    )
    return config


def _video_da_fonte(fonte, prefixo):
    arquivo = getattr(fonte, 'video_mp4', None)
    if arquivo and getattr(arquivo, 'name', ''):
        try:
            return {'id': f"{prefixo}{fonte.pk}", 'titulo': fonte.titulo, 'tipo': 'video', 'url': arquivo.url}
        except Exception:
            pass
    url = (getattr(fonte, 'video_url', '') or '').strip()
    if url:
        tipo = 'iframe' if 'youtube.com/embed/' in url else 'video'
        return {'id': f"{prefixo}{fonte.pk}", 'titulo': fonte.titulo, 'tipo': tipo, 'url': url}
    return None


def montar_estado():
    config = obter_config()
    itens_ativos = get_tv_programacao_ativa_lista()

    videos = [v for v in (_video_da_fonte(item, 'p') for item in itens_ativos) if v]
    if not videos:
        padrao = _video_da_fonte(config, 'c')
        if padrao:
            videos = [padrao]

    item_ativo = itens_ativos[0] if itens_ativos else None
    ticker_manual = (
        item_ativo.manual_news_ticker
        if item_ativo and item_ativo.manual_news_ticker
        else config.manual_news_ticker
    )

    ticker = montar_ticker(ticker_manual, config) if config.barra_ativa and config.barra_noticias_ativa else []
    noticias = cards_de_noticias(config) if config.noticias_cards_ativo else []
    slides = slides_da_vitrine() if config.vitrine_ativa else []
    if not config.qr_ativo:
        slides = [{**s, 'qr': ''} for s in slides]
        noticias = [{**n, 'qr': ''} for n in noticias]

    estado = {
        'config': {
            'vitrine_ativa': config.vitrine_ativa,
            'vitrine_por_intervalo': max(1, config.vitrine_por_intervalo or 1),
            'vitrine_segundos': max(5, config.vitrine_segundos or 12),
            'noticias_por_intervalo': (config.noticias_por_intervalo or 0) if config.noticias_cards_ativo else 0,
            'noticias_segundos': max(5, config.noticias_segundos or 12),
            'margem': float(min(max(config.tela_margem or 0, 0), 10)),
            'barra': config.barra_ativa,
        },
        'videos': videos,
        'slides': slides,
        'ticker': ticker,
        'noticias': noticias,
        'clima': obter_clima(config) if config.barra_ativa else {},
    }
    bruto = json.dumps(estado, sort_keys=True, ensure_ascii=False)
    estado['versao'] = hashlib.sha1(bruto.encode('utf-8')).hexdigest()[:16]
    return estado
