import logging
import re
from functools import wraps

import requests
from bs4 import BeautifulSoup
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from .models import Avaliacao, TokenExtensao
from .views import generate_high_conversion_description

logger = logging.getLogger(__name__)

ESTOQUE_BASE_URL = 'https://www.spagimotors.com.br'
ESTOQUE_MAX_PAGINAS = 5
ESTOQUE_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    )
}


def _extrair_token(request):
    auth = request.headers.get('Authorization', '')
    if not auth.startswith('Bearer '):
        return None
    return auth[len('Bearer '):].strip()


def token_extensao_required(view_func):
    """Autentica chamadas da extensão de navegador via header `Authorization: Bearer <token>`."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        raw_token = _extrair_token(request)
        if not raw_token:
            return JsonResponse({'error': 'Token ausente.'}, status=401)

        for token_obj in TokenExtensao.objects.filter(ativo=True).select_related('user'):
            if token_obj.check_token(raw_token):
                request.extensao_user = token_obj.user
                return view_func(request, *args, **kwargs)

        return JsonResponse({'error': 'Token inválido ou revogado.'}, status=401)

    return wrapper


def _normalizar(texto):
    return re.sub(r'\s+', ' ', (texto or '')).strip().upper()


def buscar_fotos_estoque(marca, modelo, ano):
    """Fallback: procura o veículo no estoque público (spagimotors.com.br) e retorna as fotos
    reais da galeria, quando a Avaliacao não tem nenhuma AvaliacaoFoto cadastrada.

    Varre as páginas de /search (poucas dezenas de veículos) em vez de usar uma busca por
    palavra-chave, já que o campo de busca do site é client-side e não expõe uma URL/parâmetro
    estável para requisição direta. Só usa o resultado se achar exatamente UM card cujo texto
    contenha marca + modelo + ano da Avaliacao (substring exata, sem fuzzy matching).
    """
    alvo_marca = _normalizar(marca)
    alvo_modelo = _normalizar(modelo)
    alvo_ano = _normalizar(ano)

    if not alvo_marca or not alvo_modelo:
        return [], 'nao_encontrado'

    candidatos = []
    try:
        for pagina in range(1, ESTOQUE_MAX_PAGINAS + 1):
            url = f"{ESTOQUE_BASE_URL}/search/pagina.{pagina}"
            resp = requests.get(url, timeout=15, headers=ESTOQUE_HEADERS)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.content, 'html.parser')

            cards = soup.select('a.card__content[href*="/id-"]')
            if not cards:
                break

            for card in cards:
                texto = _normalizar(card.get_text(' '))
                if alvo_marca not in texto or alvo_modelo not in texto:
                    continue
                if alvo_ano and alvo_ano not in texto:
                    continue
                href = card.get('href')
                if href:
                    candidatos.append(href)
    except Exception:
        logger.warning("Falha ao consultar estoque publico para fallback de fotos", exc_info=True)
        return [], 'nao_encontrado'

    candidatos_unicos = list(dict.fromkeys(candidatos))
    if len(candidatos_unicos) != 1:
        return [], 'nao_encontrado'

    detalhe_url = candidatos_unicos[0]
    if detalhe_url.startswith('/'):
        detalhe_url = ESTOQUE_BASE_URL + detalhe_url

    try:
        resp = requests.get(detalhe_url, timeout=15, headers=ESTOQUE_HEADERS)
        resp.raise_for_status()
        soup_detalhe = BeautifulSoup(resp.content, 'html.parser')
    except Exception:
        logger.warning("Falha ao acessar pagina de detalhe do estoque publico", exc_info=True)
        return [], 'nao_encontrado'

    fotos = []
    for img in soup_detalhe.select('img.carousel__slide'):
        src = img.get('src')
        if src and src not in fotos:
            fotos.append(src)

    if not fotos:
        return [], 'nao_encontrado'
    return fotos, 'estoque_site'


@require_GET
@csrf_exempt
@token_extensao_required
def api_extensao_veiculos(request):
    avaliacoes = Avaliacao.objects.filter(status='disponivel').order_by('-data_criacao')
    dados = []
    for avaliacao in avaliacoes:
        primeira_foto = avaliacao.fotos.first()
        dados.append({
            'id': avaliacao.id,
            'placa': avaliacao.placa,
            'tipo_veiculo': avaliacao.tipo_veiculo,
            'marca': avaliacao.marca,
            'modelo': avaliacao.modelo,
            'ano': avaliacao.ano,
            'valor_pretendido': str(avaliacao.valor_pretendido),
            'valor_avaliado': str(avaliacao.valor_avaliado) if avaliacao.valor_avaliado is not None else None,
            'thumbnail_url': primeira_foto.foto.url if primeira_foto else None,
            'data_criacao': avaliacao.data_criacao.isoformat(),
        })
    return JsonResponse({'veiculos': dados})


@require_GET
@csrf_exempt
@token_extensao_required
def api_extensao_veiculo_anuncio(request, pk):
    try:
        avaliacao = Avaliacao.objects.get(pk=pk)
    except Avaliacao.DoesNotExist:
        return JsonResponse({'error': 'Avaliação não encontrada.'}, status=404)

    fotos = [foto.foto.url for foto in avaliacao.fotos.all()]
    fotos_fonte = 'cadastro' if fotos else None

    if not fotos:
        fotos, fotos_fonte = buscar_fotos_estoque(avaliacao.marca, avaliacao.modelo, avaliacao.ano)
        if not fotos:
            fotos_fonte = 'nao_encontrado'

    descricao_base = (
        f"{avaliacao.marca} {avaliacao.modelo} {avaliacao.ano} "
        f"por R$ {avaliacao.valor_pretendido}. {avaliacao.observacao or ''}"
    ).strip()
    descricao_ia = generate_high_conversion_description(descricao_base)

    return JsonResponse({
        'id': avaliacao.id,
        'tipo_veiculo': avaliacao.tipo_veiculo,
        'marca': avaliacao.marca,
        'modelo': avaliacao.modelo,
        'ano': avaliacao.ano,
        'preco': str(avaliacao.valor_pretendido),
        'titulo_sugerido': f"{avaliacao.marca} {avaliacao.modelo} {avaliacao.ano}".strip(),
        'descricao_ia': descricao_ia,
        'fotos': fotos,
        'fotos_fonte': fotos_fonte,
    })
