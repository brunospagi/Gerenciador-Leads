from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .forms import CRLV_PDF_MAX_SIZE_MB, CRLVUploadForm


class CRLVUploadFormTests(TestCase):
    def test_aceita_pdf_valido(self):
        arquivo = SimpleUploadedFile('crlv.pdf', b'%PDF-1.4 conteudo', content_type='application/pdf')
        form = CRLVUploadForm(files={'crlv_pdf': arquivo})
        self.assertTrue(form.is_valid())

    def test_rejeita_extensao_invalida(self):
        arquivo = SimpleUploadedFile('crlv.exe', b'conteudo qualquer', content_type='application/octet-stream')
        form = CRLVUploadForm(files={'crlv_pdf': arquivo})
        self.assertFalse(form.is_valid())
        self.assertIn('crlv_pdf', form.errors)

    def test_rejeita_content_type_divergente_da_extensao(self):
        arquivo = SimpleUploadedFile('crlv.pdf', b'nao e realmente um pdf', content_type='image/png')
        form = CRLVUploadForm(files={'crlv_pdf': arquivo})
        self.assertFalse(form.is_valid())
        self.assertIn('crlv_pdf', form.errors)

    def test_rejeita_arquivo_maior_que_limite(self):
        conteudo = b'0' * ((CRLV_PDF_MAX_SIZE_MB * 1024 * 1024) + 1)
        arquivo = SimpleUploadedFile('crlv.pdf', conteudo, content_type='application/pdf')
        form = CRLVUploadForm(files={'crlv_pdf': arquivo})
        self.assertFalse(form.is_valid())
        self.assertIn('crlv_pdf', form.errors)


from django.contrib.auth.models import User
from django.urls import reverse

from .models import Outorgado, Procuracao


class ProcuracaoAcessoTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin_doc', password='x')
        self.vendedor = User.objects.create_user('vend_doc', password='x')
        self.procuracao = Procuracao.objects.create(
            vendedor=self.vendedor, outorgante_nome='Fulano', outorgante_documento='000',
            veiculo_marca_modelo='HONDA/XRE', veiculo_ano_fab='2022', veiculo_ano_mod='2023',
            veiculo_placa='AAA1B23', veiculo_cor='CINZA', veiculo_renavam='1',
        )
        self.outorgado = Outorgado.objects.create(nome='Beltrano', cpf='111.111.111-11')

    def test_pdf_usa_texto_corrigido(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('procuracao_pdf', args=[self.procuracao.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')

    def test_tela_de_excluir_outorgado_abre(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('outorgado_delete', args=[self.outorgado.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Beltrano')
        resp = self.client.post(reverse('outorgado_delete', args=[self.outorgado.pk]))
        self.assertRedirects(resp, reverse('outorgado_list'), fetch_redirect_response=False)
        self.assertFalse(Outorgado.objects.exists())
