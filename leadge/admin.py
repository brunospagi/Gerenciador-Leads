from django.contrib import admin
from .models import TVVideo, Banner, TVProgramacaoItem, TVAnuncioVeiculo

class TVVideoAdmin(admin.ModelAdmin):
    # Enforce the singleton pattern in the admin interface (disable 'Add' button if exists)
    def has_add_permission(self, request):
        return not TVVideo.objects.exists()

    # Disable delete permission (to ensure the single entry is always present)
    def has_delete_permission(self, request, obj=None):
        return False
    
    list_display = ('titulo', 'last_updated')
    fields = (
        'titulo', 'video_url', 'video_mp4', 'manual_news_ticker', 'fonte_noticias', 'editoria_noticias',
        'noticias_por_intervalo', 'weatherapi_key',
        'newsdata_api_key',
        'vitrine_ativa', 'vitrine_por_intervalo', 'vitrine_segundos',
    )

admin.site.register(TVVideo, TVVideoAdmin)

@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ('titulo', 'ativo', 'ordem', 'data_criacao')
    list_editable = ('ativo', 'ordem')
    search_fields = ('titulo', 'descricao')
    list_filter = ('ativo',)


@admin.register(TVProgramacaoItem)
class TVProgramacaoItemAdmin(admin.ModelAdmin):
    list_display = (
        'titulo',
        'ativo',
        'ordem',
        'dias_semana',
        'horario_inicio',
        'horario_fim',
        'data_inicio',
        'data_fim',
    )
    list_editable = ('ativo', 'ordem')
    search_fields = ('titulo', 'video_url')
    list_filter = ('ativo',)


@admin.register(TVAnuncioVeiculo)
class TVAnuncioVeiculoAdmin(admin.ModelAdmin):
    list_display = ('nome', 'versao', 'chamada', 'exibir_na_tv', 'gerado_por_ia', 'gerado_em')
    list_editable = ('exibir_na_tv',)
    list_filter = ('exibir_na_tv', 'gerado_por_ia')
    search_fields = ('nome', 'versao', 'chamada', 'veiculo__titulo')
    raw_id_fields = ('veiculo',)
    readonly_fields = ('gerado_por_ia', 'modelo_ia', 'gerado_em')
