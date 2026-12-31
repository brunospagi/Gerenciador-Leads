from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Avaliacao, TokenExtensao


class TokenExtensaoAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='vendedor_ext', password='123456')
        self.raw_token = 'token-de-teste-123'
        TokenExtensao.gerar_para_usuario(self.user, self.raw_token)
        self.avaliacao = Avaliacao.objects.create(
            marca='TOYOTA', modelo='COROLLA', ano='2023', placa='ABC1D23',
            telefone='41999999999', valor_pretendido=Decimal('90000.00'),
        )

    def _auth(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'} if token else {}

    def test_lista_veiculos_sem_token_retorna_401(self):
        resp = self.client.get(reverse('api_extensao_veiculos'))
        self.assertEqual(resp.status_code, 401)

    def test_lista_veiculos_com_token_invalido_retorna_401(self):
        resp = self.client.get(reverse('api_extensao_veiculos'), **self._auth('token-errado'))
        self.assertEqual(resp.status_code, 401)

    def test_lista_veiculos_com_token_valido_retorna_disponiveis(self):
        resp = self.client.get(reverse('api_extensao_veiculos'), **self._auth(self.raw_token))
        self.assertEqual(resp.status_code, 200)
        dados = resp.json()
        self.assertEqual(len(dados['veiculos']), 1)
        self.assertEqual(dados['veiculos'][0]['placa'], 'ABC1D23')

    def test_token_revogado_ao_gerar_novo(self):
        novo_token = 'token-novo-456'
        TokenExtensao.gerar_para_usuario(self.user, novo_token)

        resp_antigo = self.client.get(reverse('api_extensao_veiculos'), **self._auth(self.raw_token))
        self.assertEqual(resp_antigo.status_code, 401)

        resp_novo = self.client.get(reverse('api_extensao_veiculos'), **self._auth(novo_token))
        self.assertEqual(resp_novo.status_code, 200)

    @patch('avaliacoes.marketplace_api.buscar_fotos_estoque')
    @patch('avaliacoes.marketplace_api.generate_high_conversion_description')
    def test_detalhe_anuncio_sem_fotos_usa_fallback_estoque(self, mock_gerar_desc, mock_buscar_fotos):
        mock_gerar_desc.return_value = 'Descrição gerada pela IA.'
        mock_buscar_fotos.return_value = (['https://s3.exemplo/foto1.jpg'], 'estoque_site')

        resp = self.client.get(
            reverse('api_extensao_veiculo_anuncio', args=[self.avaliacao.pk]),
            **self._auth(self.raw_token),
        )

        self.assertEqual(resp.status_code, 200)
        dados = resp.json()
        self.assertEqual(dados['descricao_ia'], 'Descrição gerada pela IA.')
        self.assertEqual(dados['fotos'], ['https://s3.exemplo/foto1.jpg'])
        self.assertEqual(dados['fotos_fonte'], 'estoque_site')
        mock_buscar_fotos.assert_called_once_with('TOYOTA', 'COROLLA', '2023')

    @patch('avaliacoes.marketplace_api.buscar_fotos_estoque')
    @patch('avaliacoes.marketplace_api.generate_high_conversion_description')
    def test_detalhe_anuncio_sem_fotos_e_sem_match_no_estoque(self, mock_gerar_desc, mock_buscar_fotos):
        mock_gerar_desc.return_value = 'Descrição gerada pela IA.'
        mock_buscar_fotos.return_value = ([], 'nao_encontrado')

        resp = self.client.get(
            reverse('api_extensao_veiculo_anuncio', args=[self.avaliacao.pk]),
            **self._auth(self.raw_token),
        )

        self.assertEqual(resp.status_code, 200)
        dados = resp.json()
        self.assertEqual(dados['fotos'], [])
        self.assertEqual(dados['fotos_fonte'], 'nao_encontrado')

    def test_detalhe_anuncio_inexistente_retorna_404(self):
        resp = self.client.get(
            reverse('api_extensao_veiculo_anuncio', args=[99999]),
            **self._auth(self.raw_token),
        )
        self.assertEqual(resp.status_code, 404)


class BuscarFotosEstoqueTests(TestCase):
    """Testa o parsing do fallback de fotos do estoque público isoladamente, sem rede real."""

    @patch('avaliacoes.marketplace_api.requests.get')
    def test_encontra_uma_unica_correspondencia_e_extrai_fotos(self, mock_get):
        from .marketplace_api import buscar_fotos_estoque

        pagina_busca_html = '''
        <html><body>
            <a class="card__content" href="/carros/usado/toyota/corolla/id-406305">
                TOYOTA - SEDAN - USADO TOYOTA COROLLA 1.8 GLI 2023 R$118.900
            </a>
            <a class="card__content" href="/carros/usado/honda/civic/id-999999">
                HONDA - SEDAN - USADO HONDA CIVIC 2022 R$120.000
            </a>
        </body></html>
        '''
        pagina_vazia_html = '<html><body></body></html>'
        pagina_detalhe_html = '''
        <html><body>
            <img class="carousel__slide" src="https://s3.exemplo/foto1.jpg">
            <img class="carousel__slide" src="https://s3.exemplo/foto2.jpg">
            <img class="carousel__slide glide__slide--clone" src="https://s3.exemplo/foto1.jpg">
        </body></html>
        '''

        def fake_get(url, timeout, headers):
            resp = type('FakeResp', (), {})()
            resp.raise_for_status = lambda: None
            if 'pagina.1' in url:
                resp.content = pagina_busca_html.encode('utf-8')
            elif '/search/pagina.' in url:
                resp.content = pagina_vazia_html.encode('utf-8')
            else:
                resp.content = pagina_detalhe_html.encode('utf-8')
            return resp

        mock_get.side_effect = fake_get

        fotos, fonte = buscar_fotos_estoque('TOYOTA', 'COROLLA', '2023')

        self.assertEqual(fonte, 'estoque_site')
        self.assertEqual(fotos, ['https://s3.exemplo/foto1.jpg', 'https://s3.exemplo/foto2.jpg'])

    @patch('avaliacoes.marketplace_api.requests.get')
    def test_ambiguo_quando_ha_mais_de_uma_correspondencia(self, mock_get):
        from .marketplace_api import buscar_fotos_estoque

        pagina_busca_html = '''
        <html><body>
            <a class="card__content" href="/carros/usado/toyota/corolla/id-1">TOYOTA COROLLA 2023</a>
            <a class="card__content" href="/carros/usado/toyota/corolla/id-2">TOYOTA COROLLA 2023</a>
        </body></html>
        '''
        pagina_vazia_html = '<html><body></body></html>'

        def fake_get(url, timeout, headers):
            resp = type('FakeResp', (), {})()
            resp.raise_for_status = lambda: None
            resp.content = (pagina_busca_html if 'pagina.1' in url else pagina_vazia_html).encode('utf-8')
            return resp

        mock_get.side_effect = fake_get

        fotos, fonte = buscar_fotos_estoque('TOYOTA', 'COROLLA', '2023')

        self.assertEqual(fotos, [])
        self.assertEqual(fonte, 'nao_encontrado')

    @patch('avaliacoes.marketplace_api.requests.get', side_effect=Exception('timeout'))
    def test_falha_de_rede_nunca_propaga_excecao(self, mock_get):
        from .marketplace_api import buscar_fotos_estoque

        fotos, fonte = buscar_fotos_estoque('TOYOTA', 'COROLLA', '2023')

        self.assertEqual(fotos, [])
        self.assertEqual(fonte, 'nao_encontrado')
