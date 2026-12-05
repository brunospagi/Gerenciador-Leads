import threading

from django.conf import settings
from django.contrib import messages
from django.utils import timezone
from django.http import HttpResponseNotModified, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, TemplateView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from .forms import BannerForm, TVProgramacaoItemForm, TVVideoForm
from .models import Banner, TVAnuncioVeiculo, TVProgramacaoItem, TVVideo, TVVitrineExecucao
from .services import get_tv_programacao_ativa, get_tv_programacao_ativa_lista
from .tv_estado import montar_estado


class TVVideoView(View):
    """Página da TV. Abre uma vez; depois só consulta /tv-video/estado/."""

    def get(self, request, *args, **kwargs):
        estado = montar_estado()
        context = {
            'estado': estado,
            'tv_sw_version': estado['versao'],
        }
        response = render(request, 'leadge/tv_video.html', context)
        response['Cache-Control'] = 'no-cache'
        return response


class TVEstadoView(View):
    """
    Estado da TV em JSON. Responde 304 (sem corpo) quando a TV já tem a
    versão atual, para a checagem periódica gastar quase nada de banda.
    """

    def get(self, request, *args, **kwargs):
        estado = montar_estado()
        etag = f'"{estado["versao"]}"'
        if request.headers.get('If-None-Match') == etag:
            response = HttpResponseNotModified()
        else:
            response = JsonResponse(estado, json_dumps_params={'ensure_ascii': False})
        response['ETag'] = etag
        response['Cache-Control'] = 'no-cache'
        return response


class PortalView(TemplateView):
    template_name = 'portal.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['banners'] = Banner.objects.filter(ativo=True).order_by('ordem', '-data_criacao')
        return context


class AdminRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_superuser or getattr(self.request.user.profile, 'nivel_acesso', '') == 'ADMIN'


class BannerListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    model = Banner
    template_name = 'leadge/banner_list.html'
    context_object_name = 'banners'


class BannerCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = Banner
    form_class = BannerForm
    template_name = 'leadge/banner_form.html'
    success_url = reverse_lazy('banner_list')


class BannerUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = Banner
    form_class = BannerForm
    template_name = 'leadge/banner_form.html'
    success_url = reverse_lazy('banner_list')


class BannerDeleteView(LoginRequiredMixin, AdminRequiredMixin, DeleteView):
    model = Banner
    template_name = 'leadge/banner_confirm_delete.html'
    success_url = reverse_lazy('banner_list')


class TVGestaoView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    template_name = 'leadge/tv_gestao.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        config, _ = TVVideo.objects.get_or_create(
            defaults={
                'video_url': 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1&mute=1&loop=1&playlist=dQw4w9WgXcQ',
                'titulo': 'Video de exemplo (alterar no admin)',
            }
        )
        context['tv_config'] = config
        context['programacao'] = TVProgramacaoItem.objects.all().order_by('ordem', 'id')
        context['itens_ativos'] = get_tv_programacao_ativa_lista()
        context['item_ativo'] = context['itens_ativos'][0] if context['itens_ativos'] else None
        context['anuncios_tv'] = (
            TVAnuncioVeiculo.objects.select_related('veiculo')
            .filter(veiculo__ativo=True)
            .order_by('veiculo__marca', 'veiculo__modelo')
        )
        context['vitrine_execucao'] = _execucao_json(TVVitrineExecucao.objects.order_by('-iniciado_em').first())
        return context


class TVConfigUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = TVVideo
    form_class = TVVideoForm
    template_name = 'leadge/tv_config_form.html'
    success_url = reverse_lazy('tv_gestao')

    def get_object(self, queryset=None):
        config, _ = TVVideo.objects.get_or_create(
            defaults={
                'video_url': 'https://www.youtube.com/embed/dQw4w9WgXcQ?autoplay=1&mute=1&loop=1&playlist=dQw4w9WgXcQ',
                'titulo': 'Video de exemplo (alterar no admin)',
            }
        )
        return config

    def get_context_data(self, **kwargs):
        from .tv_agenda import proxima_busca_noticias, proxima_vitrine

        contexto = super().get_context_data(**kwargs)
        contexto['proxima_busca_noticias'] = proxima_busca_noticias(self.object)
        contexto['proxima_vitrine'] = proxima_vitrine(self.object)
        contexto['ultima_vitrine'] = TVVitrineExecucao.objects.first()
        return contexto

    def form_valid(self, form):
        resposta = super().form_valid(form)
        buscar_agora = 'buscar_noticias' in self.request.POST
        mudou_fonte = {'fonte_noticias', 'editoria_noticias'} & set(form.changed_data)
        if (buscar_agora or mudou_fonte) and self.object.fonte_noticias == 'PORTAIS':
            from .tv_externos import atualizar_noticias

            total = atualizar_noticias(self.object)
            if buscar_agora:
                if total is None:
                    messages.warning(self.request, "Não foi possível falar com o UOL e o g1 agora; a TV mantém as notícias anteriores.")
                else:
                    messages.success(self.request, f"Configuração salva e {total} manchetes buscadas agora.")
                return redirect('tv_config_update')
        messages.success(self.request, "Configurações globais da TV atualizadas com sucesso.")
        return resposta


class TVProgramacaoCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = TVProgramacaoItem
    form_class = TVProgramacaoItemForm
    template_name = 'leadge/tv_programacao_form.html'
    success_url = reverse_lazy('tv_gestao')

    def form_valid(self, form):
        messages.success(self.request, "Item da programação criado com sucesso.")
        return super().form_valid(form)


class TVProgramacaoUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = TVProgramacaoItem
    form_class = TVProgramacaoItemForm
    template_name = 'leadge/tv_programacao_form.html'
    success_url = reverse_lazy('tv_gestao')

    def form_valid(self, form):
        messages.success(self.request, "Item da programação atualizado com sucesso.")
        return super().form_valid(form)


class TVProgramacaoDeleteView(LoginRequiredMixin, AdminRequiredMixin, DeleteView):
    model = TVProgramacaoItem
    template_name = 'leadge/tv_programacao_confirm_delete.html'
    success_url = reverse_lazy('tv_gestao')

    def delete(self, request, *args, **kwargs):
        messages.success(self.request, "Item da programação removido com sucesso.")
        return super().delete(request, *args, **kwargs)


def _rodar_vitrine_em_segundo_plano(execucao_id, forcar):
    from django.db import close_old_connections

    from .vitrine import atualizar_vitrine

    close_old_connections()
    try:
        execucao = TVVitrineExecucao.objects.get(pk=execucao_id)
        atualizar_vitrine(sincronizar=True, forcar=forcar, execucao=execucao)
    except Exception:
        # O erro já foi gravado na execução para aparecer na tela.
        pass
    finally:
        close_old_connections()


def _execucao_json(execucao):
    if not execucao:
        return {'existe': False}
    status = 'PARADO' if execucao.parado else execucao.status
    return {
        'existe': True,
        'id': execucao.pk,
        'status': status,
        'em_andamento': execucao.em_andamento,
        'origem': execucao.get_origem_display(),
        'etapa': execucao.etapa,
        'total': execucao.total,
        'feito': execucao.feito,
        'percentual': execucao.percentual,
        'gerados': execucao.gerados,
        'padrao': execucao.padrao,
        'mantidos': execucao.mantidos,
        'erros': execucao.erros[-20:],
        'total_erros': len(execucao.erros),
        'iniciado_em': timezone.localtime(execucao.iniciado_em).strftime('%d/%m %H:%M'),
        'concluido_em': (
            timezone.localtime(execucao.concluido_em).strftime('%d/%m %H:%M') if execucao.concluido_em else None
        ),
    }


class TVVitrineAtualizarView(LoginRequiredMixin, AdminRequiredMixin, View):
    """Roda agora a mesma rotina de segunda-feira (estoque do site + textos), em segundo plano."""

    def post(self, request, *args, **kwargs):
        from .vitrine import iniciar_execucao

        forcar = request.POST.get('forcar') == '1'
        execucao = iniciar_execucao(origem='BOTAO', usuario=request.user)
        if execucao is None:
            messages.info(request, "A atualização dos anúncios já está em andamento. Acompanhe o progresso abaixo.")
            return redirect(f"{reverse_lazy('tv_gestao')}#anuncios")
        threading.Thread(
            target=_rodar_vitrine_em_segundo_plano, args=(execucao.pk, forcar), daemon=True,
        ).start()
        return redirect(f"{reverse_lazy('tv_gestao')}#anuncios")


class TVVitrineProgressoView(LoginRequiredMixin, AdminRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        execucao = TVVitrineExecucao.objects.order_by('-iniciado_em').first()
        response = JsonResponse(_execucao_json(execucao))
        response['Cache-Control'] = 'no-store'
        return response


class TVAnuncioToggleView(LoginRequiredMixin, AdminRequiredMixin, View):
    def post(self, request, pk, *args, **kwargs):
        anuncio = get_object_or_404(TVAnuncioVeiculo, pk=pk)
        anuncio.exibir_na_tv = not anuncio.exibir_na_tv
        anuncio.save(update_fields=['exibir_na_tv', 'atualizado_em'])
        estado = "vai aparecer" if anuncio.exibir_na_tv else "não vai mais aparecer"
        messages.success(request, f"{anuncio} {estado} na TV.")
        return redirect(f"{reverse_lazy('tv_gestao')}#anuncios")
