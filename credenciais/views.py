import csv
import json
import re
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlparse

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from avaliacoes.marketplace_api import token_extensao_required
from avaliacoes.models import TokenExtensao
from configuracoes.access import ModuleActionRequiredMixin, require_module_action
from configuracoes.resolver import has_module_action
from financiamentos.models import Ficha

from .forms import CredencialForm, PinForm
from .models import Credencial, PinAcesso, SimulacaoCPF, UsoCredencial, cpf_valido

User = get_user_model()


# Listagem: qualquer um com acesso ao módulo
class CredencialListView(ModuleActionRequiredMixin, ListView):
    module_key = 'credenciais'
    module_action = 'visualizar'
    model = Credencial
    template_name = 'credenciais/lista.html'
    context_object_name = 'credenciais'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['tem_pin'] = PinAcesso.objects.filter(user=self.request.user).exists()
        return ctx


# Create: apenas quem tem a ação "criar" liberada
class CredencialCreateView(ModuleActionRequiredMixin, CreateView):
    module_key = 'credenciais'
    module_action = 'criar'
    model = Credencial
    form_class = CredencialForm
    template_name = 'credenciais/form.html'
    success_url = reverse_lazy('credencial_list')

    def form_valid(self, form):
        form.instance.atualizado_por = self.request.user
        messages.success(self.request, "Acesso cadastrado com sucesso!")
        return super().form_valid(form)


# Update: apenas quem tem a ação "editar" liberada
class CredencialUpdateView(ModuleActionRequiredMixin, UpdateView):
    module_key = 'credenciais'
    module_action = 'editar'
    model = Credencial
    form_class = CredencialForm
    template_name = 'credenciais/form.html'
    success_url = reverse_lazy('credencial_list')

    def form_valid(self, form):
        form.instance.atualizado_por = self.request.user
        messages.success(self.request, "Dados de acesso atualizados!")
        return super().form_valid(form)


# Delete: apenas quem tem a ação "excluir" liberada
class CredencialDeleteView(ModuleActionRequiredMixin, DeleteView):
    module_key = 'credenciais'
    module_action = 'excluir'
    model = Credencial
    template_name = 'credenciais/delete_confirm.html'
    success_url = reverse_lazy('credencial_list')


@require_module_action('credenciais', 'visualizar')
def pin_view(request):
    """Cria ou troca o PIN pessoal usado pela extensão. Trocar exige a senha do CRM (se o usuário tiver uma)."""
    pin_obj = PinAcesso.objects.filter(user=request.user).first()
    exige_senha = request.user.has_usable_password()
    form = PinForm(request.POST or None, user=request.user, exige_senha=exige_senha)
    if request.method == 'POST' and form.is_valid():
        pin_obj = pin_obj or PinAcesso(user=request.user)
        pin_obj.definir(form.cleaned_data['pin'])
        pin_obj.save()
        messages.success(request, "PIN salvo. Use-o na extensão para preencher os logins dos portais.")
        return redirect('credencial_list')
    usos = UsoCredencial.objects.filter(user=request.user).select_related('credencial')[:15]
    return render(request, 'credenciais/pin.html', {'form': form, 'pin_obj': pin_obj, 'usos': usos})


@require_module_action('credenciais', 'visualizar')
def conectar_extensao_view(request):
    """Gera um token para o usuário logado e o entrega à extensão de Acessos (que lê o
    elemento #spagi-token-extensao desta página). Revoga o token anterior do usuário."""
    novo_token = None
    if request.method == 'POST':
        novo_token = secrets.token_urlsafe(32)
        TokenExtensao.gerar_para_usuario(request.user, novo_token)
    return render(request, 'credenciais/conectar.html', {
        'novo_token': novo_token,
        'tem_pin': PinAcesso.objects.filter(user=request.user).exists(),
    })


@login_required
def usos_view(request):
    """Histórico de uso das senhas pela extensão (só para quem pode editar credenciais)."""
    if not has_module_action(request.user, 'credenciais', 'editar'):
        messages.error(request, "Você não tem permissão para esta ação.")
        return redirect('credencial_list')
    usos = UsoCredencial.objects.select_related('credencial', 'user')[:200]
    return render(request, 'credenciais/usos.html', {'usos': usos})


# ---------------------------------------------------------------- API da extensão

def _host_confere(pagina, dominio):
    host = (urlparse(pagina or '').hostname or '').lower()
    return bool(dominio) and (host == dominio or host.endswith('.' + dominio))


SEM_SESSAO = 'Entre no Spagi CRM neste navegador para liberar a extensão.'


def _sessao_confere(request):
    """A extensão só funciona com o usuário LOGADO no CRM no mesmo navegador: além do token,
    o cookie de sessão tem que ser do mesmo usuário. Sair do CRM trava a extensão na hora."""
    u = getattr(request, 'user', None)
    return bool(u and u.is_authenticated and u.pk == request.extensao_user.pk)


def _ip(request):
    fwd = request.headers.get('X-Forwarded-For', '')
    return (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or None


@csrf_exempt
@require_GET
@token_extensao_required
def api_portais(request):
    user = request.extensao_user
    if not _sessao_confere(request):
        return JsonResponse({'error': SEM_SESSAO, 'motivo': 'sem_sessao', 'usuario': user.get_username()}, status=403)
    if not has_module_action(user, 'credenciais', 'visualizar'):
        return JsonResponse({'error': 'Seu usuário não tem acesso às Senhas e Credenciais.'}, status=403)
    pin_obj = PinAcesso.objects.filter(user=user).first()
    portais = [
        {'id': c.pk, 'nome': c.nome, 'link': c.link, 'dominio': c.dominio_efetivo}
        for c in Credencial.objects.all() if c.dominio_efetivo
    ]
    return JsonResponse({
        'usuario': user.get_username(),
        'tem_pin': bool(pin_obj),
        'bloqueado': bool(pin_obj and pin_obj.bloqueado()),
        'portais': portais,
    })


@csrf_exempt
@require_POST
@token_extensao_required
def api_login_portal(request, pk):
    user = request.extensao_user
    try:
        dados = json.loads(request.body or b'{}')
    except ValueError:
        dados = {}
    pagina = str(dados.get('pagina') or '')[:300]
    credencial = Credencial.objects.filter(pk=pk).first()

    def negar(motivo, msg, status):
        UsoCredencial.objects.create(credencial=credencial, user=user, sucesso=False, motivo=motivo, ip=_ip(request), pagina=pagina)
        return JsonResponse({'error': msg, 'motivo': motivo}, status=status)

    if not _sessao_confere(request):
        return negar('sem_sessao', SEM_SESSAO, 403)
    if not has_module_action(user, 'credenciais', 'visualizar'):
        return negar('sem_permissao', 'Seu usuário não tem acesso às Senhas e Credenciais.', 403)
    if not credencial:
        return JsonResponse({'error': 'Portal não encontrado.'}, status=404)
    if not _host_confere(pagina, credencial.dominio_efetivo):
        return negar('dominio', f'Esta página não é do portal {credencial.nome} ({credencial.dominio_efetivo}).', 400)

    pin_obj = PinAcesso.objects.filter(user=user).first()
    if not pin_obj:
        return negar('sem_pin', 'Crie seu PIN no CRM em Senhas e Credenciais > Meu PIN.', 409)
    if pin_obj.bloqueado():
        return negar('bloqueado', 'PIN bloqueado por excesso de tentativas. Tente de novo em 15 minutos.', 429)
    if not pin_obj.conferir(str(dados.get('pin') or '')):
        if pin_obj.bloqueado():
            return negar('bloqueado', 'PIN errado. Bloqueado por 15 minutos.', 429)
        restantes = PinAcesso.MAX_TENTATIVAS - pin_obj.tentativas_erradas
        return negar('pin_errado', f'PIN errado. Restam {restantes} tentativa(s).', 403)

    senha = credencial.senha_aberta
    if senha is None:
        return negar('decifrar', 'Não foi possível abrir a senha (chave de cifragem do servidor mudou).', 500)

    UsoCredencial.objects.create(credencial=credencial, user=user, sucesso=True, ip=_ip(request), pagina=pagina)
    resp = JsonResponse({
        'usuario': credencial.usuario,
        'senha': senha,
        'seletor_usuario': credencial.seletor_usuario,
        'seletor_senha': credencial.seletor_senha,
        'seletor_entrar': credencial.seletor_entrar,
        'entrar_automatico': credencial.entrar_automatico,
    })
    resp['Cache-Control'] = 'no-store'
    return resp


# ---------------------------------------------------------------- simulações de CPF (monitoramento)

JANELA_DUPLICADO = timedelta(minutes=30)


@csrf_exempt
@require_POST
@token_extensao_required
def api_registrar_simulacao(request):
    """A extensão avisa que um CPF válido foi digitado num portal de financeira.
    Só o token é exigido (identifica o vendedor), para o registro valer mesmo sem login no CRM.
    A financeira é descoberta pelo domínio da página, não pelo que a extensão mandar."""
    user = request.extensao_user
    try:
        dados = json.loads(request.body or b'{}')
    except ValueError:
        dados = {}
    pagina = str(dados.get('pagina') or '')[:300]
    cpf = re.sub(r'\D', '', str(dados.get('cpf') or ''))
    if not cpf_valido(cpf):
        return JsonResponse({'error': 'CPF inválido.'}, status=400)

    candidatas = [c for c in Credencial.objects.all() if _host_confere(pagina, c.dominio_efetivo)]
    if not candidatas:
        return JsonResponse({'error': 'Página não é de uma financeira cadastrada.'}, status=400)
    credencial = max(candidatas, key=lambda c: len(c.dominio_efetivo))
    if re.sub(r'\D', '', credencial.usuario or '') == cpf:
        return JsonResponse({'ok': True, 'ignorado': 'login do portal'})

    recente = SimulacaoCPF.objects.filter(
        user=user, credencial=credencial, cpf=cpf, quando__gte=timezone.now() - JANELA_DUPLICADO,
    ).exists()
    if recente:
        return JsonResponse({'ok': True, 'novo': False})
    SimulacaoCPF.objects.create(user=user, credencial=credencial, financeira_nome=credencial.nome,
                                cpf=cpf, pagina=pagina.split('?')[0], ip=_ip(request))
    return JsonResponse({'ok': True, 'novo': True})


def _pode_ver_relatorio(user):
    return has_module_action(user, 'relatorios', 'visualizar') or has_module_action(user, 'credenciais', 'editar')


def _data(txt, padrao):
    try:
        return datetime.strptime(txt, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return padrao


@login_required
def relatorio_simulacoes_view(request):
    """Relatório gerencial: onde cada vendedor simulou CPF de cliente e quantas simulações viraram ficha."""
    if not _pode_ver_relatorio(request.user):
        messages.error(request, "Você não tem permissão para ver este relatório.")
        return redirect('credencial_list')

    hoje = timezone.localdate()
    de = _data(request.GET.get('de'), hoje.replace(day=1))
    ate = _data(request.GET.get('ate'), hoje)
    vendedor_id = request.GET.get('vendedor') or ''
    financeira_id = request.GET.get('financeira') or ''
    cpf_busca = re.sub(r'\D', '', request.GET.get('cpf') or '')

    qs = SimulacaoCPF.objects.select_related('user', 'credencial').filter(quando__date__gte=de, quando__date__lte=ate)
    if vendedor_id.isdigit():
        qs = qs.filter(user_id=int(vendedor_id))
    if financeira_id.isdigit():
        qs = qs.filter(credencial_id=int(financeira_id))
    if cpf_busca:
        qs = qs.filter(cpf__contains=cpf_busca)

    if request.GET.get('formato') == 'csv':
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = f'attachment; filename="simulacoes_{de:%Y%m%d}_{ate:%Y%m%d}.csv"'
        resp.write('\ufeff')
        w = csv.writer(resp, delimiter=';')
        w.writerow(['Data', 'Hora', 'Vendedor', 'Financeira', 'CPF', 'Página'])
        for s_ in qs.iterator():
            local = timezone.localtime(s_.quando)
            w.writerow([f'{local:%d/%m/%Y}', f'{local:%H:%M}', s_.user.get_username() if s_.user else '',
                        s_.credencial.nome if s_.credencial else s_.financeira_nome, s_.cpf_formatado, s_.pagina])
        return resp

    por_vendedor = list(qs.values('user_id', 'user__username', 'user__first_name', 'user__last_name')
                        .annotate(total=Count('id'), cpfs=Count('cpf', distinct=True), financeiras=Count('credencial', distinct=True))
                        .order_by('-total'))
    fichas = dict(Ficha.objects.filter(data_criacao__date__gte=de, data_criacao__date__lte=ate)
                  .values_list('vendedor_id').annotate(n=Count('id')).values_list('vendedor_id', 'n'))
    for v in por_vendedor:
        nome = f"{v['user__first_name']} {v['user__last_name']}".strip()
        v['nome'] = nome or v['user__username'] or '(usuário removido)'
        v['fichas'] = fichas.get(v['user_id'], 0)
        v['conversao'] = round(100 * v['fichas'] / v['cpfs']) if v['cpfs'] else 0

    por_financeira = list(qs.values('credencial_id', 'financeira_nome')
                          .annotate(total=Count('id'), cpfs=Count('cpf', distinct=True), vendedores=Count('user', distinct=True))
                          .order_by('-total'))
    # CPF simulado em mais de uma financeira (cliente "rodando" bancos)
    multi = list(qs.values('cpf').annotate(n=Count('credencial', distinct=True)).filter(n__gt=1).order_by('-n')[:20])
    for m in multi:
        m['cpf_formatado'] = f"{m['cpf'][:3]}.{m['cpf'][3:6]}.{m['cpf'][6:9]}-{m['cpf'][9:]}"

    vendedores_ids = SimulacaoCPF.objects.values_list('user_id', flat=True).distinct()
    contexto = {
        'de': de, 'ate': ate, 'vendedor_id': vendedor_id, 'financeira_id': financeira_id, 'cpf_busca': request.GET.get('cpf', ''),
        'total': qs.count(), 'cpfs_unicos': qs.values('cpf').distinct().count(),
        'por_vendedor': por_vendedor, 'por_financeira': por_financeira, 'multi': multi,
        'ultimas': qs[:200],
        'vendedores': User.objects.filter(pk__in=vendedores_ids).order_by('username'),
        'financeiras': Credencial.objects.all(),
    }
    return render(request, 'credenciais/relatorio_simulacoes.html', contexto)
