from django.contrib import admin

from .models import Credencial, PinAcesso, SimulacaoCPF, UsoCredencial


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
    list_display = ('nome', 'dominio', 'usuario', 'ultima_atualizacao', 'atualizado_por')
    exclude = ('senha',)  # senha só pela tela do CRM, que cifra


@admin.register(PinAcesso)
class PinAcessoAdmin(admin.ModelAdmin):
    list_display = ('user', 'tentativas_erradas', 'bloqueado_ate', 'atualizado_em')
    readonly_fields = ('pin_hash',)


@admin.register(UsoCredencial)
class UsoCredencialAdmin(admin.ModelAdmin):
    list_display = ('quando', 'user', 'credencial', 'sucesso', 'motivo', 'ip')
    list_filter = ('sucesso', 'motivo')


@admin.register(SimulacaoCPF)
class SimulacaoCPFAdmin(admin.ModelAdmin):
    list_display = ('quando', 'user', 'financeira_nome', 'cpf')
    list_filter = ('financeira_nome',)
    search_fields = ('cpf', 'user__username')
