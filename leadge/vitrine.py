"""
Anúncios dos veículos do pátio para a TV da loja.

Fluxo (rodado toda segunda de madrugada pelo cron, ou pelo botão na Gestão da TV):
1. `marketing_ia.services.sincronizar_estoque()` atualiza VeiculoAnuncio a partir do site.
2. Para cada veículo ativo, `TVAnuncioVeiculo` guarda o texto do anúncio. O Gemini
   só é chamado quando os dados do veículo mudaram (hash) ou quando a última
   geração caiu no texto padrão por falha da IA.

A TV nunca chama a IA: ela só lê o que está guardado.
"""
import base64
import hashlib
import io
import json
import logging
import re
import time

from django.utils import timezone

from .models import TVAnuncioVeiculo, TVVitrineExecucao

logger = logging.getLogger(__name__)

MAX_FOTOS_TV = 6
GEMINI_TIMEOUT_MS = 60_000

SYSTEM_INSTRUCTION_TV = (
    "Você é redator publicitário da Spagi Motors, revenda de seminovos em São José dos Pinhais (PR). "
    "Vai escrever o texto de um anúncio exibido numa TV dentro da loja, lido de longe por clientes. "
    "Use só informações que estão nos dados ou que dá para ver com clareza na foto; nunca invente "
    "itens, revisões, garantia, número de donos ou condições de pagamento. Português do Brasil, tom "
    "profissional e confiante, sem gírias, sem emoji, sem exclamação, sem preço (o preço já aparece). "
    "Responda só com JSON neste formato: "
    '{"nome": "Marca Modelo, ex: Honda Civic (máx. 28 caracteres)", '
    '"versao": "versão/motor legível, ex: EXL 2.0 Flex Automático (máx. 40 caracteres)", '
    '"chamada": "uma frase de destaque, máx. 60 caracteres, sem ponto final", '
    '"destaques": ["3 itens curtos, máx. 42 caracteres cada, sem ponto final"]}'
)


def _formatar_preco(valor):
    if valor is None:
        return ''
    inteiro = f"{int(round(valor)):,}".replace(',', '.')
    return f"R$ {inteiro}"


def _formatar_km(km):
    km = (km or '').strip()
    if not km:
        return ''
    if re.fullmatch(r'[\d.\s]+', km):
        return f"{km.strip()} km"
    return km.replace('KM', 'km')


def fotos_do_veiculo(veiculo):
    fotos = []
    for url in [veiculo.foto_principal_url, *(veiculo.fotos_urls or [])]:
        if url and url not in fotos:
            fotos.append(url)
    return fotos[:MAX_FOTOS_TV]


def calcular_hash(veiculo):
    """Impressão digital dos dados do veículo que entram no anúncio."""
    dados = {
        'titulo': veiculo.titulo,
        'marca': veiculo.marca,
        'modelo': veiculo.modelo,
        # Normaliza: Decimal('109900') e Decimal('109900.00') (vindo do banco) são o mesmo preço.
        'preco': f"{veiculo.preco:.2f}" if veiculo.preco is not None else None,
        'ano': veiculo.ano,
        'km': veiculo.km,
        'cor': veiculo.cor,
        'cambio': veiculo.cambio,
        'combustivel': veiculo.combustivel,
        'motorizacao': veiculo.motorizacao,
        'condicoes': veiculo.condicoes,
        'opcionais': veiculo.opcionais,
        'descricao': veiculo.descricao,
        'ipva_pago': veiculo.ipva_pago,
        'aceita_troca': veiculo.aceita_troca,
        'veiculo_completo': veiculo.veiculo_completo,
        'foto': veiculo.foto_principal_url,
        'url': veiculo.url,
    }
    bruto = json.dumps(dados, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(bruto.encode('utf-8')).hexdigest()


def _vantagens(veiculo):
    vantagens = []
    if veiculo.veiculo_completo:
        vantagens.append('Veículo completo')
    if veiculo.aceita_troca:
        vantagens.append('Aceita troca')
    if veiculo.ipva_pago:
        vantagens.append('IPVA pago')
    return vantagens


def texto_padrao(veiculo):
    """Texto usado quando o Gemini não está disponível. Só usa dados do site."""
    nome = ' '.join(p for p in [veiculo.marca, veiculo.modelo] if p) or veiculo.titulo
    destaques = _vantagens(veiculo)
    for opcional in veiculo.opcionais or []:
        if len(destaques) >= 3:
            break
        if opcional and len(opcional) <= 42:
            destaques.append(opcional[:1].upper() + opcional[1:])
    return {
        'nome': nome[:80],
        'versao': (veiculo.titulo if veiculo.titulo != nome else '')[:120],
        'chamada': 'Seminovo selecionado pela Spagi Motors',
        'destaques': destaques[:3],
    }


def _limpar_resposta(dados, padrao):
    def texto(chave, limite):
        valor = dados.get(chave) if isinstance(dados, dict) else None
        valor = re.sub(r'\s+', ' ', str(valor or '')).strip().strip('."\'')
        return valor[:limite] if valor else padrao[chave]

    destaques = dados.get('destaques') if isinstance(dados, dict) else None
    if not isinstance(destaques, list):
        destaques = padrao['destaques']
    destaques = [re.sub(r'\s+', ' ', str(d)).strip().rstrip('.')[:60] for d in destaques if str(d).strip()][:3]
    return {
        'nome': texto('nome', 80),
        'versao': texto('versao', 120),
        'chamada': texto('chamada', 140),
        'destaques': destaques or padrao['destaques'],
    }


def _dados_para_prompt(veiculo):
    from marketing_ia.ai_promocional import _dados_veiculo_para_prompt

    partes = [_dados_veiculo_para_prompt(veiculo)]
    extras = [
        ('Câmbio', veiculo.cambio),
        ('Combustível', veiculo.combustivel),
        ('Motorização', veiculo.motorizacao),
        ('Carroceria', veiculo.carroceria),
    ]
    partes += [f"{rotulo}: {valor}" for rotulo, valor in extras if valor]
    if veiculo.descricao:
        partes.append(f"Descrição do anúncio no site: {veiculo.descricao[:1500]}")
    return "\n".join(partes)


def gerar_texto_ia(veiculo, max_tentativas=3):
    """Retorna (dict_texto, modelo) ou (None, None) se a IA falhar."""
    from avaliacoes.ai_runtime import get_gemini_runtime

    client, model_name, erro = get_gemini_runtime()
    if erro or not client:
        logger.warning('Gemini indisponível para anúncio da TV: %s', erro)
        return None, None

    contents = [{"text": _dados_para_prompt(veiculo)}]
    foto = veiculo.foto_principal_url
    if foto:
        try:
            from marketing_ia.ai_promocional import baixar_foto

            foto_bytes, mime_type = baixar_foto(foto)
            contents.append({
                "inline_data": {"mime_type": mime_type, "data": base64.b64encode(foto_bytes).decode('utf-8')}
            })
        except Exception as exc:  # foto é opcional: segue só com o texto
            logger.info('Sem foto para o Gemini (%s): %s', veiculo.external_id, exc)

    for tentativa in range(1, max_tentativas + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config={
                    "system_instruction": SYSTEM_INSTRUCTION_TV,
                    "response_mime_type": "application/json",
                    # Sem limite, uma chamada presa segurava a rotina inteira.
                    "http_options": {"timeout": GEMINI_TIMEOUT_MS},
                },
            )
            bruto = re.sub(r'```json\s*|\s*```', '', response.text or '', flags=re.DOTALL).strip()
            return json.loads(bruto), model_name
        except Exception as exc:
            erro_upper = str(exc).upper()
            transitorio = '503' in erro_upper or 'UNAVAILABLE' in erro_upper or 'HIGH DEMAND' in erro_upper
            if transitorio and tentativa < max_tentativas:
                time.sleep(2 * tentativa)
                continue
            logger.warning('Erro ao gerar anúncio da TV com Gemini (%s): %s', veiculo.external_id, exc)
            return None, None
    return None, None


def gerar_qr_svg(url):
    if not url:
        return ''
    try:
        import segno
    except ImportError:
        return ''
    buffer = io.BytesIO()
    segno.make(url, error='m').save(
        buffer, kind='svg', scale=4, border=2, dark='#18181b', light='#ffffff', xmldecl=False, svgns=True,
        omitsize=True,   # só viewBox: o QR acompanha o tamanho do card em qualquer tela
    )
    return buffer.getvalue().decode('utf-8')


def atualizar_anuncio(veiculo, forcar=False):
    """
    Garante o TVAnuncioVeiculo do veículo. Retorna 'gerado', 'padrao' ou 'mantido'.
    Só chama o Gemini quando os dados mudaram, quando a última geração não foi
    da IA, ou com forcar=True.
    """
    anuncio, _ = TVAnuncioVeiculo.objects.get_or_create(veiculo=veiculo)
    novo_hash = calcular_hash(veiculo)
    if not forcar and anuncio.gerado_por_ia and anuncio.hash_dados == novo_hash:
        return 'mantido'

    padrao = texto_padrao(veiculo)
    dados_ia, modelo = gerar_texto_ia(veiculo)
    if not dados_ia and anuncio.gerado_por_ia and anuncio.chamada:
        # A IA falhou agora, mas já existe um texto dela: mantém o texto e não
        # grava o hash novo, para tentar de novo na próxima rotina.
        if anuncio.qr_svg == '' and veiculo.url:
            anuncio.qr_svg = gerar_qr_svg(veiculo.url)
            anuncio.save(update_fields=['qr_svg', 'atualizado_em'])
        return 'mantido'
    texto = _limpar_resposta(dados_ia, padrao) if dados_ia else padrao

    anuncio.nome = texto['nome']
    anuncio.versao = texto['versao']
    anuncio.chamada = texto['chamada']
    anuncio.destaques = texto['destaques']
    anuncio.qr_svg = gerar_qr_svg(veiculo.url)
    anuncio.gerado_por_ia = bool(dados_ia)
    anuncio.modelo_ia = modelo or ''
    anuncio.hash_dados = novo_hash
    anuncio.gerado_em = timezone.now()
    anuncio.save()
    return 'gerado' if dados_ia else 'padrao'


def iniciar_execucao(origem='BOTAO', usuario=None):
    """
    Cria o registro de uma rodada. Retorna None se já houver outra rodando.
    Uma rodada sem sinal há mais de 10 min é dada como parada.
    """
    for antiga in TVVitrineExecucao.objects.filter(status='RODANDO'):
        if not antiga.parado:
            return None
        antiga.status = 'ERRO'
        antiga.etapa = 'Parou sem terminar (o servidor pode ter reiniciado no meio).'
        antiga.concluido_em = timezone.now()
        antiga.save()
    return TVVitrineExecucao.objects.create(
        origem=origem,
        iniciado_por=usuario if getattr(usuario, 'is_authenticated', False) else None,
        etapa='Começando...',
    )


def _progresso(execucao, **campos):
    if not execucao:
        return
    for campo, valor in campos.items():
        setattr(execucao, campo, valor)
    execucao.save()


def atualizar_vitrine(sincronizar=True, forcar=False, log=None, execucao=None):
    """
    Rotina completa: estoque do site + textos dos anúncios. Retorna um resumo.
    `log` é uma função opcional para registrar o progresso; `execucao`
    (TVVitrineExecucao) recebe o andamento para a Gestão da TV mostrar.
    """
    from marketing_ia.models import VeiculoAnuncio

    log = log or (lambda msg: logger.info(msg))
    resumo = {'sincronizacao': None, 'gerados': 0, 'padrao': 0, 'mantidos': 0, 'erros': 0}
    erros = []

    try:
        if sincronizar:
            from marketing_ia.services import sincronizar_estoque

            _progresso(execucao, etapa='Abrindo o site e listando os veículos do estoque...', total=0, feito=0)

            def progresso_site(indice, total, titulo):
                _progresso(
                    execucao,
                    etapa=f'Lendo o site: {titulo or "veículo"}',
                    total=total,
                    feito=indice,
                )

            try:
                resumo['sincronizacao'] = sincronizar_estoque(progress_cb=progresso_site)
                log(f"Estoque do site: {resumo['sincronizacao']}")
            except Exception as exc:
                # Sem o site, segue com os veículos já conhecidos.
                logger.exception('Falha ao sincronizar estoque para a TV')
                resumo['sincronizacao'] = {'erro': str(exc)[:200]}
                erros.append({'veiculo': 'Site da loja', 'erro': f'Não foi possível ler o site: {str(exc)[:160]}'})
                log(f"Falha ao sincronizar estoque: {exc}")
            _progresso(execucao, sincronizacao=resumo['sincronizacao'] or {}, erros=erros)

        veiculos = list(
            VeiculoAnuncio.objects.filter(ativo=True)
            .exclude(foto_principal_url__isnull=True)
            .exclude(foto_principal_url='')
        )
        _progresso(execucao, etapa='Escrevendo os anúncios com o Gemini...', total=len(veiculos), feito=0)

        for indice, veiculo in enumerate(veiculos, start=1):
            nome = ' '.join(p for p in [veiculo.marca, veiculo.modelo] if p) or veiculo.titulo
            _progresso(execucao, etapa=f'Escrevendo anúncio: {nome}', feito=indice - 1)
            try:
                resultado = atualizar_anuncio(veiculo, forcar=forcar)
            except Exception as exc:
                resumo['erros'] += 1
                erros.append({'veiculo': nome, 'erro': str(exc)[:200]})
                logger.exception('Erro no anúncio da TV de %s', veiculo.external_id)
                log(f"Erro em {veiculo}: {exc}")
                _progresso(execucao, erros=erros)
                continue
            chave = {'gerado': 'gerados', 'padrao': 'padrao', 'mantido': 'mantidos'}[resultado]
            resumo[chave] += 1
            if resultado == 'padrao':
                erros.append({'veiculo': nome, 'erro': 'Gemini não respondeu; ficou o texto padrão (tenta de novo na próxima vez).'})
            _progresso(
                execucao, feito=indice, gerados=resumo['gerados'], padrao=resumo['padrao'],
                mantidos=resumo['mantidos'], erros=erros,
            )

        _progresso(execucao, status='CONCLUIDO', etapa='Concluído', concluido_em=timezone.now())
    except Exception as exc:
        logger.exception('Falha na atualização dos anúncios da TV')
        erros.append({'veiculo': '-', 'erro': str(exc)[:200]})
        _progresso(execucao, status='ERRO', etapa=f'Parou com erro: {str(exc)[:150]}', erros=erros,
                   concluido_em=timezone.now())
        raise

    log(f"Anúncios da TV: {resumo}")
    return resumo


def slides_da_vitrine():
    """Dados prontos para a TV desenhar os anúncios (sem chamar IA)."""
    anuncios = (
        TVAnuncioVeiculo.objects
        .select_related('veiculo')
        .filter(exibir_na_tv=True, veiculo__ativo=True)
        .exclude(chamada='')
        .order_by('veiculo__preco')
    )
    slides = []
    for anuncio in anuncios:
        v = anuncio.veiculo
        fotos = fotos_do_veiculo(v)
        if not fotos:
            continue
        specs = [s for s in [v.ano, _formatar_km(v.km), v.cambio, v.cor] if s]
        slides.append({
            'tipo': 'veiculo',
            'id': f"v{v.pk}",
            'nome': anuncio.nome or v.titulo,
            'versao': anuncio.versao,
            'specs': specs,
            'chamada': anuncio.chamada,
            'destaques': anuncio.destaques or [],
            'preco': _formatar_preco(v.preco) if v.preco else 'Consulte',
            'fotos': fotos,
            'qr': anuncio.qr_svg,
        })
    return slides
