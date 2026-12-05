"""
Agenda da TV: o cron chama `manage.py agendador_tv` uma vez por hora e aqui se
decide, pela configuração da TV, se é hora de buscar notícias ou de atualizar os
anúncios dos veículos. Assim os horários ficam todos na tela de configuração.
"""
from datetime import timedelta

from django.utils import timezone

from .models import TVVitrineExecucao


def hora_das_noticias(config, agora=None):
    agora = timezone.localtime(agora or timezone.now())
    if config.fonte_noticias != 'PORTAIS' or agora.hour not in config.horas_noticias():
        return False
    # Já buscou nesta mesma hora (ex.: cron rodou duas vezes, ou trocaram a editoria)?
    ultima = config.noticias_atualizadas_em
    return not (ultima and agora - timezone.localtime(ultima) < timedelta(minutes=50))


def hora_da_vitrine(config, agora=None):
    agora = timezone.localtime(agora or timezone.now())
    if not (config.vitrine_ativa and config.vitrine_auto):
        return False
    if agora.weekday() != config.vitrine_dia_semana or agora.hour != config.vitrine_hora:
        return False
    recente = TVVitrineExecucao.objects.filter(
        origem='CRON', iniciado_em__gte=agora - timedelta(hours=6),
    ).exists()
    return not recente


def proxima_vitrine(config, agora=None):
    """Data/hora da próxima atualização automática dos anúncios (para mostrar na tela)."""
    if not (config.vitrine_ativa and config.vitrine_auto):
        return None
    agora = timezone.localtime(agora or timezone.now())
    dias = (config.vitrine_dia_semana - agora.weekday()) % 7
    alvo = (agora + timedelta(days=dias)).replace(hour=config.vitrine_hora, minute=0, second=0, microsecond=0)
    if alvo <= agora:
        alvo += timedelta(days=7)
    return alvo


def proxima_busca_noticias(config, agora=None):
    horas = config.horas_noticias()
    if config.fonte_noticias != 'PORTAIS' or not horas:
        return None
    agora = timezone.localtime(agora or timezone.now())
    for dias in (0, 1):
        dia = agora + timedelta(days=dias)
        for hora in horas:
            alvo = dia.replace(hour=hora, minute=0, second=0, microsecond=0)
            if alvo > agora:
                return alvo
    return None
