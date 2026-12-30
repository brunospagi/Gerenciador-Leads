import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from avaliacoes.models import TokenExtensao
from configuracoes.models import ModuloSistema, PermissaoModulo

from .cripto import decifrar, esta_cifrada
from .forms import CredencialForm
from .models import Credencial, PinAcesso, UsoCredencial


def dar_permissao(user, **acoes):
    modulo, _ = ModuloSistema.objects.get_or_create(slug='credenciais', defaults={'nome': 'Credenciais'})
    PermissaoModulo.objects.update_or_create(user=user, modulo=modulo, defaults={f'pode_{k}': v for k, v in acoes.items()})


class CifragemTests(TestCase):
    def test_senha_fica_cifrada_no_banco_e_abre_pela_propriedade(self):
        c = Credencial.objects.create(nome='Pan', link='https://veiculos.bancopan.com.br/login', usuario='u', senha='S3cr3t!')
        bruto = Credencial.objects.values_list('senha', flat=True).get(pk=c.pk)
        self.assertTrue(esta_cifrada(bruto))
        self.assertNotIn('S3cr3t!', bruto)
        self.assertEqual(Credencial.objects.get(pk=c.pk).senha_aberta, 'S3cr3t!')

    def test_salvar_de_novo_nao_cifra_duas_vezes(self):
        c = Credencial.objects.create(nome='Pan', link='https://a.com', usuario='u', senha='abc')
        c.save()
        self.assertEqual(Credencial.objects.get(pk=c.pk).senha_aberta, 'abc')

    def test_senha_antiga_em_texto_puro_continua_legivel(self):
        self.assertEqual(decifrar('texto-puro'), 'texto-puro')

    def test_form_de_edicao_mostra_senha_aberta(self):
        c = Credencial.objects.create(nome='Pan', link='https://a.com', usuario='u', senha='abc')
        self.assertEqual(CredencialForm(instance=c).initial['senha'], 'abc')

    def test_dominio_efetivo(self):
        c = Credencial(nome='BV', link='https://www.parceiro.bv.com.br/ng-gpar-base-login/')
        self.assertEqual(c.dominio_efetivo, 'parceiro.bv.com.br')
        c.dominio = 'WWW.Outro.com.br'
        self.assertEqual(c.dominio_efetivo, 'outro.com.br')


class ApiExtensaoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='vendedor', password='senha-crm-123')
        dar_permissao(self.user, visualizar=True)
        self.token = 'tok-123'
        TokenExtensao.gerar_para_usuario(self.user, self.token)
        self.pin = PinAcesso(user=self.user)
        self.pin.definir('4821')
        self.pin.save()
        self.cred = Credencial.objects.create(
            nome='Banco Pan', link='https://veiculos.bancopan.com.br/login', usuario='loja', senha='SenhaPan#1',
        )
        self.client.force_login(self.user)  # extensão exige o usuário logado no CRM

    def auth(self, token=None):
        return {'HTTP_AUTHORIZATION': f'Bearer {token or self.token}'}

    def login(self, pin='4821', pagina='https://veiculos.bancopan.com.br/login', token=None):
        return self.client.post(
            reverse('api_credenciais_login', args=[self.cred.pk]),
            data=json.dumps({'pin': pin, 'pagina': pagina}), content_type='application/json', **self.auth(token),
        )

    def test_lista_portais_sem_senha(self):
        resp = self.client.get(reverse('api_credenciais_portais'), **self.auth())
        self.assertEqual(resp.status_code, 200)
        dados = resp.json()
        self.assertTrue(dados['tem_pin'])
        self.assertEqual(dados['portais'][0]['dominio'], 'veiculos.bancopan.com.br')
        self.assertNotIn('SenhaPan', resp.content.decode())

    def test_lista_portais_exige_token(self):
        self.assertEqual(self.client.get(reverse('api_credenciais_portais')).status_code, 401)
        self.assertEqual(self.client.get(reverse('api_credenciais_portais'), **self.auth('errado')).status_code, 401)

    def test_sem_login_no_crm_extensao_fica_travada(self):
        self.client.logout()
        resp = self.client.get(reverse('api_credenciais_portais'), **self.auth())
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()['motivo'], 'sem_sessao')
        self.assertNotIn('portais', resp.json())
        resp = self.login()
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()['motivo'], 'sem_sessao')
        self.assertNotIn('senha', resp.json())

    def test_logado_com_outro_usuario_nao_libera(self):
        outro = User.objects.create_user(username='outro', password='x')
        dar_permissao(outro, visualizar=True)
        self.client.force_login(outro)
        self.assertEqual(self.client.get(reverse('api_credenciais_portais'), **self.auth()).json()['motivo'], 'sem_sessao')
        self.assertEqual(self.login().json()['motivo'], 'sem_sessao')

    def test_usuario_sem_permissao_nao_recebe_nada(self):
        outro = User.objects.create_user(username='sem_acesso', password='x')
        TokenExtensao.gerar_para_usuario(outro, 'tok-outro')
        self.client.force_login(outro)
        self.assertEqual(self.client.get(reverse('api_credenciais_portais'), **self.auth('tok-outro')).status_code, 403)
        self.assertEqual(self.login(token='tok-outro').status_code, 403)

    def test_pin_certo_libera_senha_e_registra_uso(self):
        resp = self.login()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['senha'], 'SenhaPan#1')
        self.assertEqual(resp.json()['usuario'], 'loja')
        self.assertTrue(resp.json()['entrar_automatico'])
        self.assertEqual(resp['Cache-Control'], 'no-store')
        self.assertTrue(UsoCredencial.objects.get().sucesso)

    def test_pin_errado_nao_libera_e_bloqueia_apos_5(self):
        for _ in range(4):
            resp = self.login(pin='0000')
            self.assertEqual(resp.status_code, 403)
            self.assertNotIn('senha', resp.json())
        self.assertEqual(self.login(pin='0000').status_code, 429)
        # bloqueado: nem o PIN certo passa
        self.assertEqual(self.login().status_code, 429)
        self.assertEqual(UsoCredencial.objects.filter(sucesso=True).count(), 0)

    def test_pagina_de_outro_dominio_e_recusada(self):
        for pagina in ['https://phishing.com/login', 'https://veiculos.bancopan.com.br.evil.com/', '']:
            resp = self.login(pagina=pagina)
            self.assertEqual(resp.status_code, 400, pagina)
            self.assertNotIn('senha', resp.json())

    def test_subdominio_do_portal_e_aceito(self):
        self.cred.dominio = 'bancopan.com.br'
        self.cred.save()
        self.assertEqual(self.login(pagina='https://veiculos.bancopan.com.br/login').status_code, 200)

    def test_sem_pin_pede_para_criar(self):
        self.pin.delete()
        resp = self.login()
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()['motivo'], 'sem_pin')


class TelasTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='vendedor', password='senha-crm-123')
        dar_permissao(self.user, visualizar=True)
        self.client.login(username='vendedor', password='senha-crm-123')

    def test_criar_pin_exige_senha_do_crm(self):
        url = reverse('credencial_pin')
        resp = self.client.post(url, {'senha_crm': 'errada', 'pin': '4821', 'pin_confirmacao': '4821'})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(PinAcesso.objects.exists())
        resp = self.client.post(url, {'senha_crm': 'senha-crm-123', 'pin': '4821', 'pin_confirmacao': '4821'})
        self.assertRedirects(resp, reverse('credencial_list'), fetch_redirect_response=False)
        self.assertTrue(PinAcesso.objects.get(user=self.user).conferir('4821'))

    def test_pin_invalido(self):
        resp = self.client.post(reverse('credencial_pin'), {'senha_crm': 'senha-crm-123', 'pin': '12', 'pin_confirmacao': '12'})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(PinAcesso.objects.exists())

    def test_conectar_extensao_gera_token_que_funciona_na_api(self):
        resp = self.client.post(reverse('credencial_conectar'))
        self.assertEqual(resp.status_code, 200)
        token = resp.context['novo_token']
        self.assertContains(resp, 'id="spagi-token-extensao"')
        api = self.client.get(reverse('api_credenciais_portais'), HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(api.status_code, 200)

    def test_historico_so_para_quem_edita(self):
        resp = self.client.get(reverse('credencial_usos'))
        self.assertEqual(resp.status_code, 302)
        dar_permissao(self.user, visualizar=True, editar=True)
        self.assertEqual(self.client.get(reverse('credencial_usos')).status_code, 200)


class SimulacaoCPFTests(TestCase):
    CPF = '52998224725'  # CPF válido de teste

    def setUp(self):
        from .models import SimulacaoCPF
        self.Sim = SimulacaoCPF
        self.vendedor = User.objects.create_user(username='vend', password='x')
        TokenExtensao.gerar_para_usuario(self.vendedor, 'tok-vend')
        self.pan = Credencial.objects.create(nome='Banco Pan', link='https://veiculos.bancopan.com.br/login',
                                             usuario='111.444.777-35', senha='s')

    def registrar(self, cpf=None, pagina='https://veiculos.bancopan.com.br/simulacao', token='tok-vend'):
        return self.client.post(reverse('api_registrar_simulacao'),
                                data=json.dumps({'cpf': cpf or self.CPF, 'pagina': pagina}),
                                content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_registra_cpf_valido_mesmo_sem_login_no_crm(self):
        resp = self.registrar('529.982.247-25')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['novo'])
        s = self.Sim.objects.get()
        self.assertEqual((s.user, s.credencial, s.cpf), (self.vendedor, self.pan, self.CPF))
        self.assertEqual(s.cpf_formatado, '529.982.247-25')

    def test_cpf_invalido_e_recusado(self):
        self.assertEqual(self.registrar('12345678900').status_code, 400)
        self.assertEqual(self.registrar('11111111111').status_code, 400)
        self.assertFalse(self.Sim.objects.exists())

    def test_pagina_fora_das_financeiras_nao_registra(self):
        self.assertEqual(self.registrar(pagina='https://google.com/').status_code, 400)
        self.assertFalse(self.Sim.objects.exists())

    def test_cpf_do_login_do_portal_e_ignorado(self):
        resp = self.registrar('11144477735')
        self.assertEqual(resp.json().get('ignorado'), 'login do portal')
        self.assertFalse(self.Sim.objects.exists())

    def test_mesmo_cpf_em_30_min_conta_uma_vez(self):
        self.registrar(); self.registrar()
        self.assertEqual(self.Sim.objects.count(), 1)

    def test_exige_token(self):
        self.assertEqual(self.registrar(token='errado').status_code, 401)

    def test_relatorio_para_gerente_e_bloqueado_para_vendedor(self):
        self.registrar()
        self.client.force_login(self.vendedor)
        dar_permissao(self.vendedor, visualizar=True)
        self.assertEqual(self.client.get(reverse('relatorio_simulacoes')).status_code, 302)
        gerente = User.objects.create_superuser(username='gerente', password='x', email='g@x.com')
        self.client.force_login(gerente)
        resp = self.client.get(reverse('relatorio_simulacoes'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '529.982.247-25')
        self.assertEqual(resp.context['total'], 1)
        self.assertEqual(resp.context['por_vendedor'][0]['cpfs'], 1)
        csv_resp = self.client.get(reverse('relatorio_simulacoes') + '?formato=csv')
        self.assertIn('529.982.247-25', csv_resp.content.decode('utf-8-sig'))
